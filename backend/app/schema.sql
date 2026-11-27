-- Idempotent schema. Applied automatically on backend start-up, and safe to run by hand
-- in the Supabase SQL editor as well.

create extension if not exists vector;

create table if not exists documents (
    id           uuid primary key default gen_random_uuid(),
    filename     text        not null,
    storage_path text        not null,
    size_bytes   bigint      not null default 0,
    page_count   int         not null default 0,
    chunk_count  int         not null default 0,
    status       text        not null default 'processing'
                 check (status in ('processing', 'ready', 'failed')),
    error        text,
    created_at   timestamptz not null default now()
);

create table if not exists chunks (
    id           bigserial primary key,
    document_id  uuid        not null references documents(id) on delete cascade,
    page_number  int         not null,
    chunk_index  int         not null,
    content      text        not null,
    embedding    vector(768) not null
);

create index if not exists chunks_document_id_idx on chunks (document_id);
create index if not exists chunks_embedding_idx
    on chunks using hnsw (embedding vector_cosine_ops);

-- The backend talks to Postgres directly (owner role, bypasses RLS). Enabling RLS with no
-- policies means nobody can read these tables through Supabase's public REST API.
alter table documents enable row level security;
alter table chunks    enable row level security;
