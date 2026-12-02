export type Role = "INSTITUTION" | "OFFICER" | "ADMIN";

export type ApplicationStatus =
  | "DRAFT"
  | "SUBMITTED"
  | "PROCESSING"
  | "NEEDS_REVIEW"
  | "APPROVED"
  | "REJECTED";

export type DocumentCategory =
  | "INSTITUTIONAL_REGISTRATION"
  | "FIRE_SAFETY_CERT"
  | "FACULTY_RECORD"
  | "INFRASTRUCTURE_CERT"
  | "BUILDING_RECORD"
  | "AFFIDAVIT"
  | "FINANCIAL_RECORD"
  | "OTHER";

export type Severity = "CRITICAL" | "WARNING" | "INFO";
export type FindingSource = "RULE" | "MODEL" | "OCR";

export interface Institution {
  id: number;
  name: string;
  code: string;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  institution_id: number | null;
  institution: Institution | null;
  is_active: boolean;
  created_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface SeverityCounts {
  CRITICAL: number;
  WARNING: number;
  INFO: number;
}

export interface Application {
  id: number;
  institution_id: number;
  institution_name: string | null;
  application_type: string;
  academic_year: string;
  status: ApplicationStatus;
  notes: string | null;
  submitted_at: string | null;
  created_at: string;
  document_count: number;
  severity_counts: SeverityCounts;
}

export interface DocumentSummary {
  id: number;
  category: DocumentCategory;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  status: string;
  page_count: number | null;
  created_at: string;
}

export interface Review {
  id: number;
  officer_id: number;
  decision: string;
  comments: string;
  officer_designation: string | null;
  created_at: string;
}

export interface ApplicationDetail extends Application {
  documents: DocumentSummary[];
  latest_review: Review | null;
}

export interface ExtractedField {
  id: number;
  field_name: string;
  value: string;
  page: number;
  bbox: { x0: number; y0: number; x1: number; y1: number };
  text: string;
  confidence: number;
  extractor: string;
  extraction_version: string;
}

export interface Job {
  id: number;
  document_id: number;
  status: string;
  stage: string | null;
  attempts: number;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
}

export interface DocumentDetail extends DocumentSummary {
  detected_category: string | null;
  sha256: string;
  has_text_layer: boolean | null;
  ocr_confidence: number | null;
  extracted_fields: ExtractedField[];
  job: Job | null;
  pdf_metadata: Record<string, unknown> | null;
}

export interface Evidence {
  id: number;
  document_id: number | null;
  page: number;
  bbox: { x0: number; y0: number; x1: number; y1: number } | null;
  extracted_text: string;
  source: FindingSource;
  confidence: number | null;
  locator: string | null;
}

export interface Finding {
  id: number;
  application_id: number;
  document_id: number | null;
  check_id: string;
  title: string;
  description: string;
  severity: Severity;
  source: FindingSource;
  rule_id: string | null;
  rule_version: string | null;
  model_confidence: number | null;
  details: Record<string, unknown> | null;
  created_at: string;
  evidence: Evidence[];
  recommended_action: string;
}

export interface ValidationSummary {
  application_id: number;
  documents_processed: number;
  documents_pending: number;
  findings: Finding[];
  severity_counts: Record<string, number>;
  run_at: string | null;
}

export interface ComplianceResult {
  id: number;
  rule_key: string;
  rule_title: string | null;
  rule_version: string;
  status: "PASS" | "FAIL" | "NOT_APPLICABLE" | "ERROR";
  severity: Severity | null;
  message: string;
  evaluated_at: string;
  details: Record<string, unknown> | null;
  evidence: Evidence[];
}

export interface ComplianceSummary {
  application_id: number;
  rules_evaluated: number;
  counts: Record<string, number>;
  results: ComplianceResult[];
  evaluated_at: string | null;
  rule_file_notice: string;
}

export interface ReportSummary {
  application_id: number;
  report_available: boolean;
  generated_at: string | null;
  sha256: string | null;
  finding_counts: Record<string, number>;
  compliance_counts: Record<string, number>;
  latest_decision: string | null;
  download_path: string;
}

export interface AuditEntry {
  id: number;
  action: string;
  entity_type: string | null;
  entity_id: number | null;
  status_code: number | null;
  actor_name: string | null;
  actor_role: string | null;
  ip_address: string | null;
  detail: Record<string, unknown> | null;
  created_at: string | null;
}

export interface Verification {
  document_id: number;
  qr_payloads: string[];
  qr_registry_status: string;
  qr_notice: string;
  signature_status: string;
  signature_notice: string;
}

export interface ExtractionSummary {
  document_id: number;
  status: string;
  detected_category: string | null;
  page_count: number | null;
  has_text_layer: boolean | null;
  ocr_confidence: number | null;
  fields: ExtractedField[];
  job: Job | null;
}
