import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Pagination from "../components/Pagination";

describe("pagination", () => {
  it("shows the visible range and moves between pages", () => {
    const onChange = vi.fn();
    render(<Pagination page={2} pageSize={10} total={45} onChange={onChange} />);
    expect(screen.getByText(/Showing 11–20 of 45/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onChange).toHaveBeenCalledWith(3);
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    expect(onChange).toHaveBeenCalledWith(1);
  });

  it("disables boundaries", () => {
    render(<Pagination page={1} pageSize={10} total={5} onChange={() => undefined} />);
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });
});
