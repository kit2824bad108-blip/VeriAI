from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.rbac import (
    ensure_application_access,
    ensure_application_editable,
    require_capability,
)
from app.database import get_db
from app.dependencies import get_current_user
from app.models.application import Application
from app.models.document import Document
from app.models.enums import ApplicationStatus, FindingSeverity, UserRole
from app.models.finding import ValidationFinding
from app.models.institution import Institution
from app.models.review import ReviewDecision
from app.models.user import User
from app.schemas.application import (
    APPLICATION_TYPES,
    ApplicationCreate,
    ApplicationDetail,
    ApplicationOut,
    ApplicationUpdate,
    DocumentSummary,
    ReviewCreate,
    ReviewOut,
    SeverityCounts,
)
from app.schemas.common import MessageOut, Page

router = APIRouter(tags=["applications"])


def _counts(db: Session, application_ids: list[int]) -> tuple[dict[int, int], dict[int, SeverityCounts]]:
    if not application_ids:
        return {}, {}
    doc_rows = db.execute(
        select(Document.application_id, func.count(Document.id))
        .where(Document.application_id.in_(application_ids))
        .group_by(Document.application_id)
    ).all()
    sev_rows = db.execute(
        select(
            ValidationFinding.application_id,
            ValidationFinding.severity,
            func.count(ValidationFinding.id),
        )
        .where(ValidationFinding.application_id.in_(application_ids))
        .group_by(ValidationFinding.application_id, ValidationFinding.severity)
    ).all()
    doc_counts = {row[0]: row[1] for row in doc_rows}
    severity: dict[int, SeverityCounts] = {}
    for app_id, severity_value, count in sev_rows:
        bucket = severity.setdefault(app_id, SeverityCounts())
        key = severity_value.value if hasattr(severity_value, "value") else str(severity_value)
        if key == FindingSeverity.CRITICAL.value:
            bucket.CRITICAL = count
        elif key == FindingSeverity.WARNING.value:
            bucket.WARNING = count
        elif key == FindingSeverity.INFO.value:
            bucket.INFO = count
    return doc_counts, severity


def _to_out(app: Application, doc_count: int, severity: SeverityCounts) -> ApplicationOut:
    out = ApplicationOut.model_validate(app)
    out.institution_name = app.institution.name if app.institution else None
    out.document_count = doc_count
    out.severity_counts = severity
    return out


def _get_application(db: Session, application_id: int) -> Application:
    app = db.get(Application, application_id)
    if app is None:
        raise NotFoundError("Application not found", code="application_not_found")
    return app


def _validate_type(value: str) -> str:
    if value not in APPLICATION_TYPES:
        raise ValidationError(
            f"application_type must be one of {', '.join(APPLICATION_TYPES)}",
            details={"field": "application_type", "allowed": list(APPLICATION_TYPES)},
        )
    return value


@router.post("/applications", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApplicationOut:
    require_capability(user, "applications:create")
    _validate_type(payload.application_type)

    if user.role == UserRole.INSTITUTION:
        if user.institution_id is None:
            raise ForbiddenError("Account is not linked to an institution", code="no_institution")
        institution_id = user.institution_id
    else:
        if payload.institution_id is None:
            raise ValidationError(
                "institution_id is required for officer/admin accounts",
                details={"field": "institution_id"},
            )
        if db.get(Institution, payload.institution_id) is None:
            raise ValidationError("Unknown institution", details={"field": "institution_id"})
        institution_id = payload.institution_id

    app = Application(
        institution_id=institution_id,
        created_by=user.id,
        application_type=payload.application_type,
        academic_year=payload.academic_year.strip(),
        notes=payload.notes,
        status=ApplicationStatus.DRAFT,
    )
    db.add(app)
    db.commit()
    db.refresh(app)
    request.state.audit_application_id = app.id
    request.state.audit_entity_id = app.id
    return _to_out(app, 0, SeverityCounts())


@router.get("/applications", response_model=Page[ApplicationOut])
def list_applications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: ApplicationStatus | None = Query(None, alias="status"),
    application_type: str | None = None,
    q: str | None = Query(None, max_length=120),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Page[ApplicationOut]:
    require_capability(user, "applications:read")
    conditions = []
    if user.role == UserRole.INSTITUTION:
        if user.institution_id is None:
            return Page[ApplicationOut](items=[], total=0, page=page, page_size=page_size)
        conditions.append(Application.institution_id == user.institution_id)
    if status_filter is not None:
        conditions.append(Application.status == status_filter)
    if application_type:
        conditions.append(Application.application_type == application_type)
    if q:
        conditions.append(Application.academic_year.ilike(f"%{q.strip()}%"))

    total = db.scalar(select(func.count()).select_from(Application).where(*conditions)) or 0
    rows = db.scalars(
        select(Application)
        .where(*conditions)
        .order_by(Application.created_at.desc(), Application.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    doc_counts, severity = _counts(db, [row.id for row in rows])
    return Page[ApplicationOut](
        items=[_to_out(row, doc_counts.get(row.id, 0), severity.get(row.id, SeverityCounts())) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/applications/{application_id}", response_model=ApplicationDetail)
def get_application(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApplicationDetail:
    require_capability(user, "applications:read")
    app = _get_application(db, application_id)
    ensure_application_access(user, app)
    doc_counts, severity = _counts(db, [app.id])
    detail = ApplicationDetail.model_validate(
        _to_out(app, doc_counts.get(app.id, 0), severity.get(app.id, SeverityCounts()))
    )
    detail.documents = [DocumentSummary.model_validate(doc) for doc in app.documents]
    latest = db.scalar(
        select(ReviewDecision)
        .where(ReviewDecision.application_id == app.id)
        .order_by(ReviewDecision.created_at.desc(), ReviewDecision.id.desc())
        .limit(1)
    )
    detail.latest_review = ReviewOut.model_validate(latest) if latest else None
    return detail


@router.put("/applications/{application_id}", response_model=ApplicationOut)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApplicationOut:
    require_capability(user, "applications:update")
    app = _get_application(db, application_id)
    ensure_application_access(user, app)
    ensure_application_editable(app)

    if payload.application_type is not None:
        app.application_type = _validate_type(payload.application_type)
    if payload.academic_year is not None:
        app.academic_year = payload.academic_year.strip()
    if payload.notes is not None:
        app.notes = payload.notes
    db.commit()
    db.refresh(app)
    doc_counts, severity = _counts(db, [app.id])
    return _to_out(app, doc_counts.get(app.id, 0), severity.get(app.id, SeverityCounts()))


@router.delete("/applications/{application_id}", response_model=MessageOut)
def delete_application(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MessageOut:
    require_capability(user, "applications:delete")
    app = _get_application(db, application_id)
    ensure_application_access(user, app)
    if app.status not in (ApplicationStatus.DRAFT, ApplicationStatus.SUBMITTED) and user.role != UserRole.ADMIN:
        raise ForbiddenError(
            "Only draft or submitted applications can be deleted by institutions",
            code="application_locked",
        )
    db.delete(app)
    db.commit()
    return MessageOut(message="Application deleted")


@router.post("/applications/{application_id}/submit", response_model=ApplicationOut)
def submit_application(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApplicationOut:
    require_capability(user, "applications:submit")
    app = _get_application(db, application_id)
    ensure_application_access(user, app)
    if app.status != ApplicationStatus.DRAFT:
        raise ConflictError("Only draft applications can be submitted", code="invalid_transition")
    if not app.documents:
        raise ConflictError("Upload at least one document before submitting", code="no_documents")
    app.status = ApplicationStatus.SUBMITTED
    app.submitted_at = datetime.now(UTC)
    db.commit()
    db.refresh(app)
    doc_counts, severity = _counts(db, [app.id])
    return _to_out(app, doc_counts.get(app.id, 0), severity.get(app.id, SeverityCounts()))


@router.post("/applications/{application_id}/review", response_model=ReviewOut, status_code=201)
def record_review(
    application_id: int,
    payload: ReviewCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ReviewOut:
    """Record a human officer decision. AI output never sets the application status."""
    require_capability(user, "reviews:write")
    app = _get_application(db, application_id)
    if app.status in (ApplicationStatus.DRAFT,):
        raise ConflictError("Submit the application before recording a review", code="invalid_transition")

    decision_to_status = {
        "APPROVE": ApplicationStatus.APPROVED,
        "REJECT": ApplicationStatus.REJECTED,
        "NEEDS_INFO": ApplicationStatus.NEEDS_REVIEW,
    }
    review = ReviewDecision(
        application_id=app.id,
        officer_id=user.id,
        decision=payload.decision,
        comments=payload.comments,
        officer_designation=payload.officer_designation,
    )
    app.status = decision_to_status[payload.decision]
    db.add(review)
    db.commit()
    db.refresh(review)
    return ReviewOut.model_validate(review)
