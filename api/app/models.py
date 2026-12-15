from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PostgreSQLUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Sponsor(Base):
    __tablename__ = "sponsors"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    country: Mapped[str | None] = mapped_column(String(100))
    country_evidence: Mapped[dict | None] = mapped_column(JSONB)
    country_lookup_status: Mapped[str | None] = mapped_column(String(20))
    country_lookup_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    aliases: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    website_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DirectoryCompany(Base):
    __tablename__ = "directory_companies"
    __table_args__ = (UniqueConstraint("profile_id", "domain"), UniqueConstraint("profile_id", "sponsor_id"))

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    profile_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    domain: Mapped[str | None] = mapped_column(String(250))
    sponsor_id: Mapped[UUID | None] = mapped_column(ForeignKey("sponsors.id"))
    origin: Mapped[str] = mapped_column(String(30), nullable=False, default="official_website")
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    website_url: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(300))
    phone: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(Text)
    sources: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class DirectoryClassification(Base):
    __tablename__ = "directory_classifications"
    __table_args__ = (UniqueConstraint("profile_id", "sponsor_id"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    profile_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    sponsor_id: Mapped[UUID] = mapped_column(ForeignKey("sponsors.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Program(Base):
    __tablename__ = "programs"
    __table_args__ = (UniqueConstraint("profile_id", "sponsor_id", "normalized_name"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    profile_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    sponsor_id: Mapped[UUID] = mapped_column(ForeignKey("sponsors.id"), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(300), nullable=False)
    display_name: Mapped[str] = mapped_column(String(300), nullable=False)
    indication: Mapped[str | None] = mapped_column(String(300))
    modality: Mapped[str | None] = mapped_column(String(100))
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Study(Base):
    __tablename__ = "studies"
    __table_args__ = (UniqueConstraint("registry", "external_id"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    program_id: Mapped[UUID] = mapped_column(ForeignKey("programs.id"), nullable=False, index=True)
    registry_name: Mapped[str] = mapped_column("registry", String(100), nullable=False)
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    phase: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str | None] = mapped_column(String(100))
    countries: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    first_posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    registry_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class SourceRecord(Base):
    __tablename__ = "source_records"
    __table_args__ = (UniqueConstraint("source_key", "external_id"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    source_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(300), nullable=False)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    publisher: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    first_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    permitted_text: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    program_id: Mapped[UUID] = mapped_column(ForeignKey("programs.id"), nullable=False, index=True)
    source_record_id: Mapped[UUID] = mapped_column(ForeignKey("source_records.id"), nullable=False, index=True)
    claim_type: Mapped[str] = mapped_column(String(120), nullable=False)
    supporting_passage: Mapped[str | None] = mapped_column(Text)
    event_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[int | None] = mapped_column(Integer)
    claims: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (UniqueConstraint("profile_id", "program_id"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    profile_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    program_id: Mapped[UUID] = mapped_column(ForeignKey("programs.id"), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score_reasons: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(60), nullable=False, default="new")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class SearchSchedule(Base):
    __tablename__ = "search_schedules"

    profile_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AtlasSchedule(Base):
    __tablename__ = "atlas_schedules"

    profile_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SearchRun(Base):
    __tablename__ = "search_runs"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    profile_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    trigger: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SearchRunSource(Base):
    __tablename__ = "search_run_sources"
    __table_args__ = (UniqueConstraint("run_id", "source_key"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("search_runs.id"), nullable=False, index=True)
    source_key: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="queued")
    records_seen: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_changed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text)
    checkpoint: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class BusinessSignal(Base):
    __tablename__ = "business_signals"
    __table_args__ = (UniqueConstraint("profile_id", "program_id", "signal_key"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    profile_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    program_id: Mapped[UUID] = mapped_column(ForeignKey("programs.id"), nullable=False, index=True)
    evidence_id: Mapped[UUID] = mapped_column(ForeignKey("evidence.id"), nullable=False, index=True)
    signal_key: Mapped[str] = mapped_column(String(180), nullable=False)
    signal_type: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    event_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FundingEvent(Base):
    __tablename__ = "funding_events"
    __table_args__ = (UniqueConstraint("source_record_id", "program_id"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    program_id: Mapped[UUID] = mapped_column(ForeignKey("programs.id"), nullable=False, index=True)
    source_record_id: Mapped[UUID] = mapped_column(ForeignKey("source_records.id"), nullable=False, index=True)
    amount: Mapped[str | None] = mapped_column(String(100))
    funding_type: Mapped[str | None] = mapped_column(String(100))
    investors: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    intended_use: Mapped[str | None] = mapped_column(Text)
    announced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Tender(Base):
    __tablename__ = "tenders"

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    profile_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    source_record_id: Mapped[UUID] = mapped_column(ForeignKey("source_records.id"), nullable=False, unique=True)
    notice_id: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    buyer: Mapped[str] = mapped_column(String(500), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    procurement_stage: Mapped[str] = mapped_column(String(80), nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    geography: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)


class SourceCheckpoint(Base):
    __tablename__ = "source_checkpoints"
    __table_args__ = (UniqueConstraint("profile_id", "source_key"),)

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    profile_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    source_key: Mapped[str] = mapped_column(String(100), nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cursor: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
