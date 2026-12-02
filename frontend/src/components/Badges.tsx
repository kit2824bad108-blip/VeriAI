import type { ApplicationStatus, FindingSource, Severity } from "../types";

const statusStyles: Record<string, string> = {
  DRAFT: "bg-slate-100 text-slate-700 border-slate-200",
  SUBMITTED: "bg-blue-50 text-blue-700 border-blue-200",
  PROCESSING: "bg-amber-50 text-amber-800 border-amber-200",
  NEEDS_REVIEW: "bg-orange-50 text-orange-800 border-orange-200",
  APPROVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  REJECTED: "bg-red-50 text-red-700 border-red-200",
};

export function StatusBadge({ status }: { status: ApplicationStatus | string }) {
  return (
    <span
      className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${
        statusStyles[status] ?? "bg-slate-100 text-slate-700 border-slate-200"
      }`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}

const severityStyles: Record<Severity, string> = {
  CRITICAL: "bg-red-50 text-red-700 border-red-200",
  WARNING: "bg-amber-50 text-amber-800 border-amber-200",
  INFO: "bg-sky-50 text-sky-700 border-sky-200",
};

export function SeverityBadge({ severity }: { severity: Severity | string }) {
  const key = severity as Severity;
  return (
    <span
      className={`inline-flex rounded border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${
        severityStyles[key] ?? "bg-slate-100 text-slate-700 border-slate-200"
      }`}
    >
      {severity}
    </span>
  );
}

const sourceCopy: Record<FindingSource, { label: string; style: string; title: string }> = {
  RULE: {
    label: "RULE",
    style: "bg-indigo-50 text-indigo-700 border-indigo-200",
    title: "Deterministic rule from a versioned rule file",
  },
  MODEL: {
    label: "MODEL",
    style: "bg-purple-50 text-purple-700 border-purple-200",
    title: "Statistical or heuristic model output — not a verified fact",
  },
  OCR: {
    label: "OCR",
    style: "bg-teal-50 text-teal-700 border-teal-200",
    title: "Derived from document extraction, so limited by OCR quality",
  },
};

export function SourceBadge({ source }: { source: FindingSource | string }) {
  const copy = sourceCopy[source as FindingSource];
  if (!copy) return <span>{source}</span>;
  return (
    <span
      title={copy.title}
      className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] font-bold tracking-wider ${copy.style}`}
    >
      {copy.label}
    </span>
  );
}
