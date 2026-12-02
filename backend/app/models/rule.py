from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import ComplianceStatus

if TYPE_CHECKING:
    from app.models.application import Application


class ComplianceRule(Base, TimestampMixin):
    __tablename__ = "compliance_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    versions: Mapped[list[ComplianceRuleVersion]] = relationship(
        back_populates="rule", cascade="all, delete-orphan"
    )


class ComplianceRuleVersion(Base, TimestampMixin):
    __tablename__ = "compliance_rule_versions"
    __table_args__ = (UniqueConstraint("rule_id", "version", name="uq_rule_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(
        ForeignKey("compliance_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[str] = mapped_column(String(24), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    spec: Mapped[dict] = mapped_column(JSON, nullable=False)

    rule: Mapped[ComplianceRule] = relationship(back_populates="versions")
    results: Mapped[list[ComplianceResult]] = relationship(back_populates="rule_version")


class ComplianceResult(Base, TimestampMixin):
    __tablename__ = "compliance_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_version_id: Mapped[int] = mapped_column(
        ForeignKey("compliance_rule_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    status: Mapped[ComplianceStatus] = mapped_column(
        Enum(ComplianceStatus, native_enum=False, length=20), nullable=False
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    application: Mapped[Application] = relationship(back_populates="compliance_results")
    rule_version: Mapped[ComplianceRuleVersion] = relationship(back_populates="results")


class RuleApplicationCount(Base):
    """Small helper table counting evaluations, used by the archive/analytics views."""

    __tablename__ = "rule_evaluation_counts"

    rule_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    evaluations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
