import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { StatusBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, Loading, Notice } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";
import { apiErrorMessage, applicationsApi } from "../services/api";
import type { Application } from "../types";

const STATUS_ORDER = ["DRAFT", "SUBMITTED", "PROCESSING", "NEEDS_REVIEW", "APPROVED", "REJECTED"];

export default function Dashboard() {
  const { user } = useAuth();
  const [applications, setApplications] = useState<Application[] | null>(null);
  const [error, setError] = useState("");

  function load() {
    setError("");
    applicationsApi
      .list({ page_size: 100 })
      .then((page) => setApplications(page.items))
      .catch((err) => setError(apiErrorMessage(err)));
  }

  useEffect(load, []);

  if (error) return <ErrorBanner message={error} onRetry={load} />;
  if (!applications) return <Loading label="Loading applications…" />;

  const byStatus = STATUS_ORDER.map((status) => ({
    status: status.replace("_", " "),
    count: applications.filter((application) => application.status === status).length,
  }));
  const totals = applications.reduce(
    (accumulator, application) => ({
      CRITICAL: accumulator.CRITICAL + application.severity_counts.CRITICAL,
      WARNING: accumulator.WARNING + application.severity_counts.WARNING,
      INFO: accumulator.INFO + application.severity_counts.INFO,
    }),
    { CRITICAL: 0, WARNING: 0, INFO: 0 },
  );
  const needsReview = applications.filter((application) => application.status === "NEEDS_REVIEW");

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold">Dashboard</h1>
          <p className="text-sm text-muted">
            {user?.role === "INSTITUTION"
              ? "Your institution's applications and preliminary check results."
              : "Applications across institutions, with automated preliminary checks."}
          </p>
        </div>
        {user?.role !== "OFFICER" ? (
          <Link className="btn-primary" to="/applications/new">
            New application
          </Link>
        ) : null}
      </div>

      <div className="grid grid-cols-4 gap-4">
        {[
          { label: "Applications", value: applications.length },
          { label: "Critical findings", value: totals.CRITICAL },
          { label: "Warnings", value: totals.WARNING },
          { label: "Awaiting officer", value: needsReview.length },
        ].map((item) => (
          <div className="card" key={item.label}>
            <div className="text-xs uppercase tracking-wide text-muted">{item.label}</div>
            <div className="mt-1 text-2xl font-semibold">{item.value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-6">
        <div className="card">
          <h2 className="mb-4 text-sm font-semibold">Applications by status</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={byStatus}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                <XAxis dataKey="status" tick={{ fontSize: 10 }} interval={0} angle={-15} height={40} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#0f172a" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <h2 className="mb-3 text-sm font-semibold">Recent applications</h2>
          {applications.length === 0 ? (
            <EmptyState title="No applications yet" hint="Create an application to upload documents." />
          ) : (
            <ul className="divide-y divide-line">
              {applications.slice(0, 5).map((application) => (
                <li key={application.id} className="flex items-center justify-between py-2">
                  <div>
                    <Link className="text-sm font-medium underline" to={`/applications/${application.id}`}>
                      #{application.id} · {application.academic_year}
                    </Link>
                    <div className="text-xs text-muted">
                      {application.institution_name} · {application.document_count} document(s)
                    </div>
                  </div>
                  <StatusBadge status={application.status} />
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {needsReview.length ? (
        <Notice tone="warn">
          {needsReview.length} application(s) have critical findings and await an officer decision.
          Automated checks never approve or reject an application.
        </Notice>
      ) : null}
    </div>
  );
}
