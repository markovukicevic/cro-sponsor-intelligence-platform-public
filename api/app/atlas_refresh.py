"""Independent monthly Company Atlas discovery with manual triggering."""
import asyncio
import calendar
import logging
import os
from datetime import datetime, timezone
from threading import Lock

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import company_directory, directory_backfill
from app.models import AtlasSchedule, SearchRun, SearchRunSource
from app.profiles import ACTIVE_PROFILE

SOURCE_KEY = "company_atlas"
guard = Lock()
active = None
logger = logging.getLogger(__name__)


def next_month(value):
    year = value.year + (value.month == 12)
    month = value.month % 12 + 1
    return value.replace(year=year, month=month, day=min(value.day, calendar.monthrange(year, month)[1]))


def initialize(engine):
    with Session(engine) as session, session.begin():
        now = datetime.now(timezone.utc)
        if session.get(AtlasSchedule, ACTIVE_PROFILE.id) is None:
            session.add(AtlasSchedule(profile_id=ACTIVE_PROFILE.id, next_run_at=next_month(now)))
        for run in session.scalars(select(SearchRun).where(
            SearchRun.profile_id == ACTIVE_PROFILE.id,
            SearchRun.trigger.in_(("atlas_manual", "atlas_scheduled")),
            SearchRun.status == "running",
        )):
            run.status, run.completed_at = "failed", now
            row = session.scalar(select(SearchRunSource).filter_by(run_id=run.id, source_key=SOURCE_KEY))
            if row:
                row.status, row.error_summary = "failed", "The API restarted before this refresh finished."


def status(engine):
    with Session(engine) as session:
        schedule = session.get(AtlasSchedule, ACTIVE_PROFILE.id)
        run = session.scalar(select(SearchRun).where(
            SearchRun.profile_id == ACTIVE_PROFILE.id,
            SearchRun.trigger.in_(("atlas_manual", "atlas_scheduled")),
        ).order_by(SearchRun.created_at.desc(), SearchRun.id.desc()).limit(1))
        row = session.scalar(select(SearchRunSource).filter_by(run_id=run.id, source_key=SOURCE_KEY)) if run else None
        return {"next_run_at": schedule.next_run_at if schedule else None,
                "running": bool(run and run.status == "running"),
                "latest": ({"id": run.id, "trigger": run.trigger, "status": run.status,
                            "started_at": run.started_at, "completed_at": run.completed_at,
                            "details": row.checkpoint if row else {}, "error": row.error_summary if row else None}
                           if run else None)}


def claim(engine, trigger):
    global active
    with guard:
        if active is not None:
            return None
        now = datetime.now(timezone.utc)
        with Session(engine) as session, session.begin():
            if trigger == "atlas_scheduled":
                schedule = session.get(AtlasSchedule, ACTIVE_PROFILE.id, with_for_update=True)
                if schedule is None or schedule.next_run_at > now:
                    return None
                while schedule.next_run_at <= now:
                    schedule.next_run_at = next_month(schedule.next_run_at)
            run = SearchRun(profile_id=ACTIVE_PROFILE.id, trigger=trigger, status="running", started_at=now)
            session.add(run)
            session.flush()
            session.add(SearchRunSource(run_id=run.id, source_key=SOURCE_KEY, status="running"))
            run_id = run.id
        active = run_id
        return run_id


def start(engine, tasks: BackgroundTasks):
    run_id = claim(engine, "atlas_manual")
    if run_id is not None:
        tasks.add_task(execute, engine, run_id)
    return status(engine)


def execute(engine, run_id):
    global active
    try:
        if ACTIVE_PROFILE.id == "diabetes":
            from app import diabetes_atlas
            backfill = diabetes_atlas.seed(engine)
            discovery = diabetes_atlas.run(engine, os.getenv("OPENROUTER_GLM_API_KEY", "").strip())
        else:
            backfill = directory_backfill.run(engine)
            discovery = company_directory.run(engine)
        details = {"backfill": backfill, "discovery": discovery,
                   "new": backfill.get("new_atlas_entries", 0) + discovery.get("saved", 0),
                   "web_search_requests": discovery.get("web_search_requests", 0),
                   "cost_usd": round(backfill.get("reported_model_cost_usd", 0) + discovery.get("reported_cost_usd", 0), 8),
                   "queries": discovery.get("attempted_search_queries", 0)}
        errors = (backfill.get("errors") or []) + (discovery.get("errors") or [])
        state = "partial" if errors else "completed"
        error = "; ".join(errors) or None
    except Exception:
        logger.exception("Company Atlas refresh failed")
        details, state, error = {}, "failed", "Company Atlas refresh failed. Check server logs."
    finally:
        with Session(engine) as session, session.begin():
            run = session.get(SearchRun, run_id)
            row = session.scalar(select(SearchRunSource).filter_by(run_id=run_id, source_key=SOURCE_KEY))
            run.status, run.completed_at = state, datetime.now(timezone.utc)
            row.status, row.error_summary, row.checkpoint = state, error, details
            row.records_seen = details.get("discovery", {}).get("distinct_domains", 0)
            row.records_changed = details.get("new", 0)
        with guard:
            active = None


async def schedule_loop(engine, poll_seconds=60):
    while True:
        try:
            run_id = await asyncio.to_thread(claim, engine, "atlas_scheduled")
            if run_id is not None:
                await asyncio.to_thread(execute, engine, run_id)
        except Exception:
            logger.exception("Scheduled Company Atlas refresh could not start")
        await asyncio.sleep(poll_seconds)
