from datetime import date, datetime, time, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models import BusinessSignal, Evidence, Program, SourceRecord, Sponsor
from app.profiles import ACTIVE_PROFILE
from app.relevance import source_matches


def browse(engine, q: str, signal_type: str, dated_from: date | None,
           dated_to: date | None, offset: int, limit: int) -> dict:
    event_date = func.coalesce(BusinessSignal.event_date, Evidence.event_date,
                               SourceRecord.published_at)
    type_name = func.coalesce(BusinessSignal.signal_type, "company_announcement")
    statement = (
        select(Evidence, SourceRecord, Sponsor.name, Program.display_name,
               BusinessSignal.summary, type_name.label("signal_type"), event_date.label("event_date"))
        .join(Program, Program.id == Evidence.program_id)
        .join(Sponsor, Sponsor.id == Program.sponsor_id)
        .join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
        .outerjoin(BusinessSignal, and_(BusinessSignal.evidence_id == Evidence.id,
                                        BusinessSignal.profile_id == ACTIVE_PROFILE.id))
        .where(Program.profile_id == ACTIVE_PROFILE.id,
               Evidence.claim_type == "company_announcement",
               source_matches(True),
               or_(SourceRecord.metadata_json["review_status"].astext.is_(None),
                   SourceRecord.metadata_json["review_status"].astext == "confirmed"))
    )
    if q:
        term = f"%{q}%"
        statement = statement.where(or_(Sponsor.name.ilike(term), Program.display_name.ilike(term),
                                        SourceRecord.title.ilike(term)))
    if signal_type:
        statement = statement.where(type_name == signal_type)
    if dated_from:
        statement = statement.where(event_date >= datetime.combine(dated_from, time.min, timezone.utc))
    if dated_to:
        statement = statement.where(event_date < datetime.combine(dated_to, time.max, timezone.utc))
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = session.execute(statement.order_by(event_date.desc().nullslast(), Evidence.id)
                               .offset(offset).limit(limit))
        return {"profile_id": ACTIVE_PROFILE.id, "total": total,
                "items": [{"id": str(evidence.id), "type": kind, "title": source.title,
                           "sponsor": sponsor, "program": program, "summary": summary or
                           evidence.claims.get("summary"), "date": date_value,
                           "publisher": source.publisher, "url": source.canonical_url}
                          for evidence, source, sponsor, program, summary, kind, date_value in rows]}
