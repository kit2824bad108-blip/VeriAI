import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ApplicationTabs from "../components/ApplicationTabs";
import { SeverityBadge } from "../components/Badges";
import EvidenceViewer from "../components/EvidenceViewer";
import { EmptyState, ErrorBanner, Loading, Notice } from "../components/Feedback";
import { analysisApi, apiErrorMessage, applicationsApi } from "../services/api";
import type { ComplianceSummary, Evidence } from "../types";

const STATUS_STYLE: Record<string, string> = {
  PASS: "bg-emerald-50 text-emerald-700 border-emerald-200",
  FAIL: "bg-red-50 text-red-700 border-red-200",
  NOT_APPLICABLE: "bg-slate-100 text-slate-600 border-slate-200",
  ERROR: "bg-amber-50 text-amber-800 border-amber-200",
};

export default function ComplianceResults() {
  const { id } = useParams();
  const applicationId = Number(id);
  const [summary, setSummary] = useState<ComplianceSummary | null>(null);
  const [applicationLabel, setApplicationLabel] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [evidence, setEvidence] = useState<Evidence[] | null>(null);

  const load = useCallback(async () => {
    setError("");
    try {
      const [compliance, application] = await Promise.all([
        analysisApi.compliance(applicationId),
        applicationsApi.get(applicationId),
      ]);
      setSummary(compliance);
      setApplicationLabel(`${application.institution_name} · ${application.academic_year}`);
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  }, [applicationId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!summary) return <Loading />;

  return (
    <div className="space-y-4">
      <div>
        <Link className="text-sm text-muted underline" to={`/applications/${applicationId}`}>
          ← Application #{applicationId}
        </Link>
        <h1 className="mt-2 text-xl font-semibold">Compliance results</h1>
        <p className="text-sm text-muted">{applicationLabel}</p>
      </div>
      <ApplicationTabs applicationId={applicationId} />

      <div className="flex items-center justify-between">
        <div className="flex gap-2 text-xs">
          {Object.entries(summary.counts).map(([status, count]) => (
            <span key={status} className={`rounded border px-2 py-1 ${STATUS_STYLE[status]}`}>
              {status.replace("_", " ")}: {count}
            </span>
          ))}
        </div>
        <button
          className="btn-primary"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              setSummary(await analysisApi.runCompliance(applicationId));
            } catch (err) {
              setError(apiErrorMessage(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Evaluating…" : "Run compliance"}
        </button>
      </div>

      <Notice>{summary.rule_file_notice}</Notice>

      {summary.results.length === 0 ? (
        <EmptyState title="No rules evaluated" hint="Run compliance after uploading documents." />
      ) : (
        <div className="overflow-hidden rounded-lg border border-line bg-white">
          <table className="w-full">
            <thead>
              <tr>
                <th className="th">Rule</th>
                <th className="th">Version</th>
                <th className="th">Status</th>
                <th className="th">Message</th>
                <th className="th">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {summary.results.map((result) => (
                <tr key={result.id}>
                  <td className="td">
                    <div className="text-sm font-medium">{result.rule_title ?? result.rule_key}</div>
                    <div className="font-mono text-[11px] text-muted">{result.rule_key}</div>
                  </td>
                  <td className="td text-xs">{result.rule_version}</td>
                  <td className="td">
                    <span className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${STATUS_STYLE[result.status]}`}>
                      {result.status.replace("_", " ")}
                    </span>
                    {result.severity ? (
                      <div className="mt-1"><SeverityBadge severity={result.severity} /></div>
                    ) : null}
                  </td>
                  <td className="td text-sm">{result.message}</td>
                  <td className="td">
                    {result.evidence.length ? (
                      <button className="text-xs underline" onClick={() => setEvidence(result.evidence)}>
                        {result.evidence.length} record(s)
                      </button>
                    ) : (
                      <span className="text-xs text-muted">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {evidence ? <EvidenceViewer evidence={evidence} onClose={() => setEvidence(null)} /> : null}
    </div>
  );
}
