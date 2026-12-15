"""Collect public EU procurement notices relevant to clinical research."""
import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import SourceRecord
from app.profiles import ACTIVE_PROFILE

URL = "https://api.ted.europa.eu/v3/notices/search"
PAGE_SIZE = 100
MAX_PAGES = 10
SERVICE_QUERY = ('FT ~ "clinical research organization" OR FT ~ "clinical research organisation" '
                 'OR FT ~ "clinical trial management" OR FT ~ "clinical trial monitoring"')
FIELDS = (
    "publication-number", "publication-date", "notice-title", "notice-type",
    "description-proc", "description-lot",
    "organisation-name-buyer", "deadline-receipt-tender-date-lot", "organisation-country-buyer",
)
STAGES = {"cn-standard": "Competition notice", "can-standard": "Award/result notice",
          "veat": "Voluntary ex ante transparency notice"}


def page(query, number):
    from app.http_safety import NoRedirect

    payload = {"query": query, "fields": FIELDS, "limit": PAGE_SIZE, "page": number, "scope": "ALL"}
    request = Request(URL, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json", "Accept": "application/json"})
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        return json.load(response)


def localized(value):
    values = value.get("eng") or next(iter(value.values()), "")
    return "; ".join(values) if isinstance(values, list) else values


def collect(engine):
    from app.clinicaltrials import six_months_before

    now = datetime.now(timezone.utc)
    specialties = " OR ".join(f"FT ~ {json.dumps(term, ensure_ascii=False)}" for term in ACTIVE_PROFILE.queries.ted)
    # Service-only matches can belong to unrelated specialties. Require a
    # profile term for both service and clinical-trial searches.
    signal = f'({SERVICE_QUERY} OR FT ~ "clinical trial") AND ({specialties})' if specialties else 'FT ~ "__no_configured_specialty__"'
    query = f"({signal}) AND PD = ({six_months_before(now):%Y%m%d} <> {now:%Y%m%d})"
    counts = {"new": 0, "updated": 0, "queued": 0}
    seen, errors = set(), []
    received = 0
    for number in range(1, MAX_PAGES + 1):
        try:
            result = page(query, number)
            notices = result["notices"]
            if result.get("timedOut"):
                errors.append("TED search timed out; results may be incomplete.")
        except (OSError, ValueError, KeyError) as error:
            status = f"HTTP {error.code}" if isinstance(error, HTTPError) else "unavailable"
            errors.append(f"TED search page {number}: {status}.")
            break
        for notice in notices:
            identifier = notice.get("publication-number", "")
            if not re.fullmatch(r"[0-9]+-[0-9]{4}", identifier) or identifier in seen:
                continue
            seen.add(identifier)
            title = localized(notice.get("notice-title") or {})
            if not title:
                errors.append(f"TED notice {identifier} has no title.")
                continue
            if re.search(r"software package|systemu klasy CTMS", title, re.IGNORECASE):
                continue
            description_parts = [localized(notice.get(field) or {}) for field in ("description-proc", "description-lot")]
            description = " ".join(dict.fromkeys(part for part in description_parts if part))[:8000]
            from app.company_review import matches_specialty
            if not matches_specialty(title, description):
                continue
            buyer = localized(notice.get("organisation-name-buyer") or {}) or "Buyer not available"
            stage = STAGES.get(notice.get("notice-type"), notice.get("notice-type") or "Unknown")
            deadline_values = sorted({value[:10] for value in (notice.get("deadline-receipt-tender-date-lot") or [])
                                      if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", value)})
            published = datetime.fromisoformat(notice["publication-date"][:10]).replace(tzinfo=timezone.utc)
            deadline = deadline_values[0] if deadline_values else None
            summary = f"{buyer} · {stage}"
            if deadline:
                summary += f" · Earliest published lot deadline: {deadline}"
            if description:
                summary += f" · Notice description: {description[:500]}"
            data = {"profile_id": ACTIVE_PROFILE.id, "review_status": "pending", "buyer": buyer,
                    "stage": stage, "deadline": deadline, "lot_deadlines": deadline_values,
                    "countries": sorted(set(notice.get("organisation-country-buyer") or [])),
                    "summary": summary, "notice_description": description}
            digest = hashlib.sha256(json.dumps([title, str(published), data], sort_keys=True).encode()).hexdigest()
            with Session(engine) as session, session.begin():
                session.execute(text("SELECT pg_advisory_xact_lock(18472201)"))
                row = session.scalar(select(SourceRecord).filter_by(source_key="ted", external_id=identifier))
                if row:
                    data["review_status"] = row.metadata_json.get("review_status", "pending")
                if row and row.content_hash == digest:
                    continue
                counts["new" if row is None else "updated"] += 1
                if row is None:
                    row = SourceRecord(source_key="ted", external_id=identifier, publisher="TED",
                                       canonical_url=f"https://ted.europa.eu/en/notice/-/detail/{identifier}")
                    row.first_observed_at = datetime.now(timezone.utc)
                    session.add(row)
                else:
                    row.last_changed_at = datetime.now(timezone.utc)
                row.title, row.published_at, row.metadata_json, row.content_hash = title, published, data, digest
                counts["queued"] += 1
        received += len(notices)
        if not notices or received >= result["totalNoticeCount"]:
            break
    else:
        errors.append(f"TED search reached the {PAGE_SIZE * MAX_PAGES}-notice limit.")
    status = ("partial" if seen else "failed") if errors else "completed"
    return status, len(seen), counts, " ".join(dict.fromkeys(errors)) or None
