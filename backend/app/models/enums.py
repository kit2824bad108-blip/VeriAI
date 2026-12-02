from __future__ import annotations

from enum import Enum


class UserRole(str, Enum):
    INSTITUTION = "INSTITUTION"
    OFFICER = "OFFICER"
    ADMIN = "ADMIN"


class ApplicationStatus(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    PROCESSING = "PROCESSING"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class DocumentCategory(str, Enum):
    INSTITUTIONAL_REGISTRATION = "INSTITUTIONAL_REGISTRATION"
    FIRE_SAFETY_CERT = "FIRE_SAFETY_CERT"
    FACULTY_RECORD = "FACULTY_RECORD"
    INFRASTRUCTURE_CERT = "INFRASTRUCTURE_CERT"
    BUILDING_RECORD = "BUILDING_RECORD"
    AFFIDAVIT = "AFFIDAVIT"
    FINANCIAL_RECORD = "FINANCIAL_RECORD"
    OTHER = "OTHER"


class DocumentStatus(str, Enum):
    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


class FindingSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class FindingSource(str, Enum):
    RULE = "RULE"
    MODEL = "MODEL"
    OCR = "OCR"


class ComplianceStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    ERROR = "ERROR"


class ReviewDecisionType(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    NEEDS_INFO = "NEEDS_INFO"
