import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ApplicationTabs from "../components/ApplicationTabs";
import { EmptyState, ErrorBanner, Loading } from "../components/Feedback";
import { analysisApi, apiErrorMessage } from "../services/api";
import type { AuditEntry } from "../types";

export default function AuditLogs() {
  const { id } = useParams();
  const applicationId = Number(id);
  const [entries, setEntries] = useState<AuditEntry[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    analysisApi
      .audit(applicationId)
      .then((page) => setEntries(page.items))
      .catch((err) => setError(apiErrorMessage(err)));
  }, [applicationId]);

  if (error) return <ErrorBanner message={error} />;

  return (
    <div className="space-y-4">
      <div>
        <Link className="text-sm text-muted underline" to={`/applications/${applicationId}`}>
          ← Application #{applicationId}
        </Link>
        <h1 className="mt-2 text-xl font-semibold">Audit trail</h1>
        <p className="text-sm text-muted">
          Every state-changing request is recorded with actor, action, entity and status.
        </p>
      </div>
      <ApplicationTabs applicationId={applicationId} />

      {!entries ? (
        <Loading />
      ) : entries.length === 0 ? (
        <EmptyState title="No audit entries" />
      ) : (
        <div className="overflow-hidden rounded-lg border border-line bg-white">
          <table className="w-full">
            <thead>
              <tr>
                <th className="th">When</th>
                <th className="th">Actor</th>
                <th className="th">Action</th>
                <th className="th">Entity</th>
                <th className="th">HTTP</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={entry.id}>
                  <td className="td text-xs">
                    {entry.created_at ? new Date(entry.created_at).toLocaleString() : "—"}
                  </td>
                  <td className="td text-xs">
                    {entry.actor_name ?? "—"}
                    {entry.actor_role ? ` · ${entry.actor_role}` : ""}
                  </td>
                  <td className="td font-mono text-xs">{entry.action}</td>
                  <td className="td text-xs">
                    {entry.entity_type}
                    {entry.entity_id ? ` #${entry.entity_id}` : ""}
                  </td>
                  <td className="td text-xs">{entry.status_code ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
