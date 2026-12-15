"""Import primary announcements reviewed after Tavily discovery."""
import hashlib
import json
from datetime import datetime, timezone
from urllib.request import urlopen

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.clinicaltrials import API, persist
from app.main import engine
from app.models import Evidence, Lead, Program, SourceRecord, Sponsor
from app.profiles import ACTIVE_PROFILE

RELIEF = (
    "Relief Cardiovascular", "Relief System", "2026-12-02",
    "Relief Cardiovascular announces $62 million Series B",
    "https://www.prnewswire.com/news-releases/relief-cardiovascular-announces-oversubscribed-62m-series-b-financing-to-expand-clinical-program-for-device-based-decongestion-therapy-in-heart-failure-302954398.html",
    "The company says the financing will support a global feasibility study and preparation for a pivotal study.",
    None,
)
BERLIN = (
    "Berlin Heals Holding AG", "C-MIC IV", "2026-12-01",
    "Berlin Heals closes $38 million financing",
    "https://www.berlinheals.com/en/papers-and-press/press-releases/berlin-heals-closes-38m-financing-",
    "Berlin Heals says the funding will support completion of its ongoing European C-MIC IV study.",
    None,
)
LAPLACE = (
    "Laplace Interventional, Inc", "TRIUMPH", "2026-10-29",
    "Laplace reports first patients treated in TRIUMPH",
    "https://www.prnewswire.com/news-releases/laplace-interventional-announces-first-patients-treated-in-triumph-pivotal-trial-with-its-transcatheter-tricuspid-valve-replacement-system-302923964.html",
    "Laplace reports treating the first three participants in the randomized cohort of its pivotal study.",
    "NCT07687485",
)


def import_reviewed():
    if ACTIVE_PROFILE.id != "cardiovascular":
        raise ValueError("These historical announcements belong to the cardiovascular profile.")
    with urlopen(f"{API}/NCT07687485", timeout=15) as response:
        protocol = json.load(response)["protocolSection"]
    identifier = protocol["identificationModule"]
    sponsor = protocol["sponsorCollaboratorsModule"]["leadSponsor"]["name"]
    if (identifier["nctId"], identifier.get("acronym"), sponsor) != (LAPLACE[-1], LAPLACE[1], LAPLACE[0]):
        raise ValueError("TRIUMPH study identity could not be verified")

    profile_id = ACTIVE_PROFILE.id
    now = datetime.now(timezone.utc)
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(18472201)"))
        persist(session, ACTIVE_PROFILE, protocol, now)
        for publisher, program_name, date, title, url, summary, study_id in (BERLIN, RELIEF, LAPLACE):
            sponsor = session.scalar(select(Sponsor).filter_by(name=publisher).order_by(Sponsor.id).limit(1))
            if sponsor is None:
                sponsor = Sponsor(name=publisher)
                session.add(sponsor)
                session.flush()
            key = study_id or program_name.casefold()
            program = session.scalar(select(Program).filter_by(profile_id=profile_id, sponsor_id=sponsor.id, normalized_name=key))
            if program is None:
                program = Program(profile_id=profile_id, sponsor_id=sponsor.id, normalized_name=key, display_name=program_name)
                session.add(program)
                session.flush()
            if session.scalar(select(Lead).filter_by(profile_id=profile_id, program_id=program.id)) is None:
                session.add(Lead(profile_id=profile_id, program_id=program.id))
            record = session.scalar(select(SourceRecord).filter_by(source_key="company_news", external_id=url))
            if record is None:
                record = SourceRecord(source_key="company_news", external_id=url, canonical_url=url, publisher=publisher)
                session.add(record)
            record.title = title
            record.published_at = datetime.fromisoformat(date).replace(tzinfo=timezone.utc)
            record.content_hash = hashlib.sha256(summary.encode()).hexdigest()
            record.metadata_json = {"discovery_provider": "tavily_search"}
            session.flush()
            evidence = session.scalar(select(Evidence).filter_by(
                program_id=program.id, source_record_id=record.id, claim_type="company_announcement"
            ))
            if evidence is None:
                evidence = Evidence(program_id=program.id, source_record_id=record.id, claim_type="company_announcement")
                session.add(evidence)
            evidence.event_date = record.published_at
            evidence.claims = {"summary": summary, "reviewed_study_id": study_id,
                               "match_basis": "Sponsor and TRIUMPH acronym verified in registry" if study_id else "Named in sponsor announcement"}


if __name__ == "__main__":
    import_reviewed()
    print("Imported three reviewed primary announcements.")
