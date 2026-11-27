from types import SimpleNamespace

import pytest

from app import llm


class FakeModels:
    def __init__(self):
        self.embedding_calls = []
        self.generation_call = None

    def embed_content(self, **kwargs):
        self.embedding_calls.append(kwargs)
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=[3.0] + [0.0] * (llm.EMBEDDING_DIMENSIONS - 1))
                for _ in kwargs["contents"]
            ]
        )

    def generate_content(self, **kwargs):
        self.generation_call = kwargs
        return SimpleNamespace(text="  Gemini response  ")


def _patch_gemini(monkeypatch, models):
    monkeypatch.setattr(
        llm,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_embedding_model="test-embedding-model",
            gemini_chat_model="test-chat-model",
        ),
    )
    monkeypatch.setattr(llm, "_gemini_client", lambda: SimpleNamespace(models=models))


def test_embeddings_use_matching_retrieval_task_and_normalize(monkeypatch):
    models = FakeModels()
    _patch_gemini(monkeypatch, models)

    document_vector = llm.embed_texts(["document text"])[0]
    query_vector = llm.embed_query("search text")

    assert models.embedding_calls[0]["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert models.embedding_calls[1]["config"].task_type == "RETRIEVAL_QUERY"
    assert models.embedding_calls[0]["config"].output_dimensionality == 768
    assert len(document_vector) == len(query_vector) == 768
    assert document_vector[0] == query_vector[0] == 1.0


def test_embeddings_reject_unexpected_dimension(monkeypatch):
    models = FakeModels()

    def wrong_dimension(**kwargs):
        assert kwargs["contents"] == ["document text"]
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0, 0.0])])

    models.embed_content = wrong_dimension
    _patch_gemini(monkeypatch, models)

    with pytest.raises(ValueError, match="Expected 768-dimensional embeddings"):
        llm.embed_texts(["document text"])


def test_generation_maps_assistant_history_to_gemini_model_role(monkeypatch):
    models = FakeModels()
    _patch_gemini(monkeypatch, models)

    answer = llm._generate(
        "System instruction",
        [{"role": "user", "content": "Question"}, {"role": "assistant", "content": "Reply"}],
        temperature=0.2,
    )

    assert answer == "Gemini response"
    assert [item["role"] for item in models.generation_call["contents"]] == ["user", "model"]
    assert models.generation_call["config"].system_instruction == "System instruction"
