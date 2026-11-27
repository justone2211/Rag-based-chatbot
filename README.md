# RAG Document Chatbot

Upload PDFs, let them be indexed, then ask questions. Answers are generated **only from your documents**
and cite the **document name and page number**. Click a citation to open the original PDF at that page.

| | |
|---|---|
| Frontend | Next.js 14 / React / TypeScript -> **Vercel** |
| Backend | Python 3.12 / FastAPI -> **Railway** |
| Database | **Supabase** PostgreSQL + **pgvector** |
| File storage | **Supabase Storage** (private bucket) |
| Models | Gemini `gemini-embedding-001` embeddings + `gemini-3.5-flash-lite` chat |
| Source control | Git + GitHub (monorepo) |

Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

```
rag-doc-chatbot/
├── backend/                 FastAPI service  (deploy root on Railway)
│   ├── app/
│   │   ├── main.py          app, CORS, start-up (schema + bucket)
│   │   ├── config.py        env-based settings
│   │   ├── db.py            connection pool + schema bootstrap
│   │   ├── schema.sql       tables, pgvector extension, HNSW index
│   │   ├── storage.py       Supabase Storage (upload / signed URL / delete)
│   │   ├── ingest.py        PDF -> pages -> chunks -> embeddings -> DB
│   │   ├── retrieval.py     pgvector similarity search
│   │   ├── llm.py           Gemini embeddings + chat + query rewriting
│   │   ├── schemas.py       request / response models
│   │   └── routes/          documents.py, chat.py
│   ├── tests/               chunking unit tests
│   ├── requirements.txt
│   ├── Dockerfile  railway.json  .env.example
└── frontend/                Next.js app      (deploy root on Vercel)
    ├── app/                 layout, page, global styles
    ├── components/          DocumentPanel, ChatPanel
    ├── lib/                 api client + types
    └── .env.example
```

---

## Part 1 - Accounts and keys (10 min)

1. **Supabase** -> New project. Pick a region near you and **save the database password**
   (if it contains `@ : / ? #`, URL-encode it inside the connection string, e.g. `@` -> `%40`).
2. Collect three values:
   * **Project URL** - Project Settings -> API -> *Project URL* -> `SUPABASE_URL`
   * **Service key** - Project Settings -> API keys -> `service_role` (legacy) or the new *secret* key -> `SUPABASE_SERVICE_KEY`.
     Server-side only. Never put it in the frontend or commit it.
   * **Connection string** - click **Connect** (top bar) -> *Session pooler* -> copy it -> `DATABASE_URL`
     (`postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`).
     Do **not** use the "Direct connection": it is IPv6-only and fails on Railway.
3. Create a Gemini API key in Google AI Studio and set it as `GEMINI_API_KEY` in the backend environment.
   Keep this key on the backend; never add it to the frontend or commit it.

You do **not** need to create tables or the bucket manually: the backend creates the `vector` extension,
tables, HNSW index and the private `documents` bucket on first start. (Optional: you can run
`backend/app/schema.sql` in the Supabase SQL editor yourself.)

## Part 2 - Run locally

```bash
# 1. backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then fill in the values from Part 1
python -m uvicorn app.main:app --reload --port 8000
# -> http://localhost:8000/docs  (Swagger UI),  http://localhost:8000/health

# 2. frontend (new terminal)
cd frontend
npm install
cp .env.example .env.local                             # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
# -> http://localhost:3000
```

Run the unit tests: `pip install -r requirements-dev.txt && pytest` (inside `backend/`).

Try it: upload a PDF, wait for "N pages" to replace "Indexing…", ask a question, click **Open page N**.

## Part 3 - Push to GitHub

```bash
cd rag-doc-chatbot
git init && git add . && git commit -m "RAG document chatbot"
git branch -M main
git remote add origin https://github.com/<you>/rag-doc-chatbot.git
git push -u origin main
```
`.gitignore` already excludes `.env`, `.env.local`, `node_modules` and `.venv`. Check that no secret is committed.

## Part 4 - Deploy the backend on Railway

1. railway.com -> **New Project** -> **Deploy from GitHub repo** -> select the repo.
2. Open the service -> **Settings**:
   * **Root Directory**: `/backend`
   * Builder: Railway detects the `Dockerfile` automatically.
   * *(Optional)* **Config-as-code path**: `/backend/railway.json` (absolute from repo root) - adds the `/health` check and restart policy.
     Without it, set **Healthcheck Path** to `/health` by hand.
3. **Variables** tab -> add:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Session-pooler string from Part 1 |
   | `SUPABASE_URL` | `https://<ref>.supabase.co` |
   | `SUPABASE_SERVICE_KEY` | service / secret key |
   | `GEMINI_API_KEY` | Gemini API key from Google AI Studio |
   | `GEMINI_CHAT_MODEL` | `gemini-3.5-flash-lite` (optional override) |
   | `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` (optional override) |
   | `FRONTEND_ORIGINS` | `http://localhost:3000` for now (you will change this in Part 6) |

4. **Settings -> Networking -> Generate Domain**. You get `https://<service>.up.railway.app`.
5. Verify: open `https://<service>.up.railway.app/health` -> `{"status":"ok"}` and `/docs`.
   Logs should show `Database schema is ready` and `Startup complete`.

## Part 5 - Deploy the frontend on Vercel

1. vercel.com -> **Add New -> Project** -> import the same GitHub repo.
2. **Root Directory**: `frontend`. Framework preset: Next.js (auto-detected).
3. **Environment Variables**: `NEXT_PUBLIC_API_URL` = `https://<service>.up.railway.app` (no trailing slash, must be `https`).
4. **Deploy**. You get `https://<project>.vercel.app`.

## Part 6 - Connect frontend and backend

Two settings link the two services, one in each direction:

```
 Vercel  NEXT_PUBLIC_API_URL = https://<service>.up.railway.app     "where is the API?"  (frontend -> backend)
 Railway FRONTEND_ORIGINS    = https://<project>.vercel.app         "who may call me?"   (CORS, backend side)
```

1. In **Railway -> Variables** set `FRONTEND_ORIGINS=https://<project>.vercel.app` (exact origin: scheme + host,
   no path, no trailing slash; several origins can be comma-separated). Railway redeploys automatically.
2. To also allow Vercel preview deployments add `FRONTEND_ORIGIN_REGEX=^https://.*\.vercel\.app$`.
3. If you ever change `NEXT_PUBLIC_API_URL`, **redeploy** the Vercel project: `NEXT_PUBLIC_*` values are baked in at build time.
4. Open the Vercel URL, upload a PDF, ask a question. In DevTools -> Network you will see
   `POST https://<service>.up.railway.app/api/chat` returning 200.

How a request travels: browser (Vercel page) -> `fetch(NEXT_PUBLIC_API_URL + "/api/...")` -> Railway FastAPI
-> Gemini API and Supabase Postgres / Storage -> JSON back. Uploaded document chunks and chat prompts are sent
to Gemini for embedding and generation. CORS is the browser's permission check; the backend answers the
preflight `OPTIONS` request only for origins in `FRONTEND_ORIGINS`.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| UI banner "Cannot reach the API" | Wrong `NEXT_PUBLIC_API_URL`, backend down, or CORS. Check `/health`, then DevTools console for a CORS error; fix `FRONTEND_ORIGINS`. |
| CORS error in console | `FRONTEND_ORIGINS` must equal the page origin exactly (`https`, no trailing `/`). |
| Mixed-content error | `NEXT_PUBLIC_API_URL` uses `http://` while the page is `https://`. Use the Railway `https` URL. |
| Railway log: `Network is unreachable` / timeout to `db.<ref>.supabase.co` | You used the direct (IPv6) connection string. Switch to the **Session pooler** string. |
| `password authentication failed` | Wrong password, or special characters not URL-encoded; username must be `postgres.<project-ref>` for the pooler. |
| `extension "vector" is not available` | Enable it in Supabase -> Database -> Extensions -> `vector`, redeploy. |
| Upload returns 502 | Storage call failed: check `SUPABASE_URL` and the service key. |
| Document status `failed: No extractable text` | The PDF is scanned images; OCR is not supported. |
| Document stuck / `Interrupted by a server restart` | Railway restarted during indexing; upload again. |
| Answers say nothing was found | Question unrelated to the documents, or lower `MIN_SCORE`. |
| Gemini API request fails | Check `GEMINI_API_KEY`, model access, API quotas, and Google AI Studio billing settings. |

## Configuration reference (backend)

`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, and `GEMINI_API_KEY` are required. Optional:
`SUPABASE_BUCKET` (documents), `GEMINI_EMBEDDING_MODEL` (gemini-embedding-001),
`GEMINI_CHAT_MODEL` (gemini-3.5-flash-lite),
`CHUNK_SIZE` (1000), `CHUNK_OVERLAP` (150), `TOP_K` (5), `MIN_SCORE` (0.15), `MAX_UPLOAD_MB` (20),
`FRONTEND_ORIGINS`, `FRONTEND_ORIGIN_REGEX`.

> The embedding column is `vector(768)`. On startup, the backend migrates existing 384- or 1536-dimensional
> chunks by dropping the incompatible vectors and marking their documents as failed. Re-upload those PDFs to
> rebuild their embeddings. Original PDFs in Supabase Storage and document records are not deleted.
