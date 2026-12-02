import { NavLink } from "react-router-dom";

const tabs = [
  { suffix: "", label: "Overview & findings" },
  { suffix: "/compliance", label: "Compliance" },
  { suffix: "/reports", label: "Report" },
  { suffix: "/audit", label: "Audit trail" },
];

export default function ApplicationTabs({ applicationId }: { applicationId: number }) {
  return (
    <div className="mb-5 flex flex-wrap gap-1 border-b border-line">
      {tabs.map((tab) => (
        <NavLink
          key={tab.suffix}
          end={tab.suffix === ""}
          to={`/applications/${applicationId}${tab.suffix}`}
          className={({ isActive }) =>
            `-mb-px border-b-2 px-3 py-2 text-sm ${
              isActive
                ? "border-ink font-medium text-ink"
                : "border-transparent text-muted hover:text-ink"
            }`
          }
        >
          {tab.label}
        </NavLink>
      ))}
    </div>
  );
}
