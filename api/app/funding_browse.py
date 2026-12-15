from datetime import date, datetime, time, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Evidence, FundingEvent, Program, SourceRecord, Sponsor
from app.profiles import ACTIVE_PROFILE
from app.relevance import source_matches


def browse(engine, q: str, source: str, dated_from: date | None,
           dated_to: date | None, offset: int, limit: int) -> dict:
    statement = (
        select(FundingEvent, SourceRecord, Sponsor.name, Program.display_name)
        .join(Program, Program.id == FundingEvent.program_id)
        .join(Sponsor, Sponsor.id == Program.sponsor_id)
        .join(SourceRecord, SourceRecord.id == FundingEvent.source_record_id)
        .join(Evidence, Evidence.source_record_id == SourceRecord.id)
        .where(Program.profile_id == ACTIVE_PROFILE.id,
               SourceRecord.metadata_json["review_status"].astext == "confirmed",
               Evidence.program_id == FundingEvent.program_id, Evidence.claim_type == "funding", source_matches(True))
    )
    if q:
        term = f"%{q}%"
        statement = statement.where(or_(Sponsor.name.ilike(term), Program.display_name.ilike(term),
                                        SourceRecord.title.ilike(term)))
    if source:
        statement = statement.where(SourceRecord.source_key == source)
    if dated_from:
        statement = statement.where(FundingEvent.announced_at >=
                                    datetime.combine(dated_from, time.min, timezone.utc))
    if dated_to:
        statement = statement.where(FundingEvent.announced_at <
                                    datetime.combine(dated_to, time.max, timezone.utc))
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = session.execute(statement.order_by(FundingEvent.announced_at.desc().nullslast(),
                                                   FundingEvent.id).offset(offset).limit(limit))
        return {"profile_id": ACTIVE_PROFILE.id, "total": total,
                "items": [{"id": str(event.id), "title": record.title,
                           "sponsor": sponsor, "program": program, "amount": event.amount,
                           "funding_type": event.funding_type, "investors": event.investors,
                           "intended_use": event.intended_use, "announced_at": event.announced_at,
                           "source_key": record.source_key, "publisher": record.publisher,
                           "source_url": record.canonical_url}
                          for event, record, sponsor, program in rows]}
