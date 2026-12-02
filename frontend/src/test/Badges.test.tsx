import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SeverityBadge, SourceBadge, StatusBadge } from "../components/Badges";

describe("badges", () => {
  it("renders an application status in human-readable form", () => {
    render(<StatusBadge status="NEEDS_REVIEW" />);
    expect(screen.getByText("NEEDS REVIEW")).toBeInTheDocument();
  });

  it("keeps AI sources visually distinct from rules", () => {
    render(
      <div>
        <SourceBadge source="RULE" />
        <SourceBadge source="MODEL" />
        <SourceBadge source="OCR" />
      </div>,
    );
    const rule = screen.getByText("RULE");
    const model = screen.getByText("MODEL");
    expect(rule.className).not.toEqual(model.className);
    expect(model.getAttribute("title")).toMatch(/not a verified fact/i);
  });

  it("renders severity labels", () => {
    render(<SeverityBadge severity="CRITICAL" />);
    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
  });
});
