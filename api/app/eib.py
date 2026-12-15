"""Discover and monitor signed European Investment Bank projects."""
import hashlib
import json
import re
from datetime import datetime, timezone
from html import unescape
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import SourceRecord
from app.profiles import ACTIVE_PROFILE

CATALOGUE = "https://www.eib.org/provider-eib-plr/app/loans/list"


def fetch(url, accept):
    from app.http_safety import NoRedirect

    request = Request(url, headers={"User-Agent": "CRO Sponsor Intelligence Pilot/1.0", "Accept": accept})
    with build_opener(NoRedirect()).open(request, timeout=12) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("EIB page too large")
    return raw.decode("utf-8")


def discover(now):
    from app.clinicaltrials import six_months_before

    start = six_months_before(now).date()
    matches = set()
    terms = ACTIVE_PROFILE.queries.eib
    if not terms:
        return matches, False
    relevance = re.compile(r"\b(?:" + "|".join(re.escape(term) for term in terms) + r")\b", re.IGNORECASE)
    for page_number in range(12):
        parameters = urlencode({
            "language": "en", "defaultLanguage": "en", "pageable": "true",
            "pageNumber": page_number, "itemPerPage": 100,
            "sortColumn": "loanParts.loanPartStatus.statusDate", "sortDir": "desc",
            "loanPartYearFrom": start.year,
        })
        payload = json.loads(fetch(f"{CATALOGUE}?{parameters}", "application/json"))
        if payload.get("valid") is not True:
            raise ValueError("Invalid catalogue response")
        rows = payload["data"]
        for row in rows:
            signed = datetime.strptime(row["additionalInformation"][-1], "%d %B %Y").date()
            if signed < start:
                return matches, False
            project_id = row["id"]
            description = f'{row.get("title") or ""} {row.get("description") or ""}'
            if signed <= now.date() and re.fullmatch(r"[0-9]{8}", project_id) and relevance.search(description):
                matches.add(project_id)
        if not rows or (page_number + 1) * payload["itemPerPage"] >= payload["totalItems"]:
            return matches, False
    return matches, True


def project(project_id, promoter=None):
    url = f"https://www.eib.org/en/projects/all/{project_id}"
    html = fetch(url, "text/html")
    page = " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())
    sheet = page.split("Summary sheet", 1)[1]
    fields = re.search(
        rf"Release date (\d{{1,2}} [A-Za-z]+ \d{{4}}) Status Reference "
        rf"(Signed) \| (\d{{2}}/\d{{2}}/\d{{4}}) {project_id} Project name Promoter - financial intermediary "
        rf"(.+?) (.+?) Proposed EIB finance",
        sheet,
    )
    if fields is None:
        raise ValueError("EIB project sheet fields were not recognized")
    release, stage, signature, _, _ = fields.groups()
    identity = re.search(
        r"Promoter - financial intermediary\s*</div>.*?data-sheet--x-small[^>]*>\s*([^<]+)"
        r".*?data-sheet--x-small[^>]*>\s*([^<]+)", html, re.DOTALL
    )
    if identity is None:
        raise ValueError("EIB promoter field not recognized")
    title, actual_promoter = (unescape(value.strip()) for value in identity.groups())
    if promoter and promoter.casefold() != actual_promoter.casefold():
        raise ValueError("EIB promoter mismatch")
    promoter = actual_promoter
    signed_amount = re.search(rf"{re.escape(signature)}\s*:\s*€\s*([\d,]+)", page)
    amount = f"EUR {signed_amount[1]}" if signed_amount else None
    published = datetime.strptime(release, "%d %B %Y").replace(tzinfo=timezone.utc)
    description = re.search(r"Description Objectives (.+?)(?: Additionality and Impact| Procurement| Environmental)\b", sheet)
    project_description = description.group(1).strip() if description else None
    metadata = {
        "profile_id": ACTIVE_PROFILE.id, "review_status": "pending", "promoter": promoter,
        "project_id": project_id, "funding_status": stage, "amount": amount,
        "signature_date": datetime.strptime(signature, "%d/%m/%Y").date().isoformat(),
        "project_description": project_description,
        "summary": f"{promoter} · {stage} {signature}" + (f" · {amount}" if amount else ""),
        "study_ids": [],
    }
    return url, title, published, metadata


def collect(engine):
    counts = {"new": 0, "updated": 0, "queued": 0}
    errors = []
    projects = dict(ACTIVE_PROFILE.eib_projects)
    try:
        discovered, capped = discover(datetime.now(timezone.utc))
        for project_id in sorted(discovered):
            projects.setdefault(project_id, None)
        if capped:
            errors.append("EIB catalogue page limit reached.")
    except HTTPError as error:
        errors.append(f"EIB catalogue returned HTTP {error.code}.")
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        errors.append("EIB catalogue could not be read.")
    seen = 0
    for project_id, promoter in projects.items():
        try:
            url, title, published, metadata = project(project_id, promoter)
        except HTTPError as error:
            errors.append(f"EIB project {project_id} returned HTTP {error.code}.")
            continue
        except (OSError, ValueError, IndexError):
            errors.append(f"EIB project {project_id} did not return a readable signed project sheet.")
            continue
        seen += 1
        from app.company_review import matches_specialty
        if not matches_specialty(title, metadata.get("project_description")):
            continue
        digest = hashlib.sha256(json.dumps([title, published.isoformat(), metadata], sort_keys=True).encode()).hexdigest()
        with Session(engine) as session, session.begin():
            session.execute(text("SELECT pg_advisory_xact_lock(18472201)"))
            record = session.scalar(select(SourceRecord).filter_by(source_key="eib", external_id=project_id))
            if record and record.content_hash == digest:
                continue
            counts["new" if record is None else "updated"] += 1
            if record is None:
                record = SourceRecord(source_key="eib", external_id=project_id, canonical_url=url,
                                      publisher="European Investment Bank")
                record.first_observed_at = datetime.now(timezone.utc)
                session.add(record)
            else:
                record.last_changed_at = datetime.now(timezone.utc)
            record.title, record.published_at, record.content_hash = title, published, digest
            record.metadata_json = metadata
            counts["queued"] += 1
    status = ("partial" if seen else "failed") if errors else "completed"
    return status, seen, counts, " ".join(errors) or None
