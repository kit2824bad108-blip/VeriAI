from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import JSON, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import FindingSeverity, FindingSource

if TYPE_CHECKING:
    from app.models.application import Application
    from app.models.document import Document


class ValidationFinding(Base, TimestampMixin):
    __tablename__ = "validation_findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    check_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity, native_enum=False, length=16), nullable=False, index=True
    )
    source: Mapped[FindingSource] = mapped_column(
        Enum(FindingSource, native_enum=False, length=12), nullable=False, index=True
    )
    rule_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    rule_version: Mapped[str | None] = mapped_column(String(24), nullable=True)
    model_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    application: Mapped[Application] = relationship(back_populates="findings")
    evidence: Mapped[list[EvidenceRecord]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )


class EvidenceRecord(Base, TimestampMixin):
    """A machine-readable pointer to the exact place a finding came from.

    A finding without at least one evidence record is a bug, enforced by the
    evidence guard in validation/evidence/guard.py and by tests.
    """

    __tablename__ = "evidence_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    finding_id: Mapped[int] = mapped_column(
        ForeignKey("validation_findings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    page: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    bbox: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[FindingSource] = mapped_column(
        Enum(FindingSource, native_enum=False, length=12), nullable=False
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    locator: Mapped[str | None] = mapped_column(String(255), nullable=True)

    finding: Mapped[ValidationFinding] = relationship(back_populates="evidence")
    document: Mapped[Document | None] = relationship(back_populates="evidence")
