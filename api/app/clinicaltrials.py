"""ClinicalTrials.gov registry import for the active pilot profile."""
import argparse
import calendar
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import urlopen

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.main import engine
from app.models import Evidence, Lead, Program, SourceCheckpoint, SourceRecord, Sponsor, Study
from app.profiles import ACTIVE_PROFILE

SOURCE = "clinicaltrials_gov"
API = "https://clinicaltrials.gov/api/v2/studies"


def six_months_before(now):
    year, month = divmod(now.year * 12 + now.month - 7, 12)
    return now.replace(year=year, month=month + 1, day=min(now.day, calendar.monthrange(year, month + 1)[1]))


def collect(profile, start, end, page_limit=None):
    seen = set()
    for indication in profile.market.indications:
        params = {
            "query.cond": indication,
            "filter.advanced": f"AREA[LastUpdatePostDate]RANGE[{start.date()}, {end.date()}]",
            "pageSize": 5 if page_limit else 100,
            "fields": "NCTId,BriefTitle,LeadSponsorName,LeadSponsorClass,Phase,OverallStatus,LocationCountry,StudyFirstPostDate,LastUpdatePostDate,Condition,InterventionName,StartDate,StartDateType",
        }
        pages = 0
        while True:
            with urlopen(f"{API}?{urlencode(params)}", timeout=30) as response:
                data = json.load(response)
            for record in data["studies"]:
                protocol = record["protocolSection"]
                identifier = protocol["identificationModule"]["nctId"]
                conditions = protocol.get("conditionsModule", {}).get("conditions", [])
                title = protocol["identificationModule"].get("briefTitle", "")
                terms = profile.market.indications + profile.scoring_fit_terms
                relevant = any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)",
                                         " ".join([title, *conditions]), re.I) for term in terms)
                if relevant and identifier not in seen:
                    seen.add(identifier)
                    yield protocol
            pages += 1
            token = data.get("nextPageToken")
            if not token or (page_limit and pages >= page_limit):
                break
            if token == params.get("pageToken"):
                raise RuntimeError("Registry returned a repeated page token")
            params["pageToken"] = token


def posted(status, key):
    value = status.get(key, {}).get("date")
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc) if value else None


def persist(session, profile, protocol, now):
    identification = protocol["identificationModule"]
    identifier = identification["nctId"]
    title = identification["briefTitle"]
    sponsor_name = protocol["sponsorCollaboratorsModule"]["leadSponsor"]["name"]
    status = protocol.get("statusModule", {})
    first = posted(status, "studyFirstPostDateStruct")
    updated = posted(status, "lastUpdatePostDateStruct")
    url = f"https://clinicaltrials.gov/study/{identifier}"
    phase = ", ".join(protocol.get("designModule", {}).get("phases", [])) or None
    countries = sorted({item["country"] for item in protocol.get("contactsLocationsModule", {}).get("locations", []) if item.get("country")})
    sponsor_class = protocol["sponsorCollaboratorsModule"]["leadSponsor"].get("class")
    payload = {"sponsor": sponsor_name, "sponsor_class": sponsor_class, "status": status.get("overallStatus"), "phase": phase, "countries": countries}
    start = status.get("startDateStruct", {})
    if start.get("date"):
        payload["start_date"] = " · ".join(filter(None, (start["date"], start.get("type"))))
    conditions = protocol.get("conditionsModule", {}).get("conditions", [])
    interventions = [item["name"] for item in protocol.get("armsInterventionsModule", {}).get("interventions", [])
                     if item.get("name")]
    if conditions:
        payload["conditions"] = conditions
    if interventions:
        payload["interventions"] = interventions
    digest = hashlib.sha256(json.dumps([title, payload, str(first), str(updated)], sort_keys=True).encode()).hexdigest()

    sponsor = session.scalar(select(Sponsor).where(Sponsor.name == sponsor_name).order_by(Sponsor.id).limit(1))
    if sponsor is None:
        sponsor = Sponsor(name=sponsor_name)
        session.add(sponsor)
        session.flush()
    reviewed = next(((key, item) for key, item in profile.reviewed_programs.items()
                     if identifier in item.registry_ids and item.sponsor.casefold() == sponsor_name.casefold()), None)
    program_key, display_name = (reviewed[0], reviewed[1].title) if reviewed else (identifier, title)
    program = session.scalar(select(Program).filter_by(profile_id=profile.id, sponsor_id=sponsor.id, normalized_name=program_key))
    if program is None:
        program = Program(profile_id=profile.id, sponsor_id=sponsor.id, normalized_name=program_key, display_name=display_name[:300])
        session.add(program)
        session.flush()
    study = session.scalar(select(Study).filter_by(registry_name=SOURCE, external_id=identifier))
    if study is None:
        study = Study(registry_name=SOURCE, external_id=identifier, program_id=program.id)
        session.add(study)
    elif study.program_id != program.id:
        raise ValueError(f"Existing study {identifier} is assigned to another program; review before relinking.")
    study.title, study.phase, study.status = title, phase, payload["status"]
    study.countries, study.source_url, study.registry_payload = countries, url, payload
    study.first_posted_at, study.last_updated_at = first, updated

    record = session.scalar(select(SourceRecord).filter_by(source_key=SOURCE, external_id=identifier))
    if record is None:
        record = SourceRecord(source_key=SOURCE, external_id=identifier, canonical_url=url, publisher="ClinicalTrials.gov")
        record.first_observed_at = now
        session.add(record)
    elif record.content_hash != digest:
        record.last_changed_at = now
    record.title, record.published_at, record.retrieved_at = title, first, now
    record.content_hash, record.metadata_json = digest, payload
    session.flush()
    evidence = session.scalar(select(Evidence).filter_by(program_id=program.id, source_record_id=record.id, claim_type="registry_listing"))
    if evidence is None:
        evidence = Evidence(program_id=program.id, source_record_id=record.id, claim_type="registry_listing")
        session.add(evidence)
    evidence.claims, evidence.event_date = payload, updated
    if session.scalar(select(Lead).filter_by(profile_id=profile.id, program_id=program.id)) is None:
        session.add(Lead(profile_id=profile.id, program_id=program.id))


def run(page_limit=None, collector=collect, *, changes=None):
    profile = ACTIVE_PROFILE
    now = datetime.now(timezone.utc)
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(18472201)"))
        checkpoint = session.scalar(select(SourceCheckpoint).filter_by(profile_id=profile.id, source_key=SOURCE))
        start = checkpoint.last_success_at - timedelta(days=2) if checkpoint and checkpoint.last_success_at else six_months_before(now)
        count = 0
        for protocol in collector(profile, start, now, page_limit):
            identifier = protocol["identificationModule"]["nctId"]
            lookup = select(SourceRecord.content_hash).filter_by(source_key=SOURCE, external_id=identifier)
            before = session.scalar(lookup) if changes is not None else None
            persist(session, profile, protocol, now)
            if changes is not None:
                if before is None:
                    changes["new"] += 1
                elif before != session.scalar(lookup):
                    changes["updated"] += 1
            count += 1
        if not page_limit:
            if checkpoint is None:
                checkpoint = SourceCheckpoint(profile_id=profile.id, source_key=SOURCE)
                session.add(checkpoint)
            checkpoint.last_success_at = now
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", action="store_true", help="Fetch up to five records per indication without advancing the checkpoint.")
    args = parser.parse_args()
    print(f"Processed {run(page_limit=1 if args.sample else None)} registry records.")
