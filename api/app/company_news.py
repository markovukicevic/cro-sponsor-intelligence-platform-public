"""Import the reviewed company announcement for the local pilot."""

import hashlib
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.main import engine
from app.models import BusinessSignal, Evidence, Program, SourceRecord, Sponsor, Study
from app.profiles import ACTIVE_PROFILE

SOURCE = "company_news"
STUDY_ID = "NCT06736574"
PUBLISHER = "Cytokinetics"
URL = "https://ir.cytokinetics.com/press-releases/press-release-details/2026/Cytokinetics-Reports-Third-Quarter-2026-Financial-Results-and-Provides-Business-Update/"
TITLE = "Cytokinetics reports third-quarter 2026 results and business update"
PUBLISHED = datetime(2026, 11, 4, tzinfo=timezone.utc)
SUMMARY = "Cytokinetics reported that COMET-HF was ongoing and expected enrollment to continue through 2027."


def import_reviewed_announcement():
    if ACTIVE_PROFILE.id != "cardiovascular":
        raise ValueError("This historical announcement belongs to the cardiovascular profile.")
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(18472201)"))
        record = session.scalar(select(SourceRecord).filter_by(source_key=SOURCE, external_id=URL))
        if record is None:
            record = SourceRecord(source_key=SOURCE, external_id=URL, canonical_url=URL, publisher=PUBLISHER)
            session.add(record)
        record.title = TITLE
        record.published_at = PUBLISHED
        record.content_hash = hashlib.sha256(SUMMARY.encode()).hexdigest()
        record.metadata_json = {"summary": SUMMARY, "reviewed_study_id": STUDY_ID}
        session.flush()

        program = session.scalar(
            select(Program)
            .join(Study, Study.program_id == Program.id)
            .join(Sponsor, Sponsor.id == Program.sponsor_id)
            .where(Program.profile_id == ACTIVE_PROFILE.id, Study.registry_name == "clinicaltrials_gov",
                   Study.external_id == STUDY_ID, Sponsor.name == PUBLISHER)
        )
        if program is None:
            return "Announcement saved for review without a study match."

        evidence = session.scalar(select(Evidence).filter_by(
            program_id=program.id, source_record_id=record.id, claim_type="company_announcement"
        ))
        if evidence is None:
            evidence = Evidence(program_id=program.id, source_record_id=record.id, claim_type="company_announcement")
            session.add(evidence)
        evidence.claims = {"summary": SUMMARY, "match_basis": "Reviewed COMET-HF trial name and sponsor against the registry"}
        evidence.event_date = PUBLISHED
        session.flush()

        key = "cytokinetics-2026-q3-comet-hf"
        signal = session.scalar(select(BusinessSignal).filter_by(
            profile_id=ACTIVE_PROFILE.id, program_id=program.id, signal_key=key
        ))
        if signal is None:
            signal = BusinessSignal(profile_id=ACTIVE_PROFILE.id, program_id=program.id, signal_key=key)
            session.add(signal)
        signal.evidence_id = evidence.id
        signal.signal_type = "trial_progress"
        signal.summary = SUMMARY
        signal.event_date = PUBLISHED
    return f"Announcement linked to {STUDY_ID}."


if __name__ == "__main__":
    print(import_reviewed_announcement())
