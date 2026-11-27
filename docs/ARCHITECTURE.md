# Architecture

## 1. System overview

```
┌──────────────────────┐   HTTPS (JSON / multipart)    ┌───────────────────────────┐
│  Browser             │ ────────────────────────────▶ │  FastAPI  (Railway)       │
│  Next.js app         │ ◀──────────────────────────── │  /api/documents, /api/chat│
│  (served by Vercel)  │      CORS-allowed origin      │  Gemini API inference     │
└──────────────────────┘                               └─────────────┬─────────────┘
                                                                     │
                          Postgres (Session pooler, TLS)             │
                                         ┌───────────────────────────▼──────────┐
                                         │ Supabase                             │
                                         │  - PostgreSQL + pgvector             │
                                         │      documents, chunks(embedding)    │
                                         │  - Storage (private bucket)          │
                                         │      original PDFs                   │
                                         └──────────────────────────────────────┘

The backend sends embedding and generation requests to the Gemini API. The Gemini API key remains server-side.
```

| Layer | Technology | Responsibility |
|---|---|---|
| UI | Next.js 14 (App Router), React, TypeScript | Upload, document list, chat, source links |
| API | FastAPI (Python 3.12) | Validation, ingestion pipeline, retrieval, LLM orchestration |
| Vector DB | Supabase Postgres + pgvector (HNSW, cosine) | Chunk text + 768-d embeddings + page numbers |
| File store | Supabase Storage (private bucket) | Original PDFs, served through short-lived signed URLs |
| Models | `gemini-embedding-001` + `gemini-3.5-flash-lite` | Gemini embeddings, query rewriting, and answer generation |

The browser never talks to Supabase or Gemini directly. `GEMINI_API_KEY` is used only by the backend.
Document chunks and chat prompts are sent to Gemini for inference; use the service according to your data
privacy requirements and Google's API terms.

## 2. Ingestion flow (upload a PDF)

```
POST /api/documents  (multipart)
  1. validate: size <= 20 MB, file starts with "%PDF"
  2. upload original to Supabase Storage        documents/<uuid>/<filename>
  3. INSERT documents row, status = 'processing'
  4. return 202 + the row immediately            <- UI shows "Indexing…"
  5. background task:
       a. pypdf: extract text page by page        (page numbers are kept)
       b. chunk each page: ~1000 chars, 150 overlap, break on paragraph/sentence
       c. embed all chunks (Gemini, batches of 64)
       d. in ONE transaction: INSERT chunks + UPDATE documents SET status='ready'
       on any error: status='failed', error=<message>
UI polls GET /api/documents every 2.5 s until nothing is 'processing'.
```

Why chunk *per page*: every chunk belongs to exactly one page, so a citation's page number is
always exact. The cost is that a passage spanning a page break is split; the overlap is only applied
inside a page.

## 3. Question flow

```
POST /api/chat { question, history[], document_ids? }
  1. condense_question   - rewrite follow-ups ("and its cost?") into a standalone query (1 Gemini call,
                           skipped when there is no history)
  2. embed_query         - Gemini embedding of that query
  3. vector search       - ORDER BY embedding <=> query LIMIT 5   (optionally filtered by document_ids)
  4. drop hits with cosine similarity < 0.15 ; if none are left -> "couldn't find anything" (no LLM call)
  5. build prompt        - numbered excerpts: [1] (file.pdf, page 3) text …
  6. generate_answer     - LLM must answer ONLY from the excerpts and cite [n]
  7. parse [n] markers   - return only the sources that were really cited
-> { answer, sources: [{index, filename, page, snippet, score, document_id}] }
```

Hallucination controls: strict system prompt, low temperature, similarity floor, answer-or-refuse
behaviour, and citations that the UI renders next to the answer.

## 4. Data model

```sql
documents(id uuid PK, filename, storage_path, size_bytes, page_count, chunk_count,
          status 'processing'|'ready'|'failed', error, created_at)

chunks(id bigserial PK, document_id -> documents ON DELETE CASCADE,
       page_number int, chunk_index int, content text, embedding vector(768))

INDEX chunks_embedding_idx USING hnsw (embedding vector_cosine_ops)
INDEX chunks_document_id_idx (document_id)
```

On startup, existing `vector(384)` or `vector(1536)` chunks are dropped and document records are marked
failed; upload the original PDFs again to rebuild their 768-dimensional embeddings.

Row Level Security is enabled on both tables with no policies, so the public Supabase REST API cannot
read them; only the backend (Postgres owner role) can.

## 5. REST API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness probe (Railway health check) |
| GET | `/api/documents` | List documents with status |
| POST | `/api/documents` | Upload a PDF (`multipart/form-data`, field `file`) -> 202 |
| GET | `/api/documents/{id}/url` | Signed URL to open the original PDF |
| DELETE | `/api/documents/{id}` | Delete row, chunks (cascade) and stored file |
| POST | `/api/chat` | Ask a question; returns answer + sources |

Interactive docs: `<backend-url>/docs` (Swagger UI).

## 6. Deployment topology

```
GitHub repo (monorepo)
 ├─ /backend  ──auto-deploy──▶ Railway service   (Dockerfile, health check /health)
 └─ /frontend ──auto-deploy──▶ Vercel project    (Next.js preset)

Vercel env : NEXT_PUBLIC_API_URL = https://<service>.up.railway.app
Railway env: FRONTEND_ORIGINS    = https://<project>.vercel.app   (CORS allow-list)
             DATABASE_URL, SUPABASE_URL, SUPABASE_SERVICE_KEY
```

## 7. Design decisions and trade-offs

* **Background indexing inside the API process** (FastAPI `BackgroundTasks`) keeps the stack to the
  required components. Trade-off: a restart interrupts indexing; start-up marks such rows `failed` so
  the UI never hangs. For heavy load, move this to a queue (Celery/RQ/Redis).
* **Direct Postgres connection (psycopg + pgvector)** instead of the Supabase client for DB work: real
  SQL, one round-trip for the similarity query, easy to explain and test.
* **Session pooler connection string**: Supabase's direct host is IPv6-only and Railway is IPv4-only, so
  the pooler is required. `prepare_threshold=None` keeps it compatible with pgbouncer too.
* **HNSW + cosine**: no training step, good recall, fine for thousands of chunks.
* **Managed Gemini inference** avoids downloading and running large model weights on Railway, but requests
  incur Gemini API usage and send document excerpts and prompts to Google.
* **No auth**: the brief asks for upload + Q&A. All documents are shared. To add users: Supabase Auth,
  `owner_id` columns, and a JWT check in a FastAPI dependency.
* **No OCR**: image-only PDFs yield no text and are reported as failed with a clear message.

## 8. Possible extensions

Streaming answers (SSE), hybrid BM25 + vector search, re-ranking, per-user ownership, OCR for scans,
a queue for ingestion, evaluation set with precision@k.
