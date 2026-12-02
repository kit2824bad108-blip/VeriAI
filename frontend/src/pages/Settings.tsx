import { useAuth } from "../context/AuthContext";
import { Notice } from "../components/Feedback";

export default function Settings() {
  const { user } = useAuth();

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Settings</h1>
        <p className="text-sm text-muted">Account details and product limits.</p>
      </div>

      <div className="card">
        <h2 className="mb-3 text-sm font-semibold">Account</h2>
        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div>
            <dt className="text-xs uppercase tracking-wide text-muted">Name</dt>
            <dd>{user?.full_name}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-muted">Email</dt>
            <dd>{user?.email}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-muted">Role</dt>
            <dd>{user?.role}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-muted">Institution</dt>
            <dd>{user?.institution?.name ?? "—"}</dd>
          </div>
        </dl>
      </div>

      <div className="card space-y-3">
        <h2 className="text-sm font-semibold">What this system does and does not do</h2>
        <Notice>
          VeriAI performs preliminary validation: OCR, classification, field extraction,
          cross-document checks, duplicate and anomaly signals, and configurable rule checks. Every
          finding carries page-level evidence and a source label.
        </Notice>
        <Notice tone="warn">
          It is decision support only. It is not integrated with AICTE or any regulator, compliance
          thresholds in the rule files are placeholders pending authorized norms, QR codes are never
          treated as proof of authenticity, and digital-signature verification is reported as absent
          or unverified rather than asserted.
        </Notice>
      </div>

      <div className="card">
        <h2 className="mb-2 text-sm font-semibold">Processing</h2>
        <p className="text-sm text-muted">
          All processing runs locally on CPU with open-source models (PyMuPDF, RapidOCR, OpenCV,
          scikit-learn). No document leaves the deployment and no cloud OCR or LLM is called.
        </p>
      </div>
    </div>
  );
}
