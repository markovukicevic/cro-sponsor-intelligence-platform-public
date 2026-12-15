"""Manual and scheduled profile searches and their persisted outcomes."""
import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
from threading import Lock

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SearchRun, SearchRunSource, SearchSchedule
from app.profiles import ACTIVE_PROFILE

guard = Lock()
active = None
INTERVAL = timedelta(days=7)
SOURCES = tuple(source for source in ("clinicaltrials_gov", "openrouter_web_search", "eib", "cordis", "ted")
                if source in ACTIVE_PROFILE.sources)
logger = logging.getLogger(__name__)


def snapshot(engine):
    with Session(engine) as session:
        run = session.scalar(select(SearchRun).where(
            SearchRun.profile_id == ACTIVE_PROFILE.id,
            SearchRun.trigger.in_(("dashboard", "scheduled")),
        ).order_by(SearchRun.created_at.desc()).limit(1))
        if run is None:
            return None
        rows = session.scalars(select(SearchRunSource).filter_by(run_id=run.id)).all()
        return {"id": run.id, "status": run.status, "trigger": run.trigger, "sources": [
            {"key": row.source_key, "status": row.status, "seen": row.records_seen,
             "new": row.checkpoint.get("new"), "updated": row.checkpoint.get("updated"),
             "queued": row.checkpoint.get("queued"),
             "cost_usd": row.checkpoint.get("cost_usd"),
             "web_search_requests": row.checkpoint.get("web_search_requests"),
             "stale": row.checkpoint.get("stale"),
             "unknown_date": row.checkpoint.get("unknown_date"),
             "outside_routes": row.checkpoint.get("outside_routes"),
             "already_stored": row.checkpoint.get("already_stored"),
             "irrelevant": row.checkpoint.get("irrelevant"),
             "limit_skipped": row.checkpoint.get("limit_skipped"),
             "error": row.error_summary} for row in rows
        ]}


def initialize(engine):
    """Initialize the clock and resolve interrupted runs on API startup."""
    with Session(engine) as session, session.begin():
        now = datetime.now(timezone.utc)
        if session.get(SearchSchedule, ACTIVE_PROFILE.id) is None:
            session.add(SearchSchedule(profile_id=ACTIVE_PROFILE.id, next_run_at=now + INTERVAL))
        for previous in session.scalars(select(SearchRun).filter_by(
            profile_id=ACTIVE_PROFILE.id, status="running",
        )):
            previous.status = "failed"
            previous.completed_at = now
            for source in session.scalars(select(SearchRunSource).filter_by(run_id=previous.id)):
                if source.status in ("queued", "running"):
                    source.status = "failed"
                    source.error_summary = "The API restarted before this source finished."


def schedule_status(engine):
    with Session(engine) as session:
        schedule = session.get(SearchSchedule, ACTIVE_PROFILE.id)
        return {"interval_days": INTERVAL.days, "next_run_at": schedule.next_run_at if schedule else None}


def claim(engine, trigger):
    global active
    with guard:
        if active is not None:
            return None
        now = datetime.now(timezone.utc)
        with Session(engine) as session, session.begin():
            if trigger == "scheduled":
                schedule = session.get(SearchSchedule, ACTIVE_PROFILE.id, with_for_update=True)
                if schedule is None or schedule.next_run_at > now:
                    return None
                # One catch-up run covers missed slots without moving the original cadence.
                slots = (now - schedule.next_run_at) // INTERVAL + 1
                schedule.next_run_at += slots * INTERVAL
            run = SearchRun(profile_id=ACTIVE_PROFILE.id, trigger=trigger,
                            status="running", started_at=now)
            session.add(run)
            session.flush()
            run_id = run.id
            session.add_all([SearchRunSource(run_id=run_id, source_key=key) for key in SOURCES])
        active = run_id
        return run_id


def start(engine, tasks: BackgroundTasks):
    run_id = claim(engine, "dashboard")
    if run_id is not None:
        tasks.add_task(execute, engine, run_id)
    return snapshot(engine)


async def schedule_loop(engine, poll_seconds=15):
    while True:
        try:
            run_id = await asyncio.to_thread(claim, engine, "scheduled")
            if run_id is not None:
                await asyncio.to_thread(execute, engine, run_id)
        except Exception:
            logger.exception("Automatic search could not run")
        await asyncio.sleep(poll_seconds)


def collect_source(key, engine):
    if key == "ted":
        from app.ted import collect

        return collect(engine)

    if key == "cordis":
        from app.cordis import collect

        return collect(engine)

    if key == "eib":
        from app.eib import collect

        return collect(engine)

    if key == "clinicaltrials_gov":
        from app.clinicaltrials import run

        changes = {"new": 0, "updated": 0}
        seen = run(changes=changes)
        return "completed", seen, changes, None

    from app.openrouter_search import discovery_links

    token = os.getenv("OPENROUTER_GLM_API_KEY", "").strip()
    if not token:
        return "unconfigured", 0, {}, "OPENROUTER_GLM_API_KEY is missing."
    links, errors, usage = discovery_links(ACTIVE_PROFILE.queries.discovery, token)
    from app.company_review import collect_originals

    queued, failed_fetches, rejected = collect_originals(engine, links, provider="openrouter_web_search")
    if failed_fetches:
        errors.append(f"{failed_fetches} publisher pages could not be verified.")
    status = ("partial" if links else "failed") if errors else "completed"
    return status, len(links), {"queued": queued, **usage, **rejected}, "; ".join(dict.fromkeys(errors)) or None


def execute(engine, run_id):
    global active
    statuses = []
    try:
        for key in SOURCES:
            with Session(engine) as session, session.begin():
                row = session.scalar(select(SearchRunSource).filter_by(run_id=run_id, source_key=key))
                row.status = "running"
            try:
                status, seen, changes, error = collect_source(key, engine)
            except Exception:
                logger.warning("Manual search source %s failed", key)
                status, seen, changes, error = "failed", 0, {}, "Source request or import failed."
            with Session(engine) as session, session.begin():
                row = session.scalar(select(SearchRunSource).filter_by(run_id=run_id, source_key=key))
                row.status, row.records_seen, row.checkpoint, row.error_summary = status, seen, changes, error
                row.records_changed = (
                    changes["new"] + changes["updated"] if "new" in changes else changes.get("queued", 0)
                )
            statuses.append(status)
        with Session(engine) as session:
            run_trigger = session.get(SearchRun, run_id).trigger
        if run_trigger == "scheduled" and ACTIVE_PROFILE.id == "cardiovascular":
            from app.directory_backfill import run as backfill_companies
            try:
                outcome = backfill_companies(engine)
                atlas_status = "partial" if outcome.get("errors") else "completed"
                atlas_error = "; ".join(outcome.get("errors") or []) or None
            except Exception:
                logger.exception("Scheduled registry company backfill failed")
                outcome, atlas_status, atlas_error = {}, "failed", "Registry company backfill failed."
            with Session(engine) as session, session.begin():
                session.add(SearchRunSource(
                    run_id=run_id, source_key="atlas_registry_backfill", status=atlas_status,
                    records_seen=outcome.get("eligible_sponsors", 0),
                    records_changed=outcome.get("new_atlas_entries", 0),
                    checkpoint={"new": outcome.get("new_atlas_entries", 0),
                                "cost_usd": outcome.get("reported_model_cost_usd", 0),
                                "web_search_requests": 0}, error_summary=atlas_error))
            statuses.append(atlas_status)
        with Session(engine) as session, session.begin():
            run = session.get(SearchRun, run_id)
            run.status = ("completed" if all(status == "completed" for status in statuses)
                          else "partial" if any(status in ("completed", "partial") for status in statuses)
                          else "failed")
            run.completed_at = datetime.now(timezone.utc)
    finally:
        with guard:
            active = None
