import asyncio
import os
from contextlib import asynccontextmanager, suppress
from uuid import UUID
from datetime import date, datetime
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Evidence, Lead, Program, SearchRun, SearchRunSource, SourceRecord, Sponsor, Tender

from app.profiles import ACTIVE_PROFILE, SAMPLE_PROFILE
from app.relevance import source_matches
from app.database import database_url
from app import ai_search, atlas_refresh, company_browse, company_directory, company_review, funding_browse, lead_ranking, manual_search, signal_browse, source_history, tender_browse, trial_browse

engine = create_engine(database_url(), pool_pre_ping=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await asyncio.to_thread(manual_search.initialize, engine)
    scheduler = asyncio.create_task(manual_search.schedule_loop(engine))
    atlas_scheduler = None
    if ACTIVE_PROFILE.id in {"cardiovascular", "diabetes"}:
        await asyncio.to_thread(atlas_refresh.initialize, engine)
        atlas_scheduler = asyncio.create_task(atlas_refresh.schedule_loop(engine))
    try:
        yield
    finally:
        scheduler.cancel()
        if atlas_scheduler is not None:
            atlas_scheduler.cancel()
        with suppress(asyncio.CancelledError):
            await scheduler
        if atlas_scheduler is not None:
            with suppress(asyncio.CancelledError):
                await atlas_scheduler


app = FastAPI(title="CRO Sponsor Intelligence API", version="0.1.0", lifespan=lifespan)


class LeadBrowseFilter(BaseModel):
    include_ids: list[UUID] | None = Field(default=None, max_length=10000)
    exclude_ids: list[UUID] | None = Field(default=None, max_length=10000)


@app.post("/api/ai-search")
def search_collected_data(body: ai_search.SearchRequest, request: Request):
    try:
        plan, usage = ai_search.interpret(body, request.client.host if request.client else "unknown")
        result = ai_search.search(engine, plan, body.offset, body.limit)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {"profile_id": ACTIVE_PROFILE.id, "plan": plan.model_dump(mode="json"),
            "offset": body.offset, "limit": body.limit, "usage": usage, **result}


@app.get("/api/leads")
def ranked_leads(q: str = Query("", max_length=200), offset: int = Query(0, ge=0),
                 limit: int = Query(25, ge=1, le=100), lead_id: UUID | None = None,
                 activity_from: datetime | None = None, activity_to: datetime | None = None,
                 sort: str = Query("score_desc", pattern="^(score_desc|score_asc|priority)$")):
    if (activity_from is None) != (activity_to is None) or (activity_from and (activity_from.utcoffset() is None or activity_to.utcoffset() is None or activity_from >= activity_to)):
        raise HTTPException(status_code=422, detail="Provide a valid timezone-aware activity interval")
    return lead_ranking.ranked(engine, q.strip(), offset, limit, lead_id, activity_from, activity_to, sort)


@app.post("/api/leads/browse")
def browse_reviewed_leads(body: LeadBrowseFilter, q: str = Query("", max_length=200),
                          offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
                          lead_id: UUID | None = None, activity_from: datetime | None = None,
                          activity_to: datetime | None = None,
                          sort: str = Query("score_desc", pattern="^(score_desc|score_asc|priority)$")):
    if (activity_from is None) != (activity_to is None) or (activity_from and (activity_from.utcoffset() is None or activity_to.utcoffset() is None or activity_from >= activity_to)):
        raise HTTPException(status_code=422, detail="Provide a valid timezone-aware activity interval")
    return lead_ranking.ranked(engine, q.strip(), offset, limit, lead_id, activity_from, activity_to, sort,
                               set(body.include_ids) if body.include_ids is not None else None,
                               set(body.exclude_ids) if body.exclude_ids is not None else None)


@app.get("/api/sources")
def sources_catalogue():
    return source_history.catalogue(engine)


@app.get("/api/clinical-trials")
def clinical_trials(q: str = Query("", max_length=200), status: str = Query("", max_length=100),
                    country: str = Query("", max_length=100), posted_from: date | None = None,
                    posted_to: date | None = None, offset: int = Query(0, ge=0),
                    limit: int = Query(25, ge=1, le=100)):
    if posted_from and posted_to and posted_from > posted_to:
        raise HTTPException(status_code=422, detail="posted_from must be on or before posted_to")
    return trial_browse.browse(engine, q.strip(), status.strip(), country.strip(),
                               posted_from, posted_to, offset, limit)


@app.get("/api/companies")
def companies(q: str = Query("", max_length=200), offset: int = Query(0, ge=0),
              limit: int = Query(25, ge=1, le=100)):
    return company_browse.browse(engine, q.strip(), offset, limit)


@app.get("/api/company-directory")
def company_directory_list(q: str = Query("", max_length=200), offset: int = Query(0, ge=0),
                           limit: int = Query(25, ge=1, le=100)):
    return company_directory.browse(engine, q.strip(), offset, limit)


@app.get("/api/company-atlas-refresh")
def company_atlas_refresh_status():
    if ACTIVE_PROFILE.id not in {"cardiovascular", "diabetes"}:
        raise HTTPException(status_code=404, detail="Company Atlas is unavailable for this profile")
    return atlas_refresh.status(engine)


@app.post("/api/company-atlas-refresh", status_code=202)
def launch_company_atlas_refresh(tasks: BackgroundTasks, request: Request):
    if ACTIVE_PROFILE.id not in {"cardiovascular", "diabetes"}:
        raise HTTPException(status_code=404, detail="Company Atlas is unavailable for this profile")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Expected application/json")
    return atlas_refresh.start(engine, tasks)


@app.get("/api/business-signals")
def business_signals(q: str = Query("", max_length=200), signal_type: str = Query("", max_length=120),
                     dated_from: date | None = None, dated_to: date | None = None,
                     offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    if dated_from and dated_to and dated_from > dated_to:
        raise HTTPException(status_code=422, detail="dated_from must be on or before dated_to")
    return signal_browse.browse(engine, q.strip(), signal_type.strip(), dated_from, dated_to,
                                offset, limit)


@app.get("/api/funding")
def funding(q: str = Query("", max_length=200), source: str = Query("", pattern="^(|eib|cordis)$"),
            dated_from: date | None = None, dated_to: date | None = None,
            offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    if dated_from and dated_to and dated_from > dated_to:
        raise HTTPException(status_code=422, detail="dated_from must be on or before dated_to")
    return funding_browse.browse(engine, q.strip(), source, dated_from, dated_to, offset, limit)


@app.get("/api/tenders")
def tenders(q: str = Query("", max_length=200), stage: str = Query("", max_length=80),
            review_status: str = Query("", pattern="^(|pending|confirmed)$"),
            deadline_from: date | None = None, deadline_to: date | None = None,
            offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    if deadline_from and deadline_to and deadline_from > deadline_to:
        raise HTTPException(status_code=422, detail="deadline_from must be on or before deadline_to")
    return tender_browse.browse(engine, q.strip(), stage.strip(), review_status,
                                deadline_from, deadline_to, offset, limit)


@app.get("/api/companies/{sponsor_id}")
def company_detail(sponsor_id: UUID):
    result = company_browse.detail(engine, sponsor_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Company not found in active profile")
    return result


@app.get("/api/search-history")
def search_history(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    return source_history.history(engine, offset, limit)


@app.get("/api/lead-review")
def lead_review():
    return lead_ranking.review_queue(engine)


@app.get("/api/manual-search")
def manual_search_status():
    return manual_search.snapshot(engine)


@app.get("/api/search-schedule")
def search_schedule():
    return manual_search.schedule_status(engine)


@app.post("/api/manual-search", status_code=202)
def launch_manual_search(tasks: BackgroundTasks, request: Request):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Expected application/json")
    return manual_search.start(engine, tasks)


@app.get("/api/country-lookup-progress")
def country_lookup_progress():
    if ACTIVE_PROFILE.id != "diabetes":
        raise HTTPException(status_code=404, detail="Country lookup progress belongs to diabetes")
    from app.diabetes_country_worker import progress
    return progress(engine)


@app.get("/api/openrouter-discovery")
def openrouter_discovery() -> dict:
    with Session(engine) as session:
        latest = session.scalar(
            select(SearchRunSource).join(SearchRun, SearchRun.id == SearchRunSource.run_id)
            .where(SearchRunSource.source_key == "openrouter_web_search", SearchRun.profile_id == ACTIVE_PROFILE.id)
            .order_by(SearchRun.completed_at.desc()).limit(1)
        )
        return {
            "status": "unconfigured" if not os.getenv("OPENROUTER_GLM_API_KEY", "").strip()
            else latest.status if latest else "not_run",
            "error": latest.error_summary if latest else None,
            "distinct_links": latest.records_seen if latest else 0,
        }


@app.get("/api/reviewed-discovery")
def reviewed_discovery() -> list[dict]:
    statement = (
        select(Sponsor.name, Program.display_name, SourceRecord.title,
               SourceRecord.canonical_url, SourceRecord.published_at, Evidence.claims, SourceRecord.source_key)
        .join(Program, Program.sponsor_id == Sponsor.id)
        .join(Evidence, Evidence.program_id == Program.id)
        .join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
        .where(Program.profile_id == ACTIVE_PROFILE.id,
               Evidence.claim_type.in_(("company_announcement", "funding")),
               source_matches(True),
               (SourceRecord.metadata_json["discovery_provider"].astext.in_(("tavily_search", "openrouter_web_search")))
               | (SourceRecord.source_key.in_(("eib", "cordis"))
                  & (SourceRecord.metadata_json["review_status"].astext == "confirmed")))
        .order_by(SourceRecord.published_at.desc(), SourceRecord.id)
    )
    with Session(engine) as session:
        return [
            {"sponsor": sponsor, "program": program, "title": title, "url": url,
             "published_at": published, "summary": claims["summary"],
             "study_id": claims.get("reviewed_study_id"), "source_key": source_key}
            for sponsor, program, title, url, published, claims, source_key in session.execute(statement)
        ]


@app.get("/api/company-review")
def company_review_queue():
    with Session(engine) as session:
        rows = session.scalars(company_review.pending().order_by(SourceRecord.retrieved_at, SourceRecord.id))
        return [
            {"id": row.id, "publisher": row.publisher, "title": row.title,
             "url": row.canonical_url, "published_at": row.published_at,
             "source_key": row.source_key,
             "first_observed_at": row.first_observed_at, "last_changed_at": row.last_changed_at,
             "summary": row.metadata_json["summary"]}
            for row in rows
        ]


@app.get("/api/reviewed-tenders")
def reviewed_tenders():
    with Session(engine) as session:
        rows = session.execute(
            select(Tender, SourceRecord.canonical_url, SourceRecord.metadata_json)
            .join(SourceRecord, SourceRecord.id == Tender.source_record_id)
            .where(Tender.profile_id == ACTIVE_PROFILE.id,
                   source_matches(),
                   SourceRecord.metadata_json["review_status"].astext == "confirmed")
            .order_by(SourceRecord.published_at.desc(), Tender.id)
        )
        return [{"id": tender.notice_id, "title": tender.title, "url": url, "summary": data["summary"]}
                for tender, url, data in rows]


@app.post("/api/company-review/{record_id}/confirm")
def confirm_company_review(record_id: UUID, request: Request):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Expected application/json")
    with Session(engine) as session, session.begin():
        result = company_review.confirm(session, record_id)
        if not result:
            raise HTTPException(status_code=404, detail="Pending publication not found")
    return {"status": "confirmed", **result}


@app.post("/api/company-review/{record_id}/dismiss")
def dismiss_company_review(record_id: UUID, request: Request):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Expected application/json")
    with Session(engine) as session, session.begin():
        record = session.scalar(company_review.pending().where(SourceRecord.id == record_id).with_for_update())
        if record is None:
            raise HTTPException(status_code=404, detail="Pending publication not found")
        record.metadata_json = {**record.metadata_json, "review_status": "dismissed"}
    return {"status": "dismissed"}


@app.get("/api/registry-leads")
def registry_leads() -> list[dict]:
    company_evidence = (
        select(Evidence.program_id)
        .where(Evidence.claim_type == "company_announcement")
        .distinct()
        .subquery()
    )
    query = (
        select(Lead.id, Sponsor.name, SourceRecord.title, SourceRecord.canonical_url,
               SourceRecord.metadata_json, SourceRecord.retrieved_at,
               SourceRecord.published_at, SourceRecord.first_observed_at, SourceRecord.last_changed_at, Program.id)
        .join(Program, Program.id == Lead.program_id)
        .join(Sponsor, Sponsor.id == Program.sponsor_id)
        .join(Evidence, Evidence.program_id == Program.id)
        .join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
        .outerjoin(company_evidence, company_evidence.c.program_id == Program.id)
        .where(Lead.profile_id == ACTIVE_PROFILE.id, Evidence.claim_type == "registry_listing", source_matches(True))
        .order_by(company_evidence.c.program_id.is_not(None).desc(),
                  SourceRecord.published_at.desc().nulls_last(), Lead.id)
    )
    with Session(engine) as session:
        rows = session.execute(query).all()
        announcements = {}
        for program_id, title, url, published, publisher, claims in session.execute(
            select(Evidence.program_id, SourceRecord.title, SourceRecord.canonical_url,
                   SourceRecord.published_at, SourceRecord.publisher, Evidence.claims)
            .join(SourceRecord, SourceRecord.id == Evidence.source_record_id)
            .where(Evidence.claim_type == "company_announcement",
                   source_matches(True),
                   Evidence.program_id.in_([row[-1] for row in rows]))
            .order_by(SourceRecord.published_at.desc().nulls_last(), SourceRecord.id)
        ):
            announcements.setdefault(program_id, []).append({
                "title": title, "url": url, "published_at": published,
                "publisher": publisher, "summary": claims.get("summary"),
            })
        return [
            {"id": key, "sponsor": sponsor, "title": title, "url": url,
             "study": study, "processed_at": processed, "published_at": published,
             "first_observed_at": first_observed, "last_changed_at": last_changed,
             "announcements": announcements.get(program_id, [])}
            for key, sponsor, title, url, study, processed, published, first_observed, last_changed, program_id in rows
        ]


@app.get("/api/company-news/unmatched")
def unmatched_company_news() -> list[dict]:
    linked = select(Evidence.id).where(
        Evidence.source_record_id == SourceRecord.id,
        Evidence.claim_type == "company_announcement",
    ).exists()
    with Session(engine) as session:
        records = session.scalars(
            select(SourceRecord).where(SourceRecord.source_key == "company_news", ~linked,
                                       SourceRecord.metadata_json["profile_id"].astext == ACTIVE_PROFILE.id,
                                       source_matches())
            .order_by(SourceRecord.published_at.desc().nulls_last()).limit(100)
        )
        return [{"url": row.canonical_url, "title": row.title, "publisher": row.publisher,
                 "published_at": row.published_at} for row in records]


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health/ready")
def ready() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Database is unavailable") from error
    return {"status": "ready", "database": "connected"}


@app.get("/api/profile")
def profile() -> dict:
    return ACTIVE_PROFILE.model_dump()


@app.get("/api/profile/sample-validation")
def sample_profile_validation() -> dict[str, str]:
    return {"validated_profile_id": SAMPLE_PROFILE.id, "status": "valid"}
