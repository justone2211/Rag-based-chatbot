from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app import llm


def _make_embed_response(count, dimensions=llm.EMBEDDING_DIMENSIONS):
    """Create a fake Gemini batchEmbedContents JSON response."""
    return {
        "embeddings": [
            {"values": [3.0] + [0.0] * (dimensions - 1)}
            for _ in range(count)
        ]
    }


def _make_generate_response(text="  Gemini response  "):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def _fake_client(post_side_effect):
    client = MagicMock()
    client.post = post_side_effect
    return client


def _patch_gemini(monkeypatch, post_fn):
    monkeypatch.setattr(
        llm,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_api_key="test-key",
            gemini_embedding_model="test-embedding-model",
            gemini_chat_model="test-chat-model",
        ),
    )
    monkeypatch.setattr(llm, "_http_client", lambda: _fake_client(post_fn))


def test_embeddings_use_matching_retrieval_task_and_normalize(monkeypatch):
    calls = []

    def fake_post(url, **kwargs):
        calls.append({"url": url, "json": kwargs.get("json")})
        count = len(kwargs["json"]["requests"])
        resp = MagicMock()
        resp.json.return_value = _make_embed_response(count)
        return resp

    _patch_gemini(monkeypatch, fake_post)

    document_vector = llm.embed_texts(["document text"])[0]
    query_vector = llm.embed_query("search text")

    assert calls[0]["json"]["requests"][0]["taskType"] == "RETRIEVAL_DOCUMENT"
    assert calls[1]["json"]["requests"][0]["taskType"] == "RETRIEVAL_QUERY"
    assert calls[0]["json"]["requests"][0]["outputDimensionality"] == 768
    assert len(document_vector) == len(query_vector) == 768
    assert document_vector[0] == query_vector[0] == 1.0


def test_embeddings_reject_unexpected_dimension(monkeypatch):
    def fake_post(url, **kwargs):
        resp = MagicMock()
        resp.json.return_value = {"embeddings": [{"values": [1.0, 0.0]}]}
        return resp

    _patch_gemini(monkeypatch, fake_post)

    with pytest.raises(ValueError, match="Expected 768-dimensional embeddings"):
        llm.embed_texts(["document text"])


def test_generation_maps_assistant_history_to_gemini_model_role(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(kwargs.get("json", {}))
        resp = MagicMock()
        resp.json.return_value = _make_generate_response()
        return resp

    _patch_gemini(monkeypatch, fake_post)

    answer = llm._generate(
        "System instruction",
        [{"role": "user", "content": "Question"}, {"role": "assistant", "content": "Reply"}],
        temperature=0.2,
    )

    assert answer == "Gemini response"
    assert [item["role"] for item in captured["contents"]] == ["user", "model"]
    assert captured["systemInstruction"]["parts"][0]["text"] == "System instruction"
