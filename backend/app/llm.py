"""Gemini REST API inference for embeddings, query rewriting, and answers."""
import logging
import math
from functools import lru_cache

import httpx

from .config import get_settings

log = logging.getLogger(__name__)
EMBEDDING_DIMENSIONS = 768
EMBEDDING_BATCH_SIZE = 64
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
TIMEOUT = 120

SYSTEM_PROMPT = """You are a helpful assistant that answers questions using the provided context excerpts from the user's PDF documents.

Rules:
1. If the user's message is NOT a question about the documents (e.g. greetings like "hello", "hi", or casual chat), reply with exactly: No Relevant Information Available
2. If the excerpts are on a completely different topic from the question, reply with exactly: No Relevant Information Available
3. Otherwise, answer the question based on what the excerpts say. Summarize, describe, or explain the content as needed. Do not use outside knowledge.
4. Cite excerpts with their numbers in square brackets, e.g. [1] or [2][3], directly after each claim.
5. Be concise and direct."""


@lru_cache
def _http_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT)


def _api_url(model: str, method: str) -> str:
    return f"{GEMINI_API_BASE}/models/{model}:{method}?key={get_settings().gemini_api_key}"


def _normalize(values: list[float]) -> list[float]:
    if len(values) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Expected {EMBEDDING_DIMENSIONS}-dimensional embeddings, "
            f"received {len(values)} dimensions"
        )
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Gemini returned a non-finite embedding")
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0:
        raise ValueError("Gemini returned a zero-length embedding")
    return [v / norm for v in values]


def _embed_texts(texts: list[str], task_type: str, batch_size: int) -> list[list[float]]:
    settings = get_settings()
    out: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        requests = [
            {
                "model": f"models/{settings.gemini_embedding_model}",
                "content": {"parts": [{"text": t}]},
                "taskType": task_type,
                "outputDimensionality": EMBEDDING_DIMENSIONS,
            }
            for t in batch
        ]
        resp = _http_client().post(
            _api_url(settings.gemini_embedding_model, "batchEmbedContents"),
            json={"requests": requests},
        )
        resp.raise_for_status()
        embeddings = resp.json().get("embeddings", [])
        if len(embeddings) != len(batch):
            raise ValueError("Gemini returned an unexpected number of embeddings")
        for emb in embeddings:
            values = emb.get("values")
            if values is None:
                raise ValueError("Gemini returned an embedding without values")
            out.append(_normalize(values))
    return out


def embed_texts(texts: list[str], batch_size: int = EMBEDDING_BATCH_SIZE) -> list[list[float]]:
    """Create normalized Gemini document embeddings in batches."""
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    return _embed_texts(texts, "RETRIEVAL_DOCUMENT", batch_size)


def embed_query(text: str) -> list[float]:
    """Create a normalized Gemini query embedding."""
    return _embed_texts([text], "RETRIEVAL_QUERY", 1)[0]


def _generate(
    system_instruction: str,
    messages: list[dict[str, str]],
    temperature: float,
) -> str:
    settings = get_settings()
    contents = [
        {
            "role": "model" if message["role"] == "assistant" else "user",
            "parts": [{"text": message["content"]}],
        }
        for message in messages
    ]
    resp = _http_client().post(
        _api_url(settings.gemini_chat_model, "generateContent"),
        json={
            "contents": contents,
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": 256,
            },
        },
    )
    resp.raise_for_status()
    data = resp.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini returned an empty response")
    text = "".join(
        part.get("text", "") for part in candidates[0].get("content", {}).get("parts", [])
    )
    text = text.strip()
    if not text:
        raise RuntimeError("Gemini returned an empty response")
    return text


def condense_question(history: list[dict], question: str) -> str:
    """Turn a follow-up like 'what about its cost?' into a standalone search query."""
    if not history:
        return question
    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in history[-6:])
    try:
        return _generate(
            "Rewrite the user's latest message as a single standalone search query, "
            "using the conversation for context. Return only the query.",
            [
                {
                    "role": "user",
                    "content": f"Conversation:\n{transcript}\n\nLatest message: {question}",
                }
            ],
            temperature=0,
        ) or question
    except Exception:
        log.exception("condense_question failed; using the original question")
        return question


def generate_answer(question: str, contexts: list[dict], history: list[dict]) -> str:
    blocks = [
        f"[{c['index']}] (document: {c['filename']}, page {c['page']})\n{c['content']}" for c in contexts
    ]
    user_msg = "Context excerpts:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"
    messages = [
        {"role": m["role"], "content": m["content"]}
        for m in history[-6:]
    ]
    messages.append({"role": "user", "content": user_msg})
    return _generate(SYSTEM_PROMPT, messages, temperature=0.2)
