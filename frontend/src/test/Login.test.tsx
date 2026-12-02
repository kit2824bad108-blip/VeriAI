import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const login = vi.fn();
const me = vi.fn();

vi.mock("../services/api", () => ({
  apiErrorMessage: (error: unknown) => (error instanceof Error ? error.message : "Request failed"),
  tokens: {
    access: () => null,
    refresh: () => null,
    set: vi.fn(),
    clear: vi.fn(),
  },
  authApi: {
    login: (...args: unknown[]) => login(...args),
    me: () => me(),
    register: vi.fn(),
  },
}));

import Login from "../pages/Login";
import { AuthProvider } from "../context/AuthContext";

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={["/login"]}>
      <AuthProvider>
        <Login />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("login page", () => {
  beforeEach(() => {
    login.mockReset();
    me.mockReset();
  });

  it("submits credentials through the API client", async () => {
    login.mockResolvedValue({ access_token: "a", refresh_token: "r" });
    me.mockResolvedValue({
      id: 1,
      email: "registrar@alpha.edu",
      full_name: "Registrar",
      role: "INSTITUTION",
      institution_id: 1,
      institution: { id: 1, name: "Alpha", code: "A" },
      is_active: true,
      created_at: new Date().toISOString(),
    });
    const user = userEvent.setup();
    renderLogin();
    await user.type(screen.getByLabelText("Email"), "registrar@alpha.edu");
    await user.type(screen.getByLabelText("Password"), "CorrectHorse1");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(login).toHaveBeenCalledWith("registrar@alpha.edu", "CorrectHorse1"));
  });

  it("shows the API error message when sign-in fails", async () => {
    login.mockRejectedValue(new Error("Invalid email or password"));
    const user = userEvent.setup();
    renderLogin();
    await user.type(screen.getByLabelText("Email"), "registrar@alpha.edu");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password");
  });
});
