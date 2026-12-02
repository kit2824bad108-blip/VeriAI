import { useEffect, useState } from "react";
import { documentsApi } from "../services/api";
import type { Evidence } from "../types";
import { SourceBadge } from "./Badges";

function EvidencePage({ evidence }: { evidence: Evidence }) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let revoked: string | null = null;
    let cancelled = false;
    if (evidence.document_id && evidence.page > 0) {
      documentsApi
        .pageBlob(evidence.document_id, evidence.page)
        .then((objectUrl) => {
          if (cancelled) {
            URL.revokeObjectURL(objectUrl);
            return;
          }
          revoked = objectUrl;
          setUrl(objectUrl);
        })
        .catch(() => setFailed(true));
    }
    return () => {
      cancelled = true;
      if (revoked) URL.revokeObjectURL(revoked);
    };
  }, [evidence.document_id, evidence.page]);

  if (!evidence.document_id || evidence.page <= 0) {
    return (
      <div className="rounded border border-dashed border-line px-3 py-4 text-xs text-muted">
        Application-level evidence: this finding is about the document set, not a page location.
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {url ? (
        <div className="relative overflow-hidden rounded border border-line bg-white">
          <img src={url} alt={`Document ${evidence.document_id} page ${evidence.page}`} className="block w-full" />
          {evidence.bbox ? (
            <div
              className="absolute border-2 border-red-500 bg-red-500/10"
              style={{
                left: `${evidence.bbox.x0 * 100}%`,
                top: `${evidence.bbox.y0 * 100}%`,
                width: `${Math.max(0.5, (evidence.bbox.x1 - evidence.bbox.x0) * 100)}%`,
                height: `${Math.max(0.5, (evidence.bbox.y1 - evidence.bbox.y0) * 100)}%`,
              }}
              title="Highlighted region the finding refers to"
            />
          ) : null}
        </div>
      ) : failed ? (
        <div className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          Page preview could not be rendered.
        </div>
      ) : (
        <div className="h-24 animate-pulse rounded bg-slate-100" />
      )}
      <p className="text-xs text-muted">
        Document {evidence.document_id} · page {evidence.page}
        {evidence.bbox
          ? ` · bbox (${evidence.bbox.x0.toFixed(2)}, ${evidence.bbox.y0.toFixed(2)})–(${evidence.bbox.x1.toFixed(2)}, ${evidence.bbox.y1.toFixed(2)})`
          : ""}
        {evidence.confidence !== null ? ` · confidence ${evidence.confidence.toFixed(2)}` : ""}
      </p>
    </div>
  );
}

export default function EvidenceViewer({
  evidence,
  onClose,
}: {
  evidence: Evidence[];
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-ink/40 p-4" role="dialog" aria-modal="true">
      <div className="mt-8 w-full max-w-3xl rounded-lg bg-white p-5 shadow-xl">
        <div className="mb-4 flex items-start justify-between">
          <div>
            <h2 className="text-base font-semibold">Evidence</h2>
            <p className="text-xs text-muted">
              Every finding points at the page and region it came from. Bounding boxes are
              normalized to the page, so the highlight stays aligned at any render size.
            </p>
          </div>
          <button className="btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>
        <div className="space-y-5">
          {evidence.map((item) => (
            <div key={item.id} className="space-y-2">
              <div className="flex items-center gap-2 text-xs">
                <SourceBadge source={item.source} />
                <span className="font-mono text-[11px] text-muted">{item.locator ?? "evidence"}</span>
              </div>
              <blockquote className="rounded border-l-2 border-line bg-paper px-3 py-2 font-mono text-xs">
                {item.extracted_text}
              </blockquote>
              <EvidencePage evidence={item} />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
