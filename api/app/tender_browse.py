from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import SourceRecord, Tender
from app.profiles import ACTIVE_PROFILE
from app.relevance import source_matches


def browse(engine, q: str, stage: str, review_status: str,
           deadline_from: date | None, deadline_to: date | None,
           offset: int, limit: int) -> dict:
    statement = (
        select(SourceRecord, Tender)
        .outerjoin(Tender, Tender.source_record_id == SourceRecord.id)
        .where(SourceRecord.source_key == "ted",
               SourceRecord.metadata_json["profile_id"].astext == ACTIVE_PROFILE.id,
               source_matches())
    )
    if q:
        term = f"%{q}%"
        statement = statement.where(or_(SourceRecord.title.ilike(term),
                                        SourceRecord.external_id.ilike(term),
                                        SourceRecord.metadata_json["buyer"].astext.ilike(term)))
    if stage:
        statement = statement.where(SourceRecord.metadata_json["stage"].astext == stage)
    if review_status:
        statement = statement.where(SourceRecord.metadata_json["review_status"].astext == review_status)
    if deadline_from:
        statement = statement.where(SourceRecord.metadata_json["deadline"].astext >= deadline_from.isoformat())
    if deadline_to:
        statement = statement.where(SourceRecord.metadata_json["deadline"].astext <= deadline_to.isoformat())
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = session.execute(statement.order_by(SourceRecord.published_at.desc().nullslast(),
                                                   SourceRecord.external_id.desc())
                               .offset(offset).limit(limit))
        return {"profile_id": ACTIVE_PROFILE.id, "total": total,
                "items": [{"id": str(record.id), "notice_id": record.external_id,
                           "title": record.title, "buyer": tender.buyer if tender else
                           record.metadata_json.get("buyer"),
                           "stage": tender.procurement_stage if tender else
                           record.metadata_json.get("stage"),
                           "deadline": tender.deadline if tender else
                           record.metadata_json.get("deadline"),
                           "countries": tender.geography if tender else
                           record.metadata_json.get("countries", []),
                           "published_at": record.published_at,
                           "description": record.metadata_json.get("notice_description"),
                           "review_status": record.metadata_json.get("review_status", "pending"),
                           "source_url": record.canonical_url}
                          for record, tender in rows]}
