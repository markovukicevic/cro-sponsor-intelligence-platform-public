"""Collect public Horizon Europe project factsheets from CORDIS."""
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

BASE = "https://cordis.europa.eu"
PAGE_SIZE = 50
MAX_PAGES_PER_TERM = 5


def fetch(path):
    from app.http_safety import NoRedirect

    request = Request(BASE + path, headers={"Accept": "text/html"})
    with build_opener(NoRedirect()).open(request, timeout=12) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("CORDIS response exceeds the page size limit")
    return data.decode("utf-8")


def field(html, pattern):
    match = re.search(pattern, html, re.DOTALL)
    return " ".join(unescape(match[1]).split()) if match else None


def read_project(project_id, start):
    path = f"/project/id/{project_id}"
    html = fetch(path)
    title = field(html, r"<meta property=['\x22]og:title['\x22]\s+content=['\x22](.*?)\s*\| Project \| Fact Sheet \| HORIZON")
    coordinator = field(html, r'<p class="coordinated coordinated-name">\s*([^<]+)')
    started = field(html, r"Start date</span>\s*([^<]+)")
    signed = field(html, r"EC signature date</span>\s*([^<]+)")
    amount = field(html, r'class="c-project-info__eu">.*?</div>\s*</div>\s*</div>\s*(€[^<]+)')
    objective = field(html, r'<div id="c-objective"[^>]*>.*?<p class="c-article__text">(.*?)</p>')
    if objective:
        objective = " ".join(re.sub(r"<[^>]+>", " ", objective).split())
    if not all((title, coordinator, started, amount)):
        raise ValueError("Project factsheet lacks required funding fields")
    if datetime.strptime(started, "%d %B %Y").date() < start:
        return None
    signature = datetime.strptime(signed, "%d %B %Y").replace(tzinfo=timezone.utc) if signed else None
    metadata = {
        "profile_id": ACTIVE_PROFILE.id, "review_status": "pending", "promoter": coordinator,
        "project_id": project_id, "funding_status": "EU grant", "amount": amount,
        "project_description": objective,
        "summary": f"{coordinator} (coordinator) · Project EU contribution: {amount} · Project start: {started}"
                   + (f" · EC signature: {signed}" if signed else ""),
        "study_ids": [],
    }
    return BASE + path, title, signature, metadata


def collect(engine):
    from app.clinicaltrials import six_months_before

    start = six_months_before(datetime.now(timezone.utc)).date()
    ids, errors = set(), []
    successes = 0
    for term in ACTIVE_PROFILE.queries.cordis:
        for number in range(1, MAX_PAGES_PER_TERM + 1):
            query = urlencode({"q": f'contenttype=project AND programme/code=HORIZON AND startDate>={start} AND "{term}"',
                               "p": number, "num": PAGE_SIZE})
            try:
                html = fetch(f"/search/en?{query}")
                if "<app-cordis-search-results" not in html:
                    raise ValueError("Missing server-rendered search results")
                page_ids = list(dict.fromkeys(re.findall(r'href="/project/id/([0-9]{6,12})"', html)))
                ids.update(page_ids)
                successes += 1
                if len(page_ids) < PAGE_SIZE:
                    break
            except (OSError, ValueError) as error:
                status = f"HTTP {error.code}" if isinstance(error, HTTPError) else "unavailable"
                errors.append(f"CORDIS search ({term}) page {number}: {status}.")
                break
        else:
            errors.append(f"CORDIS search ({term}) reached the {MAX_PAGES_PER_TERM * PAGE_SIZE}-result limit.")
    counts = {"new": 0, "updated": 0, "queued": 0}
    seen = 0
    for project_id in sorted(ids):
        try:
            project = read_project(project_id, start)
        except (OSError, ValueError) as error:
            status = f"HTTP {error.code}" if isinstance(error, HTTPError) else "unreadable factsheet"
            errors.append(f"CORDIS project {project_id}: {status}.")
            continue
        seen += 1
        if project is None:
            continue
        url, title, signature, metadata = project
        from app.company_review import matches_specialty
        if not matches_specialty(title, metadata.get("project_description")):
            continue
        digest = hashlib.sha256(json.dumps([title, str(signature), metadata], sort_keys=True).encode()).hexdigest()
        with Session(engine) as session, session.begin():
            session.execute(text("SELECT pg_advisory_xact_lock(18472201)"))
            row = session.scalar(select(SourceRecord).filter_by(source_key="cordis", external_id=project_id))
            if row:
                metadata["review_status"] = row.metadata_json.get("review_status", "pending")
            if row and row.content_hash == digest:
                continue
            counts["new" if row is None else "updated"] += 1
            if row is None:
                row = SourceRecord(source_key="cordis", external_id=project_id, canonical_url=url, publisher="CORDIS")
                row.first_observed_at = datetime.now(timezone.utc)
                session.add(row)
            else:
                row.last_changed_at = datetime.now(timezone.utc)
            row.title, row.published_at, row.content_hash, row.metadata_json = title, signature, digest, metadata
            counts["queued"] += 1
    state = ("partial" if seen or (successes and not ids) else "failed") if errors else "completed"
    return state, seen, counts, " ".join(errors) or None
