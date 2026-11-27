"""Central configuration. Every value comes from environment variables (or a local .env file)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Supabase -----------------------------------------------------------
    # Use the *Session pooler* connection string (IPv4 compatible, works on Railway).
    database_url: str
    supabase_url: str                      # https://<project-ref>.supabase.co
    supabase_service_key: str              # service_role / secret key (server-side only!)
    supabase_bucket: str = "documents"

    # --- Gemini -------------------------------------------------------------
    gemini_api_key: str
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_chat_model: str = "gemini-3.5-flash-lite"

    # --- RAG tuning ---------------------------------------------------------
    chunk_size: int = 1000        # characters per chunk
    chunk_overlap: int = 150      # characters shared between neighbouring chunks
    top_k: int = 5                # chunks sent to the LLM
    min_score: float = 0.15       # cosine similarity below this is treated as "no match"
    max_upload_mb: int = 20

    # --- CORS ---------------------------------------------------------------
    # Comma separated list of allowed browser origins, e.g. "https://my-app.vercel.app"
    frontend_origins: str = "http://localhost:3000"
    # Optional regex, handy for Vercel preview URLs: ^https://.*\.vercel\.app$
    frontend_origin_regex: str | None = None

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
