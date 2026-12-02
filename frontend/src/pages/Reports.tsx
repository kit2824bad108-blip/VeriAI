import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ApplicationTabs from "../components/ApplicationTabs";
import { ErrorBanner, Loading, Notice } from "../components/Feedback";
import { analysisApi, apiErrorMessage } from "../services/api";
import type { ReportSummary } from "../types";

export default function Reports() {
  const { id } = useParams();
  const applicationId = Number(id);
  const [summary, setSummary] = useState<ReportSummary | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setError("");
    try {
      setSummary(await analysisApi.report(applicationId));
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  }, [applicationId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!summary) return <Loading />;

  async function download() {
    const url = await analysisApi.reportBlob(applicationId);
    const anchor = window.document.createElement("a");
    anchor.href = url;
    anchor.download = `veriai-application-${applicationId}.pdf`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      <div>
        <Link className="text-sm text-muted underline" to={`/applications/${applicationId}`}>
          ← Application #{applicationId}
        </Link>
        <h1 className="mt-2 text-xl font-semibold">Verification report</h1>
        <p className="text-sm text-muted">
          A PDF summarising findings with their evidence, rule versions, the officer decision and
          the audit trail.
        </p>
      </div>
      <ApplicationTabs applicationId={applicationId} />

      <div className="card space-y-4">
        <div className="grid grid-cols-3 gap-4 text-sm">
          <div>
            <div className="text-xs uppercase tracking-wide text-muted">Status</div>
            <div className="mt-1 font-medium">
              {summary.report_available ? "Report generated" : "Not generated yet"}
            </div>
          </div>
          <div>
            <div className="text-xs uppercase tracking-wide text-muted">Generated</div>
            <div className="mt-1">
              {summary.generated_at ? new Date(summary.generated_at).toLocaleString() : "—"}
            </div>
          </div>
          <div>
            <div className="text-xs uppercase tracking-wide text-muted">SHA-256</div>
            <div className="mt-1 font-mono text-[11px] break-all">{summary.sha256 ?? "—"}</div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-4 text-sm">
          <div>
            <div className="mb-1 text-xs uppercase tracking-wide text-muted">Findings</div>
            {Object.entries(summary.finding_counts).map(([severity, count]) => (
              <div key={severity} className="flex justify-between border-b border-line py-1">
                <span>{severity}</span>
                <span>{count}</span>
              </div>
            ))}
          </div>
          <div>
            <div className="mb-1 text-xs uppercase tracking-wide text-muted">Rules</div>
            {Object.entries(summary.compliance_counts).map(([status, count]) => (
              <div key={status} className="flex justify-between border-b border-line py-1">
                <span>{status.replace("_", " ")}</span>
                <span>{count}</span>
              </div>
            ))}
          </div>
        </div>

        <Notice>
          Reports are preliminary decision support. They are not official AICTE documents and do not
          transfer regulatory authority to the software.
        </Notice>

        <div className="flex gap-2">
          <button
            className="btn-primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                setSummary(await analysisApi.generateReport(applicationId));
              } catch (err) {
                setError(apiErrorMessage(err));
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? "Generating…" : summary.report_available ? "Regenerate report" : "Generate report"}
          </button>
          <button className="btn-secondary" onClick={() => void download()} disabled={!summary.report_available}>
            Download PDF
          </button>
        </div>
      </div>
    </div>
  );
}
