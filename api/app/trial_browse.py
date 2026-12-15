from datetime import date, datetime, time, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Program, Sponsor, Study
from app.profiles import ACTIVE_PROFILE
from app.relevance import study_matches


def browse(engine, q: str, status: str, country: str, posted_from: date | None,
           posted_to: date | None, offset: int, limit: int) -> dict:
    statement = (
        select(Study, Sponsor.name, Program.display_name)
        .join(Program, Program.id == Study.program_id)
        .join(Sponsor, Sponsor.id == Program.sponsor_id)
        .where(Program.profile_id == ACTIVE_PROFILE.id, study_matches())
    )
    if q:
        term = f"%{q}%"
        statement = statement.where(or_(Study.title.ilike(term), Study.external_id.ilike(term),
                                        Sponsor.name.ilike(term), Program.display_name.ilike(term)))
    if status:
        statement = statement.where(Study.status == status)
    if country:
        statement = statement.where(Study.countries.contains([country]))
    if posted_from:
        statement = statement.where(Study.first_posted_at >= datetime.combine(posted_from, time.min, timezone.utc))
    if posted_to:
        statement = statement.where(Study.first_posted_at < datetime.combine(posted_to, time.max, timezone.utc))
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = session.execute(statement.order_by(Study.first_posted_at.desc().nullslast(),
                                                   Study.external_id.desc()).offset(offset).limit(limit))
        return {"profile_id": ACTIVE_PROFILE.id, "total": total,
                "items": [{"id": str(study.id), "registry": study.registry_name,
                           "external_id": study.external_id, "title": study.title,
                           "sponsor": sponsor, "program": program, "status": study.status,
                           "phase": study.phase, "countries": study.countries,
                           "first_posted_at": study.first_posted_at,
                           "last_updated_at": study.last_updated_at, "source_url": study.source_url}
                          for study, sponsor, program in rows]}
