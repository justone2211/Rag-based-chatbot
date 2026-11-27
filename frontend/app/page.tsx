"use client";

import { useCallback, useEffect, useState } from "react";
import ChatPanel from "@/components/ChatPanel";
import DocumentPanel from "@/components/DocumentPanel";
import { askQuestion, deleteDocument, getDocumentUrl, listDocuments, uploadDocument } from "@/lib/api";
import type { ChatMessage, DocumentItem, Source } from "@/lib/types";

const errText = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");

export default function Home() {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [uploading, setUploading] = useState(false);
  const [asking, setAsking] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setDocs(await listDocuments());
    } catch (e) {
      setNotice(errText(e));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Poll while any document is still being indexed in the background.
  const hasPending = docs.some((d) => d.status === "processing");
  useEffect(() => {
    if (!hasPending) return;
    const t = setInterval(refresh, 2500);
    return () => clearInterval(t);
  }, [hasPending, refresh]);

  const readyDocs = docs.filter((d) => d.status === "ready");

  async function handleUpload(files: File[]) {
    setNotice(null);
    setUploading(true);
    const problems: string[] = [];
    for (const f of files) {
      if (!f.name.toLowerCase().endsWith(".pdf")) {
        problems.push(`${f.name}: only PDF files are supported`);
        continue;
      }
      try {
        await uploadDocument(f);
      } catch (e) {
        problems.push(`${f.name}: ${errText(e)}`);
      }
    }
    setUploading(false);
    if (problems.length) setNotice(problems.join(" | "));
    await refresh();
  }

  async function handleDelete(doc: DocumentItem) {
    if (!window.confirm(`Delete "${doc.filename}" and its indexed content?`)) return;
    try {
      await deleteDocument(doc.id);
      setSelected((s) => s.filter((id) => id !== doc.id));
    } catch (e) {
      setNotice(errText(e));
    }
    await refresh();
  }

  async function handleAsk(question: string) {
    const history = messages.slice(-6).map(({ role, content }) => ({ role, content }));
    const scope = selected.filter((id) => readyDocs.some((d) => d.id === id));
    setMessages((m) => [...m, { role: "user", content: question }]);
    setAsking(true);
    try {
      const res = await askQuestion({ question, history, document_ids: scope.length ? scope : undefined });
      setMessages((m) => [...m, { role: "assistant", content: res.answer, sources: res.sources }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: errText(e), isError: true }]);
    } finally {
      setAsking(false);
    }
  }

  async function openSource(s: Source) {
    // Open the tab synchronously so popup blockers allow it, then point it at the signed URL.
    const tab = window.open("", "_blank");
    try {
      const { url } = await getDocumentUrl(s.document_id);
      const target = `${url}#page=${s.page}`;
      if (tab) tab.location.href = target;
      else window.location.href = target;
    } catch (e) {
      tab?.close();
      setNotice(errText(e));
    }
  }

  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  const scopeLabel = selected.length ? `Searching ${selected.length} selected document${selected.length > 1 ? "s" : ""}` : "Searching all ready documents";

  return (
    <div className="shell">
      <DocumentPanel docs={docs} selected={selected} uploading={uploading} onUpload={handleUpload} onToggle={toggle} onDelete={handleDelete} />
      <div className="chat-wrap">
        {notice && (
          <div className="notice" role="alert">
            <span>{notice}</span>
            <button className="icon-btn" onClick={() => setNotice(null)} aria-label="Dismiss">×</button>
          </div>
        )}
        <ChatPanel messages={messages} asking={asking} canAsk={readyDocs.length > 0} scopeLabel={scopeLabel} onAsk={handleAsk} onOpenSource={openSource} />
      </div>
    </div>
  );
}
