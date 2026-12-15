"""Fill missing diabetes registry sponsor classes from exact ClinicalTrials.gov records."""
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database import database_url
from app.models import Evidence, Program, SourceRecord, Sponsor, Study
from app.profiles import ACTIVE_PROFILE

API = "https://clinicaltrials.gov/api/v2/studies"
CLASSES = {"INDUSTRY", "OTHER", "NIH", "FED", "OTHER_GOV", "NETWORK", "INDIV"}
BATCH = 100


def normalize(value):
    return " ".join((value or "").casefold().split())


def run(engine):
    if ACTIVE_PROFILE.id != "diabetes":
        raise ValueError("Diabetes profile required")
    with Session(engine) as session:
        db, role = session.execute(text("select current_database(), current_user")).one()
        if (db, role) != ("sponsor_intelligence_diabetes", "sponsor_diabetes"):
            raise ValueError("Diabetes database and restricted application role required")
        rows = session.execute(select(SourceRecord.external_id).join(Evidence, Evidence.source_record_id == SourceRecord.id)
            .join(Program, Program.id == Evidence.program_id).where(Program.profile_id == "diabetes",
                SourceRecord.source_key == "clinicaltrials_gov", Evidence.claim_type == "registry_listing",
                Evidence.claims["sponsor_class"].astext.is_(None)).distinct()).scalars().all()
    ids = sorted(i for i in rows if re.fullmatch(r"NCT\d{8}", i or ""))
    counts = {"targets": len(ids), "returned": 0, "updated": 0, "name_mismatch": 0,
              "missing_or_invalid": 0, "failed_batches": 0}
    for index in range(0, len(ids), BATCH):
        chunk = ids[index:index+BATCH]
        params = {"filter.ids": ",".join(chunk), "fields": "NCTId,LeadSponsorName,LeadSponsorClass,LastUpdatePostDate", "pageSize": BATCH}
        try:
            studies = []
            tokens = set()
            while True:
                with urlopen(API + "?" + urlencode(params), timeout=40) as response:
                    data = json.load(response)
                if not isinstance(data.get("studies"), list):
                    raise ValueError("Invalid registry response")
                studies.extend(data["studies"])
                token = data.get("nextPageToken")
                if not token:
                    break
                if token in tokens or len(studies) > BATCH:
                    raise ValueError("Unexpected registry pagination")
                tokens.add(token)
                params["pageToken"] = token
        except Exception as error:
            counts["failed_batches"] += 1
            print(json.dumps({"batch": index // BATCH + 1, "error": type(error).__name__}), flush=True)
            continue
        values = {}
        for entry in studies:
            p = entry.get("protocolSection", {})
            ident = p.get("identificationModule", {}).get("nctId")
            sponsor = p.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {})
            if ident in chunk and sponsor.get("class") in CLASSES and sponsor.get("name"):
                values[ident] = (sponsor["name"], sponsor["class"], p.get("statusModule", {}).get("lastUpdatePostDateStruct", {}).get("date"))
        counts["returned"] += len(values)
        counts["missing_or_invalid"] += len(chunk) - len(values)
        with Session(engine) as session, session.begin():
            for ident, (name, kind, updated) in values.items():
                records = session.execute(select(Evidence, SourceRecord, Program, Sponsor, Study)
                    .join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
                    .join(Program, Program.id == Evidence.program_id).join(Sponsor, Sponsor.id == Program.sponsor_id)
                    .join(Study, (Study.program_id == Program.id) & (Study.external_id == SourceRecord.external_id) & (Study.registry_name == "clinicaltrials_gov"))
                    .where(Program.profile_id == "diabetes", SourceRecord.source_key == "clinicaltrials_gov",
                           SourceRecord.external_id == ident, Evidence.claim_type == "registry_listing")
                    .with_for_update(of=(Evidence, SourceRecord, Study))).all()
                for evidence, source, program, sponsor, study in records:
                    if normalize(sponsor.name) != normalize(name) or normalize((evidence.claims or {}).get("sponsor")) != normalize(name):
                        counts["name_mismatch"] += 1
                        continue
                    if (evidence.claims or {}).get("sponsor_class") is not None:
                        continue
                    provenance = {"url": f"{API}/{ident}", "retrieved_at": datetime.now(timezone.utc).isoformat(), "registry_updated": updated}
                    evidence.claims = {**(evidence.claims or {}), "sponsor_class": kind, "sponsor_class_provenance": provenance}
                    if (study.registry_payload or {}).get("sponsor_class") is None:
                        study.registry_payload = {**(study.registry_payload or {}), "sponsor_class": kind, "sponsor_class_provenance": provenance}
                    if (source.metadata_json or {}).get("sponsor_class") is None:
                        source.metadata_json = {**(source.metadata_json or {}), "sponsor_class": kind, "sponsor_class_provenance": provenance}
                    counts["updated"] += 1
        print(json.dumps({"processed": min(index+BATCH, len(ids)), **counts}), flush=True)
        time.sleep(0.15)
    return counts


if __name__ == "__main__":
    from sqlalchemy import create_engine
    print(json.dumps({"final": run(create_engine(database_url(), pool_pre_ping=True))}), flush=True)
