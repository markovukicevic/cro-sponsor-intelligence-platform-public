"""Read-only source catalogue and persisted search history."""
import os
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import SearchRun, SearchRunSource, SourceCheckpoint
from app.profiles import ACTIVE_PROFILE

CATALOGUE = [
    ("company_atlas", "Company Atlas discovery", "", "Monthly and manual cardiovascular company discovery through OpenRouter Web Search"),
    ("atlas_registry_backfill", "Company Atlas registry backfill", "", "Classify newly collected study sponsors after scheduled Run Search"),
    ("clinicaltrials_gov", "ClinicalTrials.gov", "https://clinicaltrials.gov", "Paginated registry API; six-month backfill and incremental updates"),
    ("company_news", "Company newsrooms", "", "Original pages on configured publisher routes, discovered through web search"),
    ("openrouter_web_search", "OpenRouter Web Search", "https://openrouter.ai/tool/web-search/", "Bounded web discovery queries"),
    ("tavily_search", "Tavily Search (historical)", "https://tavily.com", "Previous discovery provider; no longer used for searches"),
    ("eib", "European Investment Bank", "https://www.eib.org/en/projects/loans/index.htm", "Signed-project catalogue and project sheets"),
    ("cordis", "CORDIS", "https://cordis.europa.eu", "Bounded Horizon Europe project searches and factsheets"),
    ("ted", "TED", "https://ted.europa.eu", "Published procurement notices through the Search API"),
    ("ctis", "CTIS", "https://euclinicaltrials.eu", "Reference-only EU and EEA medicine trial registry"),
    ("drks", "DRKS", "https://drks.de", "Reference-only German trial registry"),
    ("isrctn", "ISRCTN", "https://www.isrctn.com", "Reference-only international trial registry"),
    ("who_ictrp", "WHO ICTRP", "https://trialsearch.who.int", "Excluded from pilot commercial collection"),
]


def source_row(row):
    return {"key": row.source_key, "status": row.status, "checked": row.records_seen,
            "changed": row.records_changed, "new": row.checkpoint.get("new"),
            "updated": row.checkpoint.get("updated"), "queued": row.checkpoint.get("queued"),
            "cost_usd": row.checkpoint.get("cost_usd"),
            "web_search_requests": row.checkpoint.get("web_search_requests"),
            "stale": row.checkpoint.get("stale"),
            "unknown_date": row.checkpoint.get("unknown_date"),
            "outside_routes": row.checkpoint.get("outside_routes"),
            "already_stored": row.checkpoint.get("already_stored"),
            "irrelevant": row.checkpoint.get("irrelevant"),
            "limit_skipped": row.checkpoint.get("limit_skipped"),
            "queries": row.checkpoint.get("queries"), "error": row.error_summary}


def history(engine, offset, limit):
    with Session(engine) as session:
        condition = SearchRun.profile_id == ACTIVE_PROFILE.id
        total = session.scalar(select(func.count()).select_from(SearchRun).where(condition))
        runs = session.scalars(select(SearchRun).where(condition)
            .order_by(SearchRun.created_at.desc(), SearchRun.id).offset(offset).limit(limit)).all()
        sources = {}
        for row in session.scalars(select(SearchRunSource).where(
            SearchRunSource.run_id.in_([run.id for run in runs])
        ).order_by(SearchRunSource.source_key)):
            sources.setdefault(row.run_id, []).append(source_row(row))
        return {"profile": ACTIVE_PROFILE.name, "total": total, "items": [
            {"id": run.id, "trigger": run.trigger, "status": run.status,
             "created_at": run.created_at, "started_at": run.started_at,
             "completed_at": run.completed_at, "sources": sources.get(run.id, [])}
            for run in runs
        ]}


def catalogue(engine):
    with Session(engine) as session:
        observations = session.execute(
            select(SearchRunSource, SearchRun.completed_at, SearchRun.started_at, SearchRun.created_at)
            .join(SearchRun, SearchRun.id == SearchRunSource.run_id)
            .where(SearchRun.profile_id == ACTIVE_PROFILE.id)
            .order_by(SearchRun.created_at.desc(), SearchRun.id)
        ).all()
        checkpoints = {row.source_key: row.last_success_at for row in session.scalars(
            select(SourceCheckpoint).where(SourceCheckpoint.profile_id == ACTIVE_PROFILE.id)
        )}
        latest, successful = {}, {}
        for row, completed, started, created in observations:
            latest.setdefault(row.source_key, source_row(row))
            if row.status == "completed" and completed:
                successful.setdefault(row.source_key, completed)
        items = []
        for key, name, url, method in CATALOGUE:
            enabled = key in ACTIVE_PROFILE.sources or (key in ("company_atlas", "atlas_registry_backfill") and ACTIVE_PROFILE.id == "cardiovascular")
            state = "enabled" if enabled else "excluded" if key in ACTIVE_PROFILE.excluded_sources else "reference_only"
            if enabled and key == "openrouter_web_search" and not os.getenv("OPENROUTER_GLM_API_KEY", "").strip():
                state = "unconfigured"
            if enabled and key == "company_atlas" and not os.getenv("OPENROUTER_GLM_API_KEY", "").strip():
                state = "unconfigured"
            items.append({"key": key, "name": name, "url": url, "method": method,
                          "configuration": state, "latest": latest.get(key),
                          "last_success_at": successful.get(key) or checkpoints.get(key),
                          "publisher_hosts": ACTIVE_PROFILE.company_publishers if key == "company_news" else []})
        return {"profile": ACTIVE_PROFILE.name, "items": items}
