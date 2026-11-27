"use client";

import { useRef, useState } from "react";
import type { DocumentItem } from "@/lib/types";

interface Props {
  docs: DocumentItem[];
  selected: string[];
  uploading: boolean;
  onUpload: (files: File[]) => void;
  onToggle: (id: string) => void;
  onDelete: (doc: DocumentItem) => void;
}

const formatSize = (b: number) => (b > 1_000_000 ? `${(b / 1_000_000).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1000))} KB`);

export default function DocumentPanel({ docs, selected, uploading, onUpload, onToggle, onDelete }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const pick = (list: FileList | null) => {
    if (list && list.length) onUpload(Array.from(list));
    if (inputRef.current) inputRef.current.value = "";
  };

  return (
    <aside className="library">
      <h1 className="brand">Ask your PDFs</h1>
      <p className="muted">Answers come only from the documents below and point to the page they came from.</p>

      <div
        className={`dropzone${dragging ? " is-dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pick(e.dataTransfer.files);
        }}
      >
        <input ref={inputRef} id="file" type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => pick(e.target.files)} />
        <label htmlFor="file" className="dropzone-label">
          {uploading ? "Uploading…" : "Drop PDFs here or choose files"}
        </label>
        <span className="muted small">PDF only, up to 20 MB each</span>
      </div>

      <div className="library-head">
        <h2>Documents</h2>
        {docs.length > 0 && (
          <span className="muted small">{selected.length ? `${selected.length} selected` : "Searching all"}</span>
        )}
      </div>

      {docs.length === 0 ? (
        <p className="muted">No documents yet. Upload a PDF to start asking questions.</p>
      ) : (
        <ul className="doc-list">
          {docs.map((d) => (
            <li key={d.id} className={`doc doc-${d.status}`}>
              <label className="doc-main">
                <input
                  type="checkbox"
                  checked={selected.includes(d.id)}
                  disabled={d.status !== "ready"}
                  onChange={() => onToggle(d.id)}
                  aria-label={`Limit questions to ${d.filename}`}
                />
                <span className="doc-text">
                  <span className="doc-name" title={d.filename}>{d.filename}</span>
                  <span className="doc-meta">
                    {d.status === "processing" && "Indexing…"}
                    {d.status === "ready" && `${d.page_count} pages · ${formatSize(d.size_bytes)}`}
                    {d.status === "failed" && (d.error ?? "Processing failed")}
                  </span>
                </span>
              </label>
              <button className="icon-btn" onClick={() => onDelete(d)} aria-label={`Delete ${d.filename}`} title="Delete">
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
