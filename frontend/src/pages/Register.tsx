import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ErrorBanner } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";
import { apiErrorMessage } from "../services/api";

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    institution_name: "",
    institution_code: "",
    city: "",
    state: "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function update(key: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await register({
        ...form,
        institution_code: form.institution_code || undefined,
        city: form.city || undefined,
        state: form.state || undefined,
      });
      navigate("/", { replace: true });
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto mt-16 max-w-lg px-6">
      <h1 className="text-xl font-semibold">Register an institution account</h1>
      <p className="mt-1 text-sm text-muted">
        This creates an INSTITUTION account bound to the institution you name. Regulatory roles
        cannot be self-assigned.
      </p>
      <form className="mt-6 space-y-4" onSubmit={onSubmit}>
        {error ? <ErrorBanner message={error} /> : null}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="label" htmlFor="full_name">Your name</label>
            <input id="full_name" className="input" value={form.full_name} onChange={(e) => update("full_name", e.target.value)} required minLength={2} />
          </div>
          <div>
            <label className="label" htmlFor="email">Work email</label>
            <input id="email" className="input" type="email" value={form.email} onChange={(e) => update("email", e.target.value)} required />
          </div>
        </div>
        <div>
          <label className="label" htmlFor="password">Password (min 8 characters)</label>
          <input id="password" className="input" type="password" value={form.password} onChange={(e) => update("password", e.target.value)} required minLength={8} />
        </div>
        <div>
          <label className="label" htmlFor="institution_name">Institution name</label>
          <input id="institution_name" className="input" value={form.institution_name} onChange={(e) => update("institution_name", e.target.value)} required />
        </div>
        <div className="grid grid-cols-3 gap-4">
          <div>
            <label className="label" htmlFor="institution_code">Code</label>
            <input id="institution_code" className="input" value={form.institution_code} onChange={(e) => update("institution_code", e.target.value)} placeholder="auto" />
          </div>
          <div>
            <label className="label" htmlFor="city">City</label>
            <input id="city" className="input" value={form.city} onChange={(e) => update("city", e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="state">State</label>
            <input id="state" className="input" value={form.state} onChange={(e) => update("state", e.target.value)} />
          </div>
        </div>
        <button className="btn-primary w-full" type="submit" disabled={busy}>
          {busy ? "Creating account…" : "Create account"}
        </button>
      </form>
      <p className="mt-4 text-sm text-muted">
        Already registered? <Link className="underline" to="/login">Sign in</Link>.
      </p>
    </div>
  );
}
