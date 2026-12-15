"""Diabetes-only registry import and independent company discovery."""
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import company_country, company_directory
from app.models import DirectoryClassification, DirectoryCompany, Evidence, Program, SourceRecord, Sponsor, Study
from app.profiles import ACTIVE_PROFILE
from app.relevance import source_matches, study_matches
from app.lead_ranking import buyer_eligibility

QUERIES = (
    "diabetes biotechnology therapeutics companies clinical trials official websites",
    "type 1 type 2 diabetes insulin drug development companies official sites",
    "continuous glucose monitoring insulin pump diabetes medical device companies official websites",
    "metabolic disease clinical stage biotechnology companies official websites",
)
TERMS = re.compile(r"diabet|glucose|glycemi|glycaemi|insulin|metabolic disease", re.I)
CONFIRMED_DUPLICATES = (("Novo Nordisk A/S", "Novo Nordisk", "novonordisk.com"),
                        ("Beta Bionics, Inc.", "Beta Bionics", "betabionics.com"))


def require_diabetes():
    if ACTIVE_PROFILE.id != "diabetes":
        raise ValueError("Diabetes Atlas requires the diabetes profile")


def buyer_screens(session, sponsor_ids):
    """Use linked profile evidence per program; never treat an Atlas listing as buyer fit."""
    if not sponsor_ids:
        return {}
    studies = set(session.scalars(select(Program.sponsor_id).join(Study, Study.program_id == Program.id)
        .where(Program.profile_id == "diabetes", Program.sponsor_id.in_(sponsor_ids), study_matches())).all())
    groups = {}
    rows = session.execute(select(Program.sponsor_id, Program.id, Evidence.claim_type, Evidence.claims, SourceRecord.canonical_url, SourceRecord.external_id, Evidence.event_date)
        .join(Evidence, Evidence.program_id == Program.id)
        .join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
        .where(Program.profile_id == "diabetes", Program.sponsor_id.in_(sponsor_ids), source_matches(True),
               ((SourceRecord.metadata_json["review_status"].astext.is_(None)) |
                (SourceRecord.metadata_json["review_status"].astext == "confirmed")))
        .order_by(Program.id, SourceRecord.external_id, Evidence.id)).all()
    for sponsor_id, program_id, kind, claims, url, external_id, event_date in rows:
        groups.setdefault(sponsor_id, {}).setdefault(program_id, []).append({"type": kind, "claims": claims or {}, "url": url, "id": external_id,
            "updated_at": event_date.isoformat() if event_date else None})
    result = {}
    for sponsor_id in sponsor_ids:
        screens = [(buyer_eligibility(items), items) for items in groups.get(sponsor_id, {}).values()]
        priority = {"review_buyer_fit": 0, "needs_validation": 1, "outside_scope": 2}
        chosen = min(screens, key=lambda x: priority[x[0]["status"]]) if screens else None
        selected = chosen[0] if chosen else None
        if selected:
            selected["studies"] = [{"id": item["id"], "url": item["url"], "updated_at": item["updated_at"]}
                                   for item in chosen[1] if item["type"] == "registry_listing"]
        result[sponsor_id] = {"diabetes_study_linked": sponsor_id in studies,
                              "buyer_fit": selected or {"status": "needs_validation", "reasons": ["No linked program evidence has been assessed."]}}
    return result


def reconcile_confirmed(engine):
    """Merge only reviewed same-company records, preserving registry and site evidence."""
    require_diabetes()
    merged = 0
    with Session(engine) as session, session.begin():
        for registry_name, site_name, domain in CONFIRMED_DUPLICATES:
            registry = session.scalar(select(DirectoryCompany).where(DirectoryCompany.profile_id == "diabetes", DirectoryCompany.name == registry_name).with_for_update())
            site = session.scalar(select(DirectoryCompany).where(DirectoryCompany.profile_id == "diabetes", DirectoryCompany.name == site_name).with_for_update())
            if not registry or not site or not registry.sponsor_id or site.sponsor_id or site.domain != domain:
                continue
            selected = company_directory.official_url(registry.website_url)
            if not selected or selected[0] != domain or registry.domain not in (None, domain):
                continue
            evidence = dict(registry.sources or {})
            evidence.update({k: v for k, v in (site.sources or {}).items() if k not in evidence})
            evidence["merged_atlas_names"] = sorted(set(evidence.get("merged_atlas_names", []) + [site.name]))
            for field in ("email", "phone", "address"):
                if not getattr(registry, field):
                    setattr(registry, field, getattr(site, field))
            session.delete(site)
            session.flush()
            registry.domain = domain
            registry.sources = evidence
            merged += 1
    return merged


def seed(engine):
    require_diabetes()
    merged = reconcile_confirmed(engine)
    added = updated = 0
    with Session(engine) as session:
        rows = session.execute(select(Sponsor).join(DirectoryClassification,
            DirectoryClassification.sponsor_id == Sponsor.id).where(
            DirectoryClassification.profile_id == "diabetes", DirectoryClassification.kind == "company",
            select(Program.id).where(Program.profile_id == "diabetes", Program.sponsor_id == Sponsor.id).exists())).scalars().all()
        for sponsor in rows:
            entry = session.scalar(select(DirectoryCompany).where(
                DirectoryCompany.profile_id == "diabetes", DirectoryCompany.sponsor_id == sponsor.id))
            if entry is None:
                study = session.scalar(select(Study.source_url).join(Program, Study.program_id == Program.id)
                    .where(Program.profile_id == "diabetes", Program.sponsor_id == sponsor.id).limit(1))
                entry = DirectoryCompany(profile_id="diabetes", sponsor_id=sponsor.id, origin="registry_sponsor",
                    name=sponsor.name, sources={"registry_sponsor_id": str(sponsor.id), "registry_study": study,
                    "classification": "model_from_sponsor_name"})
                session.add(entry)
                added += 1
            sources = dict(entry.sources or {})
            if sponsor.country and (not entry.country or sources.get("country_basis") == "sponsor_estimate"):
                if entry.country != sponsor.country or sources.get("country_evidence") != sponsor.country_evidence:
                    entry.country = sponsor.country
                    sources["country_basis"] = "sponsor_estimate" if (sponsor.country_evidence or {}).get("basis") == "estimated" else "sponsor_record"
                    sources["country_evidence"] = sponsor.country_evidence
                    entry.sources = sources
                    updated += 1
            if sponsor.website_url and not entry.website_url:
                entry.website_url = sponsor.website_url
        session.commit()
    return {"new_atlas_entries": added, "updated_entries": updated, "merged_confirmed_duplicates": merged, "reported_model_cost_usd": 0, "errors": []}


def discover(query, key):
    result, cost, usage = company_country._ask({
        "model": company_directory.MODEL, "reasoning": {"effort": "low"}, "max_tokens": 1500,
        "max_tool_calls": 1, "usage": {"include": True},
        "tools": [{"type": "openrouter:web_search", "parameters": {"engine": "parallel", "mode": "fast", "max_uses": 1, "max_results": 10, "max_total_results": 10, "max_characters": 1000}}],
        "messages": [{"role": "system", "content": "Find diabetes or metabolic disease biopharma, diagnostics or medical device companies. Return JSON only: {\"companies\":[{\"name\":\"...\",\"website\":\"https://official-company-domain/\"}]}. Exclude directories, universities, hospitals, CROs and invented URLs."}, {"role": "user", "content": query}],
    }, key)
    used = (usage.get("server_tool_use_details") or {}).get("web_search_requests")
    if not isinstance(result.get("companies"), list) or not isinstance(used, int) or used < 1:
        raise ValueError("Search response missing companies or web-search usage")
    return result["companies"][:10], cost, used


def run(engine, key, lookup=discover):
    require_diabetes()
    cost = requests = saved = rejected = attempted = 0
    errors = []
    for query in QUERIES:
        if cost >= 0.02 or requests >= 16:
            errors.append("Local discovery budget reached")
            break
        try:
            attempted += 1
            companies, billed, used = lookup(query, key)
            cost += billed
            requests += used
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
            errors.append(type(error).__name__)
            break
        for candidate in companies:
            if not isinstance(candidate, dict) or not isinstance(candidate.get("name"), str):
                continue
            name = candidate["name"].strip()
            selected = company_directory.official_url(candidate.get("website"))
            if not selected or len(name) < 3 or len(name) > 300:
                continue
            domain, home = selected
            try:
                fetched, page = company_directory.fetch_page(home, domain)
                body = " ".join(page.text)
            except (HTTPError, URLError, TimeoutError, ValueError, OSError):
                rejected += 1
                continue
            # A matching name and therapeutic evidence are both required on the original page.
            token = re.sub(r"[^a-z0-9]", "", name.casefold())
            if len(token) < 4 or token not in re.sub(r"[^a-z0-9]", "", body.casefold()) or not TERMS.search(body):
                rejected += 1
                continue
            with Session(engine) as session:
                existing = session.scalar(select(DirectoryCompany).where(DirectoryCompany.profile_id == "diabetes", DirectoryCompany.domain == domain))
                if existing:
                    continue
                entry = session.scalar(select(DirectoryCompany).where(DirectoryCompany.profile_id == "diabetes", DirectoryCompany.name.ilike(name)).limit(1))
                if entry and entry.domain:
                    continue
                if entry is None:
                    entry = DirectoryCompany(profile_id="diabetes", name=name, origin="official_website", sources={})
                    session.add(entry)
                    saved += 1
                entry.domain = domain
                entry.website_url = fetched
                entry.sources = {**(entry.sources or {}), "website": fetched, "checked_pages": [fetched], "discovery_query": query}
                session.commit()
    return {"saved": saved, "attempted_search_queries": attempted, "web_search_requests": requests,
            "reported_cost_usd": round(cost, 8), "rejected_or_unreachable": rejected, "errors": errors}
