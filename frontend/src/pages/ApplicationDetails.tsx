import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ApplicationTabs from "../components/ApplicationTabs";
import { SeverityBadge, SourceBadge, StatusBadge } from "../components/Badges";
import EvidenceViewer from "../components/EvidenceViewer";
import { EmptyState, ErrorBanner, Loading, Notice } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";
import { analysisApi, apiErrorMessage, applicationsApi, documentsApi } from "../services/api";
import type {
  ApplicationDetail,
  DocumentCategory,
  Evidence,
  Finding,
  ValidationSummary,
} from "../types";

const CATEGORIES: DocumentCategory[] = [
  "INSTITUTIONAL_REGISTRATION",
  "FIRE_SAFETY_CERT",
  "FACULTY_RECORD",
  "INFRASTRUCTURE_CERT",
  "BUILDING_RECORD",
  "AFFIDAVIT",
  "FINANCIAL_RECORD",
  "OTHER",
];

export default function ApplicationDetails() {
  const { id } = useParams();
  const applicationId = Number(id);
  const { user } = useAuth();
  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [validation, setValidation] = useState<ValidationSummary | null>(null);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const [category, setCategory] = useState<DocumentCategory>("FIRE_SAFETY_CERT");
  const [file, setFile] = useState<File | null>(null);
  const [evidence, setEvidence] = useState<Evidence[] | null>(null);
  const [decision, setDecision] = useState("APPROVE");
  const [comments, setComments] = useState("");
  const [designation, setDesignation] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [detail, summary] = await Promise.all([
        applicationsApi.get(applicationId),
        analysisApi.validation(applicationId).catch(() => null),
      ]);
      setApplication(detail);
      setValidation(summary);
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  }, [applicationId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runAction(action: () => Promise<unknown>) {
    setBusy(true);
    setActionError("");
    try {
      await action();
      await load();
    } catch (err) {
      setActionError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!application) return <Loading />;

  const isInstitutionOwner = user?.role === "INSTITUTION";
  const canUpload = isInstitutionOwner || user?.role === "ADMIN";
  const canReview = user?.role === "OFFICER" || user?.role === "ADMIN";
  const pending = validation?.documents_pending ?? application.documents.filter((document) => document.status !== "PROCESSED").length;

  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <Link className="text-sm text-muted underline" to="/applications">← Applications</Link>
          <h1 className="mt-2 text-xl font-semibold">
            Application #{application.id} · {application.academic_year}
          </h1>
          <p className="text-sm text-muted">
            {application.institution_name} · {application.application_type.replace(/_/g, " ")} ·{" "}
            {application.document_count} document(s)
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          <StatusBadge status={application.status} />
          {application.status === "DRAFT" && isInstitutionOwner ? (
            <button
              className="btn-secondary"
              disabled={busy || application.documents.length === 0}
              onClick={() => runAction(() => applicationsApi.submit(application.id))}
            >
              Submit application
            </button>
          ) : null}
        </div>
      </div>

      <ApplicationTabs applicationId={application.id} />
      {actionError ? <ErrorBanner message={actionError} /> : null}

      <div className="grid grid-cols-3 gap-4">
        {(["CRITICAL", "WARNING", "INFO"] as const).map((severity) => (
          <div className="card" key={severity}>
            <div className="flex items-center justify-between">
              <SeverityBadge severity={severity} />
              <span className="text-2xl font-semibold">
                {application.severity_counts[severity] ?? 0}
              </span>
            </div>
            <p className="mt-2 text-xs text-muted">
              {severity === "CRITICAL"
                ? "Blocks a favourable preliminary view"
                : severity === "WARNING"
                  ? "Needs officer attention"
                  : "Advisory only"}
            </p>
          </div>
        ))}
      </div>

      {pending > 0 ? (
        <Notice tone="warn">
          {pending} document(s) are still processing. Findings refresh once processing finishes.
        </Notice>
      ) : null}

      <section className="card">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold">Documents</h2>
            <p className="text-xs text-muted">
              Originals are stored outside the web root and served only through authenticated
              endpoints.
            </p>
          </div>
          <button
            className="btn-primary"
            disabled={busy || pending > 0}
            onClick={() => runAction(() => analysisApi.runValidation(application.id))}
          >
            {busy ? "Running…" : "Run validation"}
          </button>
        </div>

        {application.documents.length === 0 ? (
          <EmptyState title="No documents uploaded" hint="Upload the supporting document pack below." />
        ) : (
          <div className="overflow-hidden rounded border border-line">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="th">File</th>
                  <th className="th">Category</th>
                  <th className="th">Pages</th>
                  <th className="th">Status</th>
                  <th className="th"> </th>
                </tr>
              </thead>
              <tbody>
                {application.documents.map((document) => (
                  <tr key={document.id}>
                    <td className="td">{document.original_filename}</td>
                    <td className="td text-xs">{document.category.replace(/_/g, " ")}</td>
                    <td className="td">{document.page_count ?? "—"}</td>
                    <td className="td text-xs">{document.status}</td>
                    <td className="td text-right">
                      <Link
                        className="text-sm underline"
                        to={`/applications/${application.id}/documents/${document.id}`}
                      >
                        Open
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {canUpload ? (
          <div className="mt-4 flex flex-wrap items-end gap-3 border-t border-line pt-4">
            <div>
              <label className="label" htmlFor="category">Category</label>
              <select id="category" className="input" value={category} onChange={(event) => setCategory(event.target.value as DocumentCategory)}>
                {CATEGORIES.map((value) => (
                  <option key={value} value={value}>{value.replace(/_/g, " ")}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="file">PDF, PNG or JPEG (max 25 MB)</label>
              <input id="file" className="input" type="file" accept="application/pdf,image/png,image/jpeg" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
            </div>
            <button
              className="btn-secondary"
              disabled={!file || busy}
              onClick={() => {
                if (!file) return;
                const selected = file;
                void runAction(async () => {
                  await documentsApi.upload(application.id, category, selected);
                  setFile(null);
                });
              }}
            >
              Upload & analyze
            </button>
          </div>
        ) : null}
      </section>

      <section className="card">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold">Findings</h2>
            <p className="text-xs text-muted">
              Source badges separate deterministic rules, model predictions and extraction-derived
              observations. Every finding links to its evidence.
            </p>
          </div>
          <span className="text-xs text-muted">
            {validation?.findings.length ?? 0} finding(s)
          </span>
        </div>
        {!validation || validation.findings.length === 0 ? (
          <EmptyState title="No findings yet" hint="Run validation after the documents finish processing." />
        ) : (
          <ul className="divide-y divide-line">
            {validation.findings.map((finding: Finding) => (
              <li key={finding.id} className="py-3">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={finding.severity} />
                      <SourceBadge source={finding.source} />
                      <span className="text-sm font-medium">{finding.title}</span>
                    </div>
                    <p className="mt-1 text-sm text-muted">{finding.description}</p>
                    <p className="mt-1 text-xs text-muted">
                      {finding.rule_id
                        ? `Rule ${finding.rule_id} v${finding.rule_version}`
                        : finding.check_id}
                      {finding.model_confidence !== null
                        ? ` · confidence ${finding.model_confidence.toFixed(2)}`
                        : ""}
                      {` · ${finding.evidence.length} evidence record(s)`}
                    </p>
                    <p className="mt-1 text-xs italic text-muted">{finding.recommended_action}</p>
                  </div>
                  <button className="btn-secondary whitespace-nowrap" onClick={() => setEvidence(finding.evidence)}>
                    View evidence
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {canReview ? (
        <section className="card">
          <h2 className="text-sm font-semibold">Officer decision</h2>
          <p className="mb-3 text-xs text-muted">
            Human decision, recorded in the audit log. Automated findings never change this status
            without your action.
          </p>
          {application.latest_review ? (
            <div className="mb-3 rounded border border-line bg-paper px-3 py-2 text-sm">
              <strong>{application.latest_review.decision}</strong> — {application.latest_review.comments}
              <div className="text-xs text-muted">
                Officer {application.latest_review.officer_id} ·{" "}
                {new Date(application.latest_review.created_at).toLocaleString()}
              </div>
            </div>
          ) : null}
          <div className="grid grid-cols-4 gap-3">
            <div>
              <label className="label" htmlFor="decision">Decision</label>
              <select id="decision" className="input" value={decision} onChange={(event) => setDecision(event.target.value)}>
                <option value="APPROVE">APPROVE</option>
                <option value="REJECT">REJECT</option>
                <option value="NEEDS_INFO">NEEDS INFO</option>
              </select>
            </div>
            <div className="col-span-2">
              <label className="label" htmlFor="comments">Comments (required)</label>
              <input id="comments" className="input" value={comments} onChange={(event) => setComments(event.target.value)} minLength={3} />
            </div>
            <div>
              <label className="label" htmlFor="designation">Designation</label>
              <input id="designation" className="input" value={designation} onChange={(event) => setDesignation(event.target.value)} placeholder="e.g. Regional Officer" />
            </div>
          </div>
          <button
            className="btn-primary mt-3"
            disabled={busy || comments.trim().length < 3}
            onClick={() =>
              runAction(async () => {
                await applicationsApi.review(application.id, {
                  decision,
                  comments,
                  officer_designation: designation || undefined,
                });
                setComments("");
              })
            }
          >
            Record decision
          </button>
        </section>
      ) : null}

      {evidence ? <EvidenceViewer evidence={evidence} onClose={() => setEvidence(null)} /> : null}
    </div>
  );
}
