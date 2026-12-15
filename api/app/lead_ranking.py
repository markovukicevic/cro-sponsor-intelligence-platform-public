"""Explainable lead ranking from reviewed, program-scoped evidence."""
import re
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Evidence, Lead, Program, SourceRecord, Sponsor
from app.profiles import ACTIVE_PROFILE
from app.relevance import source_matches

EUROPE = set(
    "Albania|Andorra|Austria|Belgium|Bosnia and Herzegovina|Bulgaria|Croatia|Cyprus|Czechia|"
    "Czech Republic|Denmark|Estonia|Finland|France|Germany|Greece|Hungary|Iceland|Ireland|Italy|"
    "Kosovo|Latvia|Liechtenstein|Lithuania|Luxembourg|Malta|Moldova|Monaco|Montenegro|Netherlands|"
    "North Macedonia|Norway|Poland|Portugal|Romania|San Marino|Serbia|Slovakia|Slovenia|Spain|"
    "Sweden|Switzerland|Ukraine|United Kingdom".split("|")
)


def priority(evidence):
    """Classify reviewed funding conservatively using the source's stated purpose."""
    funding = [item for item in evidence if item["type"] == "funding"]
    for item in funding:
        description = item["claims"].get("project_description") or ""
        for sentence in re.split(r"(?<=[.!?])\s+", description):
            if (re.search(r"\b(?:support|fund|finance)\w*\b", sentence, re.I)
                and re.search(r"\bproduct development\b", sentence, re.I)
                and re.search(r"\bclinical trials?\b", sentence, re.I)
                and not re.search(r"\b(?:no|not|without|excluding)\b", sentence, re.I)):
                return {"level": "high", "reason": "The reviewed funding source explicitly supports product development and clinical trials. A CRO requirement is unverified.", "passage": sentence.strip(), "sources": [item["url"]]}
    for item in funding:
        description = item["claims"].get("project_description") or ""
        if re.search(r"\b(?:research|investigation)\b", description, re.I):
            return {"level": "medium", "reason": "The reviewed funding source describes research; clinical product development funding is not established by this rule. A CRO requirement is unverified.", "passage": None, "sources": [item["url"]]}
    return {"level": "low", "reason": "No reviewed funding evidence establishes clinical product development or research funding. A CRO requirement is unverified.", "passage": None, "sources": []}


def score(evidence, profile, today):
    weights = profile.scoring
    reasons = []

    def add(key, fraction, reason, sources=()):
        maximum = weights[key]
        reasons.append({"criterion": key, "points": int(maximum * fraction), "maximum": maximum,
                        "reason": reason, "sources": [source["url"] for source in sources]})

    fit_terms = profile.market.indications + profile.scoring_fit_terms
    fit = []
    terms = set()
    for item in evidence:
        claims = item["claims"]
        content = " ".join([item["title"], claims.get("summary") or "",
                            *claims.get("conditions", []), *claims.get("interventions", [])])
        found = [term for term in fit_terms if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", content, re.I)]
        if found:
            fit.append(item)
            terms.update(found)
    add("fit", bool(fit), f"Documented specialty terms: {', '.join(sorted(terms))}." if fit
        else "No configured specialty term was verified in the linked evidence.", fit)
    registry = [item for item in evidence if item["type"] == "registry_listing"]
    upcoming = [item for item in registry if item["claims"].get("status") == "NOT_YET_RECRUITING"]
    recruiting = [item for item in registry if item["claims"].get("status") in {"RECRUITING", "ENROLLING_BY_INVITATION"}]
    if upcoming:
        add("upcoming_activity", 1, "The registry lists a study that has not started recruiting.", upcoming)
    elif recruiting:
        add("upcoming_activity", 0.5, "The registry shows active recruitment; a separate upcoming milestone is unverified.", recruiting)
    else:
        add("upcoming_activity", 0, "No upcoming or recruiting study is documented.")
    financing = [item for item in evidence if item["type"] == "funding"]
    add("program_funding", bool(financing), "Reviewed funding is linked to this program." if financing
        else "No reviewed funding is linked to this program.", financing)
    european = [(item, EUROPE.intersection(item["claims"].get("countries") or [])) for item in registry]
    sites = sorted(set().union(*(countries for _, countries in european)))
    add("european_activity", bool(sites), f"Registry lists sites in {', '.join(sites)}." if sites
        else "European sites are unverified in the linked registry data.", [item for item, countries in european if countries])
    add("external_support_need", 0, "No verified outsourcing or partnership request is linked.")
    publishers = {item["publisher"].casefold() for item in evidence}
    add("evidence_quality", 1 if len(publishers) >= 2 else 0.5 if publishers else 0,
        f"{len(publishers)} distinct original source publisher(s).", evidence)
    dated = [item for item in evidence if item["date"] and item["date"].date() <= today]
    latest = max(dated, key=lambda item: item["date"]) if dated else None
    age = (today - latest["date"].date()).days if latest else None
    add("recency", 1 if age is not None and age <= 30 else 0.5 if age is not None and age <= 90 else 0,
        f"Most recent dated evidence is {age} day(s) old." if latest else "No dated evidence.", [latest] if latest else [])
    return reasons


def load_candidates(engine):
    profile = ACTIVE_PROFILE
    with Session(engine) as session:
        candidates = session.execute(
            select(Lead.id, Program.id, Program.display_name, Sponsor.name, Lead.updated_at)
            .join(Program, Program.id == Lead.program_id)
            .join(Sponsor, Sponsor.id == Program.sponsor_id)
            .where(Lead.profile_id == profile.id)
        ).all()
        evidence_by_program = defaultdict(dict)
        for link, record in session.execute(
            select(Evidence, SourceRecord)
            .join(Program, Program.id == Evidence.program_id)
            .join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
            .where(Program.profile_id == profile.id)
            .where(source_matches(True))
            .where((SourceRecord.metadata_json["review_status"].astext.is_(None)) |
                   (SourceRecord.metadata_json["review_status"].astext == "confirmed"))
            .order_by(Evidence.event_date.desc().nulls_last(), Evidence.id)
        ):
            evidence_by_program[link.program_id].setdefault(record.canonical_url, {
                "type": link.claim_type, "title": record.title, "publisher": record.publisher,
                "url": record.canonical_url, "date": link.event_date or record.published_at,
                "published_at": record.published_at, "claims": link.claims,
                "first_observed_at": record.first_observed_at, "last_changed_at": record.last_changed_at,
            })
    return [candidate for candidate in candidates if evidence_by_program.get(candidate[1])], evidence_by_program


def buyer_eligibility(evidence):
    """Conservative diabetes buyer screen; unknown evidence never becomes a positive claim."""
    registry = [item for item in evidence if item["type"] == "registry_listing"]
    industry = [item for item in registry if item["claims"].get("sponsor_class") == "INDUSTRY"]
    nonindustry = [item for item in registry if item["claims"].get("sponsor_class") in {"NIH", "FED"}]
    other = [item for item in registry if item["claims"].get("sponsor_class") == "OTHER"]
    europe = [item for item in registry if EUROPE.intersection(item["claims"].get("countries") or [])]
    outside = [item for item in registry if item["claims"].get("countries") and not EUROPE.intersection(item["claims"]["countries"])]
    clinical = [item for item in registry if item["claims"].get("status") in {"NOT_YET_RECRUITING", "RECRUITING", "ENROLLING_BY_INVITATION"}]
    reasons = []
    if industry:
        reasons.append("Registry sponsor class is INDUSTRY; biopharma versus device type needs validation.")
    elif nonindustry:
        reasons.append("Registry sponsor class is non-industry; no target buyer is established.")
    elif other:
        reasons.append("Registry sponsor class is OTHER; organization type needs validation.")
    else:
        reasons.append("Target sponsor type is unverified in linked evidence.")
    if europe:
        reasons.append("Registry lists at least one European study country.")
    elif outside:
        reasons.append("Listed study countries contain no European site.")
    else:
        reasons.append("European activity is unverified; missing countries are unknown.")
    reasons.append("Upcoming or recruiting registry study is documented." if clinical else
                   "Upcoming clinical-development activity is unverified.")
    if registry:
        reasons.append("ClinicalTrials.gov is the linked registry source; sponsor class and geography remain separate checks.")
    else:
        reasons.append("No linked registry study; other source types require individual buyer validation and source confirmation.")
    if nonindustry and not industry or outside and not europe:
        status = "outside_scope"
    elif industry and europe and clinical:
        status = "review_buyer_fit"
    else:
        status = "needs_validation"
    return {"status": status, "reasons": reasons}


def eligibility_for_profile(evidence):
    return buyer_eligibility(evidence) if ACTIVE_PROFILE.id == "diabetes" else None


def review_snapshot(evidence):
    snapshot = {}
    for item in evidence:
        claims = item["claims"]
        if item["type"] == "registry_listing":
            details = {
                "Recruitment status": (claims.get("status") or "Unknown").replace("_", " "),
                "Study countries": ", ".join(sorted(set(claims.get("countries") or []))),
                "Study start": claims.get("start_date") or "Unknown",
                "Phase": claims.get("phase") or "Unknown",
            }
        else:
            details = {"Evidence": claims.get("summary") or item["title"]}
        snapshot[item["url"]] = {"title": item["title"], "details": details}
    return snapshot


def review_queue(engine):
    candidates, evidence_by_program = load_candidates(engine)
    return {
        "profile_id": ACTIVE_PROFILE.id,
        "items": [
            {"id": identifier, "sponsor": sponsor, "program": program,
             "evidence": [{"title": e["title"], "url": e["url"], "publisher": e["publisher"], "date": e["date"]} for e in evidence_by_program[program_id].values()],
             "first_observed_at": min((e["first_observed_at"] for e in evidence_by_program[program_id].values() if e["first_observed_at"]), default=None),
             "last_changed_at": max((e["last_changed_at"] for e in evidence_by_program[program_id].values() if e["last_changed_at"]), default=None),
             "changeset": review_snapshot(evidence_by_program[program_id].values()),
             "eligibility": eligibility_for_profile(evidence_by_program[program_id].values())}
            for identifier, program_id, program, sponsor, _ in sorted(
                candidates, key=lambda row: (row[4], str(row[0]))
            )
        ],
    }


def ranked(engine, query, offset, limit, lead_id=None, activity_from=None, activity_to=None, sort="score_desc", include_ids=None, exclude_ids=None):
    profile = ACTIVE_PROFILE
    candidates, evidence_by_program = load_candidates(engine)
    today = datetime.now(timezone.utc).date()
    results = []
    total_available = 0
    for identifier, program_id, program, sponsor, _ in candidates:
        if lead_id is not None and identifier != lead_id:
            continue
        if lead_id is None and (include_ids is not None and identifier not in include_ids or exclude_ids is not None and identifier in exclude_ids):
            continue
        evidence = list(evidence_by_program[program_id].values())
        searchable = " ".join([program, sponsor, *(item["title"] + " " + item["url"] for item in evidence)])
        if query and query.casefold() not in searchable.casefold():
            continue
        total_available += 1
        first_observed = min((item["first_observed_at"] for item in evidence if item["first_observed_at"]), default=None)
        last_changed = max((item["last_changed_at"] for item in evidence if item["last_changed_at"]), default=None)
        if lead_id is None and activity_from is not None and not any(
            value is not None and activity_from <= value < activity_to for value in (first_observed, last_changed)
        ):
            continue
        reasons = score(evidence, profile, today)
        results.append({
            "id": identifier, "program": program, "sponsor": sponsor,
            "score": sum(reason["points"] for reason in reasons),
            "priority": priority(evidence),
            "reasons": reasons, "evidence": evidence, "changeset": review_snapshot(evidence),
            "eligibility": eligibility_for_profile(evidence),
        })
    priority_order = {"high": 0, "medium": 1, "low": 2}
    if sort == "score_asc":
        results.sort(key=lambda result: (result["score"], priority_order[result["priority"]["level"]], result["sponsor"].casefold(), str(result["id"])))
    elif sort == "priority":
        results.sort(key=lambda result: (priority_order[result["priority"]["level"]], -result["score"], result["sponsor"].casefold(), str(result["id"])))
    else:
        results.sort(key=lambda result: (-result["score"], priority_order[result["priority"]["level"]], result["sponsor"].casefold(), str(result["id"])))
    return {"total": len(results), "total_available": total_available, "items": results[offset:offset + limit], "profile_id": profile.id}
