"""Classify registry sponsors and seed the cardiovascular Company Atlas."""

import json
import os
import re
import sys
from uuid import UUID
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.company_browse import browse as browse_sponsors
from app.database import database_url
from app.models import DirectoryClassification, DirectoryCompany, Program, Study
from app.openrouter_search import MODEL, URL as OPENROUTER_URL
from app.profiles import ACTIVE_PROFILE

BATCH_SIZE = 35
MAX_MODEL_COST_USD = 0.02
KINDS = {"company", "other", "uncertain"}
KNOWN_ALIASES = {
    "Abbott Medical Devices": "Abbott",
    "Acorai AB": "Acorai",
    "AnaCardio AB": "AnaCardio",
    "Biotronik SE & Co. KG": "Biotronik",
    "Boston Scientific Corporation": "Boston Scientific",
    "HighLife SAS": "HighLife Medical",
}


def normalized(name):
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def reconcile_aliases(engine):
    merged = 0
    with Session(engine) as session:
        rows = session.scalars(select(DirectoryCompany).where(DirectoryCompany.profile_id == ACTIVE_PROFILE.id)).all()
        by_name = {row.name: row for row in rows}
        for alias, canonical in KNOWN_ALIASES.items():
            source, target = by_name.get(alias), by_name.get(canonical)
            if not source or not target or source.id == target.id or source.origin != "registry_sponsor" or not target.website_url:
                continue
            session.delete(source)
            session.flush()
            if target.sponsor_id is None:
                target.sponsor_id = source.sponsor_id
            sources = dict(target.sources or {})
            registry = list(sources.get("registry_sponsors") or [])
            registry.append({"sponsor_id": str(source.sponsor_id), "name": source.name,
                             "study_url": (source.sources or {}).get("registry_study")})
            sources["registry_sponsors"] = registry
            if not target.country and source.country:
                target.country = source.country
                sources["country_basis"] = "registry_sponsor"
                sources["country"] = (source.sources or {}).get("registry_study")
            target.sources = sources
            merged += 1
        session.commit()
    return {"merged_known_aliases": merged}


def classify_batch(rows, key):
    items = [{"i": index, "name": row["name"]} for index, row in enumerate(rows)]
    payload = {
        "model": MODEL, "reasoning": {"effort": "low"}, "max_tokens": 2400, "usage": {"include": True},
        "messages": [
            {"role": "system", "content": "Classify public clinical-trial sponsor names for a cardiovascular company directory. Return only JSON {\"results\":[{\"i\":0,\"kind\":\"company\"}]}, exactly one item per input index, in input order. 'company' means a commercial biopharma, medtech, diagnostics, or device company. 'other' means a person, university, hospital, government, charity, association, or CRO. Use 'uncertain' when the name alone does not establish the organization type. Do not infer a website, address, or CRO opportunity."},
            {"role": "user", "content": json.dumps(items, ensure_ascii=False)},
        ],
    }
    request = Request(OPENROUTER_URL, data=json.dumps(payload).encode(), headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
    })
    with urlopen(request, timeout=70) as response:
        result = json.load(response)
    choices = result.get("choices") or []
    if not choices or choices[0].get("finish_reason") != "stop":
        raise ValueError("Incomplete classification response")
    content = (choices[0].get("message") or {}).get("content", "").strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    values = json.loads(content).get("results")
    if not isinstance(values, list) or len(values) != len(rows):
        raise ValueError("Classification response length mismatch")
    kinds = []
    for index, value in enumerate(values):
        if not isinstance(value, dict) or value.get("i") != index or value.get("kind") not in KINDS:
            raise ValueError("Classification response index or kind mismatch")
        kinds.append(value["kind"])
    cost = (result.get("usage") or {}).get("cost")
    if not isinstance(cost, (int, float)):
        raise ValueError("Classification response has no reported cost")
    return kinds, float(cost)


def run(engine, lookup=classify_batch):
    if ACTIVE_PROFILE.id != "cardiovascular":
        raise ValueError("Registry backfill is currently limited to cardiovascular")
    key = os.getenv("OPENROUTER_GLM_API_KEY", "").strip()
    if not key:
        raise ValueError("OpenRouter key is not configured")
    sponsors = []
    offset = 0
    while True:
        result = browse_sponsors(engine, "", offset, 100)
        sponsors.extend(result["items"])
        offset += len(result["items"])
        if offset >= result["total"] or not result["items"]:
            break
    with Session(engine) as session:
        classified = {str(value) for value in session.scalars(select(DirectoryClassification.sponsor_id).where(
            DirectoryClassification.profile_id == ACTIVE_PROFILE.id))}
        study_rows = session.execute(select(Program.sponsor_id, Study.source_url)
                                     .join(Study, Study.program_id == Program.id)
                                     .where(Program.profile_id == ACTIVE_PROFILE.id)).all()
        study_url = {}
        for sponsor_id, url in study_rows:
            study_url.setdefault(str(sponsor_id), url)
    pending = [row for row in sponsors if row["id"] not in classified]
    counts = {"company": 0, "other": 0, "uncertain": 0}
    added = linked = batches = 0
    cost = 0.0
    errors = []
    for start in range(0, len(pending), BATCH_SIZE):
        if cost >= MAX_MODEL_COST_USD:
            errors.append("Local model cost budget reached")
            break
        batch = pending[start:start + BATCH_SIZE]
        try:
            kinds, billed = lookup(batch, key)
        except (ValueError, KeyError, TypeError, TimeoutError, HTTPError, URLError) as error:
            errors.append(str(error)[:150])
            break
        cost += billed
        batches += 1
        with Session(engine) as session:
            existing = session.scalars(select(DirectoryCompany).where(DirectoryCompany.profile_id == ACTIVE_PROFILE.id)).all()
            by_name = {normalized(row.name): row for row in existing}
            for sponsor, kind in zip(batch, kinds):
                counts[kind] += 1
                session.add(DirectoryClassification(profile_id=ACTIVE_PROFILE.id, sponsor_id=UUID(sponsor["id"]),
                                                    kind=kind, model=MODEL))
                if kind != "company":
                    continue
                canonical_name = KNOWN_ALIASES.get(sponsor["name"], sponsor["name"])
                matched = by_name.get(normalized(canonical_name))
                if matched and matched.sponsor_id is None:
                    matched.sponsor_id = UUID(sponsor["id"])
                    if not matched.country and sponsor["country"]:
                        matched.country = sponsor["country"]
                        sources = dict(matched.sources or {})
                        sources["country"] = study_url.get(sponsor["id"])
                        sources["country_basis"] = "registry_sponsor"
                        matched.sources = sources
                    linked += 1
                elif matched:
                    sources = dict(matched.sources or {})
                    registry = list(sources.get("registry_sponsors") or [])
                    registry.append({"sponsor_id": sponsor["id"], "name": sponsor["name"],
                                     "study_url": study_url.get(sponsor["id"])})
                    sources["registry_sponsors"] = registry
                    matched.sources = sources
                    linked += 1
                elif not matched:
                    entry = DirectoryCompany(profile_id=ACTIVE_PROFILE.id, sponsor_id=UUID(sponsor["id"]),
                                             origin="registry_sponsor", name=sponsor["name"],
                                             country=sponsor["country"], sources={
                                                 "registry_sponsor_id": sponsor["id"],
                                                 "registry_study": study_url.get(sponsor["id"]),
                                                 "classification": "model_from_sponsor_name",
                                                 "country_basis": "registry_sponsor" if sponsor["country"] else None,
                                             })
                    session.add(entry)
                    by_name[normalized(sponsor["name"])] = entry
                    added += 1
            session.commit()
    merged = reconcile_aliases(engine)["merged_known_aliases"]
    return {"profile_id": ACTIVE_PROFILE.id, "eligible_sponsors": len(sponsors),
            "previously_classified": len(classified), "classified_this_run": sum(counts.values()),
            "classification": counts, "new_atlas_entries": added, "linked_existing_entries": linked,
            "batches": batches, "merged_known_aliases": merged, "reported_model_cost_usd": round(cost, 8),
            "remaining_unclassified": len(pending) - sum(counts.values()), "web_search_requests": 0,
            "errors": errors}


if __name__ == "__main__":
    from sqlalchemy import create_engine
    engine = create_engine(database_url(), pool_pre_ping=True)
    print(json.dumps(reconcile_aliases(engine) if "--reconcile" in sys.argv else run(engine), indent=2))
