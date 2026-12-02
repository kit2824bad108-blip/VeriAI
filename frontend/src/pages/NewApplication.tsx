import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ErrorBanner, Notice } from "../components/Feedback";
import { apiErrorMessage, applicationsApi } from "../services/api";

const TYPES = ["EXTENSION_OF_APPROVAL", "NEW_APPROVAL", "RENEWAL"];

export default function NewApplication() {
  const navigate = useNavigate();
  const [applicationType, setApplicationType] = useState(TYPES[0]);
  const [academicYear, setAcademicYear] = useState("2026-27");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const application = await applicationsApi.create({
        application_type: applicationType,
        academic_year: academicYear,
        notes: notes || undefined,
      });
      navigate(`/applications/${application.id}`);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-2xl space-y-4">
      <div>
        <Link className="text-sm text-muted underline" to="/applications">← Applications</Link>
        <h1 className="mt-2 text-xl font-semibold">New application</h1>
        <p className="text-sm text-muted">
          Create a draft, then upload the supporting document pack. Preliminary checks run on
          uploaded documents; the application stays a draft until you submit it.
        </p>
      </div>
      <form className="card space-y-4" onSubmit={onSubmit}>
        {error ? <ErrorBanner message={error} /> : null}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="label" htmlFor="type">Application type</label>
            <select id="type" className="input" value={applicationType} onChange={(event) => setApplicationType(event.target.value)}>
              {TYPES.map((type) => (
                <option key={type} value={type}>{type.replace(/_/g, " ")}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="year">Academic year</label>
            <input id="year" className="input" value={academicYear} onChange={(event) => setAcademicYear(event.target.value)} required minLength={4} maxLength={16} />
          </div>
        </div>
        <div>
          <label className="label" htmlFor="notes">Internal notes (optional)</label>
          <textarea id="notes" className="input min-h-[90px]" value={notes} onChange={(event) => setNotes(event.target.value)} maxLength={4000} />
        </div>
        <Notice>
          Applications are modeled on AICTE Extension-of-Approval workflows for demonstration. This
          product has no official AICTE integration.
        </Notice>
        <div className="flex gap-2">
          <button className="btn-primary" type="submit" disabled={busy}>
            {busy ? "Creating…" : "Create draft"}
          </button>
          <Link className="btn-secondary" to="/applications">Cancel</Link>
        </div>
      </form>
    </div>
  );
}
