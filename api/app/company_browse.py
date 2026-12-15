from uuid import UUID

from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.orm import Session

from app.models import DirectoryClassification, Evidence, Program, SourceRecord, Sponsor, Study
from app.profiles import ACTIVE_PROFILE
from app.relevance import program_matches, source_matches, study_matches


def browse(engine, q: str, offset: int, limit: int) -> dict:
    programs = (select(Program.sponsor_id, func.count(Program.id).label("program_count"))
                .where(Program.profile_id == ACTIVE_PROFILE.id, program_matches(Program.id))
                .group_by(Program.sponsor_id).subquery())
    studies = (select(Program.sponsor_id, func.count(Study.id).label("study_count"))
               .join(Study, Study.program_id == Program.id)
               .where(Program.profile_id == ACTIVE_PROFILE.id, study_matches())
               .group_by(Program.sponsor_id).subquery())
    statement = (select(Sponsor, programs.c.program_count,
                        func.coalesce(studies.c.study_count, 0), DirectoryClassification.kind)
                 .join(programs, programs.c.sponsor_id == Sponsor.id)
                 .outerjoin(studies, studies.c.sponsor_id == Sponsor.id)
                 .outerjoin(DirectoryClassification,
                     (DirectoryClassification.sponsor_id == Sponsor.id) &
                     (DirectoryClassification.profile_id == ACTIVE_PROFILE.id)))
    if q:
        term = f"%{q}%"
        statement = statement.where(or_(Sponsor.name.ilike(term), cast(Sponsor.aliases, Text).ilike(term)))
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = session.execute(statement.order_by(Sponsor.name, Sponsor.id).offset(offset).limit(limit))
        return {"profile_id": ACTIVE_PROFILE.id, "total": total,
                "country_lookup_enabled": ACTIVE_PROFILE.id == "diabetes",
                "items": [{"id": str(sponsor.id), "name": sponsor.name,
                           "country": sponsor.country, "country_evidence": sponsor.country_evidence,
                           "country_lookup_status": sponsor.country_lookup_status, "aliases": sponsor.aliases,
                           "website_url": sponsor.website_url, "sponsor_kind": kind,
                           "program_count": program_count, "study_count": study_count}
                          for sponsor, program_count, study_count, kind in rows]}


def detail(engine, sponsor_id: UUID) -> dict | None:
    with Session(engine) as session:
        sponsor = session.get(Sponsor, sponsor_id)
        programs = session.scalars(select(Program).where(Program.sponsor_id == sponsor_id,
                                                        Program.profile_id == ACTIVE_PROFILE.id,
                                                        program_matches(Program.id))
                                   .order_by(Program.display_name)).all()
        if not sponsor or not programs:
            return None
        program_ids = [program.id for program in programs]
        study_rows = session.scalars(select(Study).where(Study.program_id.in_(program_ids), study_matches())
                                     .order_by(Study.first_posted_at.desc().nullslast()).limit(10)).all()
        evidence_rows = session.execute(
            select(Evidence, Program.display_name, SourceRecord)
            .join(Program, Program.id == Evidence.program_id)
            .join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
            .where(Evidence.program_id.in_(program_ids),
                   SourceRecord.source_key != "clinicaltrials_gov",
                   source_matches(True),
                   SourceRecord.metadata_json["review_status"].astext == "confirmed")
            .order_by(Evidence.event_date.desc().nullslast(), SourceRecord.id).limit(20)
        ).all()
        return {"id": str(sponsor.id), "name": sponsor.name,
                "programs": [{"id": str(p.id), "name": p.display_name,
                              "indication": p.indication} for p in programs],
                "recent_studies": [{"external_id": s.external_id, "title": s.title,
                                    "status": s.status, "source_url": s.source_url}
                                   for s in study_rows],
                "recent_confirmed_events": [{"program": program, "title": source.title,
                                             "url": source.canonical_url, "source": source.publisher,
                                             "date": evidence.event_date}
                                            for evidence, program, source in evidence_rows]}
