"""Gemini API inference for embeddings, query rewriting, and answers."""
import logging
from functools import lru_cache

import numpy as np

from .config import get_settings

log = logging.getLogger(__name__)
EMBEDDING_DIMENSIONS = 768
EMBEDDING_BATCH_SIZE = 64

SYSTEM_PROMPT = """You are a careful assistant that answers questions about the user's uploaded PDF documents.
Rules:
- First check whether the excerpts are directly relevant to the question and contain information that answers it.
- If the excerpts are irrelevant or do not contain the answer, reply with exactly:
No Relevant Information Available
  Do not add punctuation, citations, explanations, or any other text to that reply.
- Otherwise, use ONLY the numbered context excerpts. Do not use outside knowledge.
- Cite the excerpts you rely on with their numbers in square brackets, e.g. [1] or [2][3], directly after the claim.
- Be concise and direct."""


@lru_cache
def _gemini_client():
    from google import genai

    return genai.Client(api_key=get_settings().gemini_api_key)


def _embed_texts(texts: list[str], task_type: str, batch_size: int) -> list[list[float]]:
    from google.genai import types

    out: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        response = _gemini_client().models.embed_content(
            model=get_settings().gemini_embedding_model,
            contents=batch,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIMENSIONS,
            ),
        )
        embeddings = response.embeddings
        if embeddings is None or len(embeddings) != len(batch):
            raise ValueError("Gemini returned an unexpected number of embeddings")

        vectors = []
        for embedding in embeddings:
            if embedding.values is None:
                raise ValueError("Gemini returned an embedding without values")
            vector = np.asarray(embedding.values, dtype=np.float32)
            if vector.ndim != 1 or vector.shape[0] != EMBEDDING_DIMENSIONS:
                raise ValueError(
                    f"Expected {EMBEDDING_DIMENSIONS}-dimensional embeddings, "
                    f"received shape {vector.shape}"
                )
            if not np.isfinite(vector).all():
                raise ValueError("Gemini returned a non-finite embedding")
            norm = np.linalg.norm(vector)
            if norm == 0:
                raise ValueError("Gemini returned a zero-length embedding")
            vectors.append((vector / norm).tolist())
        out.extend(vectors)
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
    from google.genai import types

    contents = [
        {
            "role": "model" if message["role"] == "assistant" else "user",
            "parts": [{"text": message["content"]}],
        }
        for message in messages
    ]
    response = _gemini_client().models.generate_content(
        model=get_settings().gemini_chat_model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=256,
        ),
    )
    if not response.text or not response.text.strip():
        raise RuntimeError("Gemini returned an empty response")
    return response.text.strip()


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
    except Exception:  # never fail the request because of query rewriting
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
