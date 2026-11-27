import type { ChatMessage, DocumentItem, Source } from "./types";

// Read at build time by Next.js. Set it in .env.local (dev) or Vercel env vars (prod).
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new Error(`Cannot reach the API at ${API_URL}. Check NEXT_PUBLIC_API_URL and the backend's CORS settings.`);
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* body was not JSON */
    }
    throw new Error(detail);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const listDocuments = () => request<DocumentItem[]>("/api/documents");

export function uploadDocument(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<DocumentItem>("/api/documents", { method: "POST", body: form });
}

export const deleteDocument = (id: string) => request<void>(`/api/documents/${id}`, { method: "DELETE" });

export const getDocumentUrl = (id: string) => request<{ url: string }>(`/api/documents/${id}/url`);

export function askQuestion(params: {
  question: string;
  history: Pick<ChatMessage, "role" | "content">[];
  document_ids?: string[];
}) {
  return request<{ answer: string; sources: Source[] }>("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}
