from types import SimpleNamespace
from uuid import uuid4

from app.routes import chat as chat_route
from app.schemas import ChatRequest


def _patch_chat(monkeypatch, hits, answer):
    def condense_question(history, question):
        assert isinstance(history, list)
        return question

    def embed_query(question):
        assert question
        return [0.0] * 768

    def search(embedding, top_k, document_ids):
        assert len(embedding) == 768
        assert top_k == 5
        assert document_ids is None
        return hits

    def generate_answer(question, contexts, history):
        assert question
        assert isinstance(contexts, list)
        assert isinstance(history, list)
        return answer

    monkeypatch.setattr(
        chat_route,
        "get_settings",
        lambda: SimpleNamespace(top_k=5, min_score=0.15),
    )
    monkeypatch.setattr(chat_route.llm, "condense_question", condense_question)
    monkeypatch.setattr(chat_route.llm, "embed_query", embed_query)
    monkeypatch.setattr(chat_route.retrieval, "search", search)
    monkeypatch.setattr(chat_route.llm, "generate_answer", generate_answer)


def test_no_retrieved_chunks_returns_exact_fallback_without_sources(monkeypatch):
    _patch_chat(monkeypatch, [], answer="")

    response = chat_route.chat(ChatRequest(question="Question not in these PDFs"))

    assert response.answer == "No Relevant Information Available"
    assert response.sources == []


def test_model_fallback_returns_no_sources_even_when_chunks_were_retrieved(monkeypatch):
    hits = [
        {
            "score": 0.8,
            "document_id": uuid4(),
            "filename": "document.pdf",
            "page": 1,
            "content": "Retrieved passage that does not answer the question.",
        }
    ]
    _patch_chat(monkeypatch, hits, answer="No Relevant Information Available")

    response = chat_route.chat(ChatRequest(question="Question unrelated to the passage"))

    assert response.answer == "No Relevant Information Available"
    assert response.sources == []
