import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ErrorBanner, Loading, Notice } from "../components/Feedback";
import { documentsApi, apiErrorMessage } from "../services/api";
import type { DocumentDetail, Verification } from "../types";

export default function DocumentAnalysis() {
  const { id, documentId } = useParams();
  const applicationId = Number(id);
  const docId = Number(documentId);
  const [document, setDocument] = useState<DocumentDetail | null>(null);
  const [verification, setVerification] = useState<Verification | null>(null);
  const [pageUrl, setPageUrl] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setError("");
    try {
      const detail = await documentsApi.get(docId);
      setDocument(detail);
      const [verificationResult, url] = await Promise.all([
        documentsApi.verification(docId).catch(() => null),
        documentsApi.pageBlob(docId, 1).catch(() => null),
      ]);
      setVerification(verificationResult);
      setPageUrl(url);
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  }, [docId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    return () => {
      if (pageUrl) URL.revokeObjectURL(pageUrl);
    };
  }, [pageUrl]);

  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!document) return <Loading />;

  return (
    <div className="space-y-5">
      <div>
        <Link className="text-sm text-muted underline" to={`/applications/${applicationId}`}>
          ← Application #{applicationId}
        </Link>
        <h1 className="mt-2 text-xl font-semibold">{document.original_filename}</h1>
        <p className="text-sm text-muted">
          {document.category.replace(/_/g, " ")} · {document.status.toLowerCase()}
          {document.detected_category
            ? ` · classifier: ${document.detected_category.replace(/_/g, " ")}`
            : ""}
        </p>
      </div>

      <div className="grid grid-cols-5 gap-5">
        <div className="col-span-2 space-y-3">
          <div className="card">
            <h2 className="mb-2 text-sm font-semibold">Page 1</h2>
            {pageUrl ? (
              <img src={pageUrl} alt="Document page 1" className="w-full rounded border border-line" />
            ) : (
              <div className="h-32 animate-pulse rounded bg-slate-100" />
            )}
            <a
              className="mt-3 inline-block text-sm underline"
              href="#"
              onClick={async (event) => {
                event.preventDefault();
                const url = await documentsApi.fileUrl(docId);
                const anchor = window.document.createElement("a");
                anchor.href = url;
                anchor.download = document.original_filename;
                anchor.click();
                URL.revokeObjectURL(url);
              }}
            >
              Download original
            </a>
          </div>

          <div className="card">
            <h2 className="mb-2 text-sm font-semibold">Processing</h2>
            <dl className="space-y-1 text-xs">
              <div className="flex justify-between"><dt className="text-muted">Job</dt><dd>{document.job?.status ?? "—"}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Text layer</dt><dd>{document.has_text_layer ? "yes" : "no (OCR)"}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">OCR confidence</dt><dd>{document.ocr_confidence?.toFixed(3) ?? "—"}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Pages</dt><dd>{document.page_count ?? "—"}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Duration</dt><dd>{document.job?.duration_ms ? `${document.job.duration_ms} ms` : "—"}</dd></div>
            </dl>
            <button
              className="btn-secondary mt-3 w-full"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await documentsApi.reprocess(docId);
                  await load();
                } catch (err) {
                  setError(apiErrorMessage(err));
                } finally {
                  setBusy(false);
                }
              }}
            >
              {busy ? "Re-processing…" : "Re-run extraction"}
            </button>
          </div>

          {verification ? (
            <div className="card space-y-2">
              <h2 className="text-sm font-semibold">Verification signals</h2>
              <p className="text-xs text-muted">{verification.qr_notice}</p>
              <p className="text-xs text-muted">{verification.signature_notice}</p>
              <div className="text-[11px] text-muted">
                QR payloads: {verification.qr_payloads.length ? verification.qr_payloads.join(", ") : "none"}
              </div>
            </div>
          ) : null}
        </div>

        <div className="col-span-3 space-y-3">
          <div className="card">
            <h2 className="mb-2 text-sm font-semibold">Extracted fields</h2>
            <p className="mb-3 text-xs text-muted">
              Every value carries the page and bounding box it came from
              (extraction schema v{document.extracted_fields[0]?.extraction_version ?? "1.0.0"}).
            </p>
            {document.extracted_fields.length === 0 ? (
              <Notice tone="warn">No fields were extracted from this document.</Notice>
            ) : (
              <table className="w-full">
                <thead>
                  <tr>
                    <th className="th">Field</th>
                    <th className="th">Value</th>
                    <th className="th">Page</th>
                    <th className="th">Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {document.extracted_fields.map((field) => (
                    <tr key={field.id}>
                      <td className="td font-mono text-xs">{field.field_name}</td>
                      <td className="td">{field.value}</td>
                      <td className="td">{field.page}</td>
                      <td className="td text-xs">{field.confidence.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className="card">
            <h2 className="mb-2 text-sm font-semibold">Raw metadata</h2>
            <pre className="max-h-56 overflow-auto rounded bg-paper p-3 text-[11px]">
              {JSON.stringify(document.pdf_metadata ?? {}, null, 2)}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}
