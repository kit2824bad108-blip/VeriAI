from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import ReviewDecisionType

if TYPE_CHECKING:
    from app.models.application import Application


class ReviewDecision(Base, TimestampMixin):
    __tablename__ = "review_decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    officer_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=False
    )
    decision: Mapped[ReviewDecisionType] = mapped_column(
        Enum(ReviewDecisionType, native_enum=False, length=16), nullable=False
    )
    comments: Mapped[str] = mapped_column(Text, nullable=False)
    # Free-text designation of the officer at decision time (role is not enough evidence).
    officer_designation: Mapped[str | None] = mapped_column(String(120), nullable=True)

    application: Mapped[Application] = relationship(back_populates="review_decisions")
