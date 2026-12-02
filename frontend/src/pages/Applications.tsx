import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { StatusBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, Loading } from "../components/Feedback";
import Pagination from "../components/Pagination";
import { useAuth } from "../context/AuthContext";
import { apiErrorMessage, applicationsApi } from "../services/api";
import type { Application } from "../types";

const STATUSES = ["", "DRAFT", "SUBMITTED", "PROCESSING", "NEEDS_REVIEW", "APPROVED", "REJECTED"];

export default function Applications() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [items, setItems] = useState<Application[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
    applicationsApi
      .list({ page, page_size: 10, status: status || undefined, q: query || undefined })
      .then((data) => {
        setItems(data.items);
        setTotal(data.total);
      })
      .catch((err) => setError(apiErrorMessage(err)));
  }, [page, status, query]);

  return (
    <div className="space-y-4">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold">Applications</h1>
          <p className="text-sm text-muted">
            Offset-paginated application list. Institution accounts see only their own applications.
          </p>
        </div>
        {user?.role !== "OFFICER" ? (
          <Link className="btn-primary" to="/applications/new">New application</Link>
        ) : null}
      </div>

      <div className="card flex flex-wrap items-end gap-3">
        <div>
          <label className="label" htmlFor="status">Status</label>
          <select
            id="status"
            className="input"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
              if (event.target.value) setParams({ status: event.target.value });
              else setParams({});
            }}
          >
            {STATUSES.map((value) => (
              <option key={value} value={value}>
                {value ? value.replace("_", " ") : "All statuses"}
              </option>
            ))}
          </select>
        </div>
        <div className="min-w-[220px] flex-1">
          <label className="label" htmlFor="q">Academic year contains</label>
          <input
            id="q"
            className="input"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setPage(1);
            }}
            placeholder="e.g. 2026"
          />
        </div>
      </div>

      {error ? <ErrorBanner message={error} /> : null}
      {!items ? (
        <Loading />
      ) : items.length === 0 ? (
        <EmptyState title="No applications match" hint="Adjust the filters or create a new application." />
      ) : (
        <div className="overflow-hidden rounded-lg border border-line bg-white">
          <table className="w-full">
            <thead>
              <tr>
                <th className="th">#</th>
                <th className="th">Institution</th>
                <th className="th">Type</th>
                <th className="th">Year</th>
                <th className="th">Documents</th>
                <th className="th">Findings</th>
                <th className="th">Status</th>
              </tr>
            </thead>
            <tbody>
              {items.map((application) => (
                <tr key={application.id} className="hover:bg-paper">
                  <td className="td">
                    <Link className="font-medium underline" to={`/applications/${application.id}`}>
                      {application.id}
                    </Link>
                  </td>
                  <td className="td">{application.institution_name}</td>
                  <td className="td text-xs">{application.application_type.replace(/_/g, " ")}</td>
                  <td className="td">{application.academic_year}</td>
                  <td className="td">{application.document_count}</td>
                  <td className="td text-xs">
                    <span className="text-red-700">{application.severity_counts.CRITICAL} critical</span>
                    {" · "}
                    <span className="text-amber-700">{application.severity_counts.WARNING} warn</span>
                  </td>
                  <td className="td"><StatusBadge status={application.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pagination page={page} pageSize={10} total={total} onChange={setPage} />
    </div>
  );
}
