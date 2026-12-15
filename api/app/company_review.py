"""Review queue for independently fetched publisher pages."""
import hashlib
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, build_opener

from sqlalchemy import and_, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Evidence, FundingEvent, Lead, Program, SourceRecord, Sponsor, Study, Tender
from app.profiles import ACTIVE_PROFILE
from app.relevance import source_matches
from app.http_safety import NoRedirect

# Each route is reviewed before enabling automated fetches.
PUBLISHERS = {
    "www.berlinheals.com": ("Berlin Heals Holding AG", "/en/papers-and-press/press-releases/"),
    "ir.cytokinetics.com": ("Cytokinetics", "/press-releases/press-release-details/"),
    "abbott.mediaroom.com": ("Abbott", r"/\d{4}-\d{2}-\d{2}-[^/]+/?$"),
    "ir.edwards.com": ("Edwards Lifesciences", r"/news/news-details/\d{4}/[^/]+(?:/default\.aspx)?/?$"),
    "news.medtronic.com": ("Medtronic", r"/[^/]*(?:trial|study|clinical)[^/]+/?$"),
}


def specialty_terms():
    return list(dict.fromkeys(ACTIVE_PROFILE.market.indications + ACTIVE_PROFILE.scoring_fit_terms))


def matches_specialty(title, description):
    content = f"{title} {description or ''}"
    return any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", content, re.I)
               for term in specialty_terms())


class Publication(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.study_ids = set()
        self.visible_text = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "meta" and values.get("content"):
            self.meta[values.get("property") or values.get("name")] = values["content"]
        if tag == "a":
            href = values.get("href") or ""
            prefix = "https://clinicaltrials.gov/study/NCT"
            if href.startswith(prefix):
                identifier = urlsplit(href).path.split("/")[-1]
                if len(identifier) == 11 and identifier[3:].isdigit():
                    self.study_ids.add(identifier)

    def handle_data(self, data):
        if data.strip():
            self.visible_text.append(data.strip())


def approved_route(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in PUBLISHERS or parts.hostname not in ACTIVE_PROFILE.company_publishers:
        return False
    try:
        unsafe = parts.username or parts.password or parts.port not in (None, 443)
    except ValueError:
        return False
    if unsafe:
        return False
    _, route = PUBLISHERS[parts.hostname]
    return bool(re.match(route, parts.path, re.IGNORECASE) and parts.path != route)


def publisher_page(url):
    """Follow at most two redirects within the same approved publisher host."""
    start_host = urlsplit(url).hostname
    opener = build_opener(NoRedirect())
    for _ in range(3):
        if not approved_route(url) or urlsplit(url).hostname != start_host:
            raise ValueError("Publisher destination is outside its approved route")
        request = Request(url, headers={"User-Agent": "CRO Sponsor Intelligence Pilot/1.0"})
        try:
            with opener.open(request, timeout=8) as response:
                if response.headers.get_content_type() != "text/html":
                    raise ValueError("Expected publisher HTML")
                page = response.read(2_000_001)
            if len(page) > 2_000_000:
                raise ValueError("Publisher page exceeds size limit")
            return url, page
        except HTTPError as error:
            if error.code not in (301, 302, 307, 308) or not error.headers.get("Location"):
                raise
            url = urljoin(url, error.headers["Location"])
    raise ValueError("Publisher redirected more than twice")


def collect_originals(engine, links, provider="openrouter_web_search"):
    from app.clinicaltrials import six_months_before

    queued = errors = attempts = stale = unknown_date = 0
    outside_routes = already_stored = irrelevant = limit_skipped = 0
    now = datetime.now(timezone.utc)
    for hit in links:
        parts = urlsplit(hit)
        if not approved_route(hit):
            outside_routes += 1
            continue
        publisher, _ = PUBLISHERS[parts.netloc]
        route_year = re.search(r"/(20\d{2})(?:/|-)", parts.path)
        if route_year and int(route_year[1]) < now.year - 1:
            stale += 1
            continue
        if attempts >= 5:
            limit_skipped += 1
            continue
        attempts += 1
        try:
            fetch_url = urlunsplit(("https", parts.netloc, parts.path, "", ""))
            final_url, page = publisher_page(fetch_url)
            final_parts = urlsplit(final_url)
            path = final_parts.path.removesuffix("/default.aspx").rstrip("/")
            url = urlunsplit(("https", final_parts.netloc, path, "", ""))
            with Session(engine) as session:
                if session.scalar(select(SourceRecord.id).where(
                    SourceRecord.source_key == "company_news",
                    SourceRecord.external_id.in_((url, url + "/", url + "/default.aspx")),
                )):
                    already_stored += 1
                    continue
            publication = Publication()
            publication.feed(page.decode("utf-8", errors="replace"))
            title = publication.meta.get("og:title", "").strip()
            if not title:
                raise ValueError("Missing publisher title")
            description = publication.meta.get("og:description", "").strip()[:500]
            if not matches_specialty(title, description):
                irrelevant += 1
                continue
            date = publication.meta.get("article:published_time")
            published = datetime.fromisoformat(date.replace("Z", "+00:00")) if date else None
            if published and published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
            date_basis = "publisher_metadata" if published else None
            if published is None and final_parts.netloc == "abbott.mediaroom.com":
                path_date = re.match(r"/(\d{4}-\d{2}-\d{2})-", final_parts.path)
                if path_date:
                    published = datetime.fromisoformat(path_date.group(1)).replace(tzinfo=timezone.utc)
                    date_basis = "publisher_url"
            if published is None and final_parts.netloc == "www.berlinheals.com":
                visible = " ".join(publication.visible_text)
                match = re.search(r"Publication date\s+([A-Z][a-z]+ \d{1,2}, 20\d{2})", visible)
                if match:
                    published = datetime.strptime(match[1], "%B %d, %Y").replace(tzinfo=timezone.utc)
                    date_basis = "publisher_page"
            if published is None:
                unknown_date += 1
                continue
            if not six_months_before(now) <= published <= now:
                stale += 1
                continue
        except (OSError, ValueError):
            errors += 1
            continue
        with Session(engine) as session, session.begin():
            inserted = session.scalar(insert(SourceRecord).values(
                source_key="company_news", external_id=url, canonical_url=url, publisher=publisher,
                first_observed_at=datetime.now(timezone.utc),
                title=title[:500], published_at=published,
                content_hash=hashlib.sha256(page).hexdigest(),
                metadata_json={"discovery_provider": provider, "review_status": "pending",
                               "profile_id": ACTIVE_PROFILE.id, "summary": description,
                               "published_date_basis": date_basis,
                               "study_ids": sorted(publication.study_ids)},
            ).on_conflict_do_nothing(index_elements=["source_key", "external_id"]).returning(SourceRecord.id))
            queued += int(inserted is not None)
    return queued, errors, {"stale": stale, "unknown_date": unknown_date,
                            "outside_routes": outside_routes, "already_stored": already_stored,
                            "irrelevant": irrelevant, "limit_skipped": limit_skipped}


def pending():
    # TED notices may have several lots. Keep a notice actionable while any
    # published lot deadline has not elapsed; unknown deadlines stay unknown.
    deadlines = func.jsonb_array_elements_text(
        func.coalesce(SourceRecord.metadata_json["lot_deadlines"], text("'[]'::jsonb"))
    ).table_valued("value").alias("lot_deadline")
    latest_deadline = select(func.max(deadlines.c.value)).scalar_subquery()
    expired = and_(SourceRecord.source_key == "ted",
                   SourceRecord.metadata_json["stage"].astext == "Competition notice",
                   latest_deadline.is_not(None),
                   latest_deadline < datetime.now(timezone.utc).date().isoformat())
    return select(SourceRecord).where(
        SourceRecord.source_key.in_(("company_news", "eib", "cordis", "ted")),
        SourceRecord.metadata_json["review_status"].astext == "pending",
        SourceRecord.metadata_json["profile_id"].astext == ACTIVE_PROFILE.id,
        ~expired,
        source_matches(),
    )


def confirm(session, record_id):
    session.execute(text("SELECT pg_advisory_xact_lock(18472201)"))
    record = session.scalar(pending().where(SourceRecord.id == record_id))
    if record is None:
        return False

    if record.source_key == "ted":
        data = record.metadata_json
        tender = session.scalar(select(Tender).filter_by(source_record_id=record.id))
        if tender is None:
            tender = Tender(profile_id=ACTIVE_PROFILE.id, source_record_id=record.id,
                            notice_id=record.external_id)
            session.add(tender)
        tender.buyer = data["buyer"][:500]
        tender.title = record.title
        tender.procurement_stage = data["stage"]
        tender.deadline = (
            datetime.fromisoformat(data["deadline"]).replace(tzinfo=timezone.utc) if data["deadline"] else None
        )
        tender.geography = data["countries"]
        record.metadata_json = {**data, "review_status": "confirmed"}
        return {"lead_id": None}

    profile_id = ACTIVE_PROFILE.id
    funding = record.source_key in ("eib", "cordis")
    sponsor_name = record.metadata_json["promoter"] if funding else record.publisher
    sponsors = list(session.scalars(select(Sponsor).filter_by(name=sponsor_name).order_by(Sponsor.id)))
    sponsor_ids = [sponsor.id for sponsor in sponsors]
    matches = session.execute(
        select(Study.external_id, Program)
        .join(Program, Program.id == Study.program_id)
        .where(Program.profile_id == profile_id, Program.sponsor_id.in_(sponsor_ids),
               Study.registry_name == "clinicaltrials_gov",
               Study.external_id.in_(record.metadata_json["study_ids"]))
    ).all()
    program_match = None
    match_reason = None
    if record.source_key == "eib":
        for key, reviewed in ACTIVE_PROFILE.reviewed_programs.items():
            if record.external_id not in reviewed.funding_project_ids:
                continue
            program_match = session.scalar(
                select(Program).join(Sponsor).where(
                    Program.profile_id == profile_id, Program.normalized_name == key,
                    Sponsor.name == reviewed.sponsor,
                )
            )
            if program_match is not None:
                match_reason = reviewed.rationale
                break
    if program_match is not None:
        study_id, program = None, program_match
    elif len(matches) == 1:
        study_id, program = matches[0]
    else:
        study_id = None
        sponsor = sponsors[0] if sponsors else Sponsor(name=sponsor_name)
        if not sponsors:
            session.add(sponsor)
            session.flush()
        program_key = f"publication:{record.id}"
        program = session.scalar(select(Program).filter_by(
            profile_id=profile_id, sponsor_id=sponsor.id, normalized_name=program_key
        ))
        if program is None:
            program = Program(profile_id=profile_id, sponsor_id=sponsor.id,
                              normalized_name=program_key, display_name=record.title[:300])
            session.add(program)
            session.flush()
    lead = session.scalar(select(Lead).filter_by(profile_id=profile_id, program_id=program.id))
    if lead is None:
        lead = Lead(profile_id=profile_id, program_id=program.id)
        session.add(lead)
        session.flush()
    claim_type = "funding" if funding else "company_announcement"
    evidence = session.scalar(select(Evidence).filter_by(
        program_id=program.id, source_record_id=record.id, claim_type=claim_type
    ))
    if evidence is None:
        evidence = Evidence(program_id=program.id, source_record_id=record.id, claim_type=claim_type)
        session.add(evidence)
    evidence.event_date = record.published_at
    evidence.claims = {"summary": record.metadata_json["summary"], "reviewed_study_id": study_id,
                       "match_basis": match_reason,
                       "project_description": record.metadata_json.get("project_description")}
    if funding:
        event = session.scalar(select(FundingEvent).filter_by(program_id=program.id, source_record_id=record.id))
        if event is None:
            event = FundingEvent(program_id=program.id, source_record_id=record.id)
            session.add(event)
        event.amount = record.metadata_json["amount"]
        event.funding_type = "EIB financing" if record.source_key == "eib" else "EU grant"
        event.intended_use = record.metadata_json.get("project_description")
        event.investors = [record.publisher if record.source_key == "eib" else "European Union"]
        event.announced_at = record.published_at
    record.metadata_json = {**record.metadata_json, "review_status": "confirmed"}
    return {"lead_id": lead.id}
