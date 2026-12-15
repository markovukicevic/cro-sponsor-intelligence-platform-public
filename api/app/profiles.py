import os
import re
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class MarketConfig(BaseModel):
    regions: list[str]
    sponsor_types: list[str]
    indications: list[str]
    languages: list[str]


class QueryConfig(BaseModel):
    discovery: list[str]
    monitor: list[str]
    cordis: list[str] = Field(default_factory=list)
    eib: list[str] = Field(default_factory=list)
    ted: list[str] = Field(default_factory=list)


class ReviewedProgram(BaseModel):
    sponsor: str
    title: str
    registry_ids: list[str]
    funding_project_ids: list[str] = Field(default_factory=list)
    rationale: str


class ProfileConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    enabled: bool
    market: MarketConfig
    queries: QueryConfig
    sources: list[str]
    excluded_sources: list[str]
    capabilities: list[str]
    scoring: dict[str, int] = Field(min_length=1)
    eib_projects: dict[str, str] = Field(default_factory=dict)
    company_publishers: list[str] = Field(default_factory=list)
    scoring_fit_terms: list[str] = Field(default_factory=list)
    reviewed_programs: dict[str, ReviewedProgram] = Field(default_factory=dict)


def load_profile(path: Path) -> ProfileConfig:
    with path.open(encoding="utf-8") as profile_file:
        raw_profile = yaml.safe_load(profile_file)
    profile = ProfileConfig.model_validate(raw_profile)
    if sum(profile.scoring.values()) != 100:
        raise ValueError(f"Profile {profile.id} scoring weights must total 100")
    if set(profile.sources) & set(profile.excluded_sources):
        raise ValueError(f"Profile {profile.id} cannot enable and exclude the same source")
    return profile


PROFILE_DIRECTORY = Path(__file__).resolve().parents[1] / "config" / "profiles"
PROFILE_KEY = os.getenv("CRO_PROFILE", "cardiovascular")
if not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", PROFILE_KEY):
    raise ValueError("Invalid CRO_PROFILE")
ACTIVE_PROFILE = load_profile(PROFILE_DIRECTORY / f"{PROFILE_KEY}.yaml")
if ACTIVE_PROFILE.id != PROFILE_KEY or not ACTIVE_PROFILE.enabled:
    raise ValueError("CRO_PROFILE must match an enabled profile ID")
SAMPLE_PROFILE = load_profile(PROFILE_DIRECTORY / "diabetes.yaml")
