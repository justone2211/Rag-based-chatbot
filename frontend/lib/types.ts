export type DocStatus = "processing" | "ready" | "failed";

export interface DocumentItem {
  id: string;
  filename: string;
  size_bytes: number;
  page_count: number;
  chunk_count: number;
  status: DocStatus;
  error: string | null;
  created_at: string;
}

export interface Source {
  index: number;
  document_id: string;
  filename: string;
  page: number;
  snippet: string;
  score: number;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  isError?: boolean;
}
