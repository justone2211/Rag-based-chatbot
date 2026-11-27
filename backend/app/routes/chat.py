import re

from fastapi import APIRouter

from .. import llm, retrieval
from ..config import get_settings
from ..schemas import ChatRequest, ChatResponse, Source

router = APIRouter(prefix="/api", tags=["chat"])

NO_ANSWER = "No Relevant Information Available"
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    s = get_settings()
    history = [m.model_dump() for m in req.history]

    # 1. make follow-up questions searchable, 2. embed, 3. vector search
    search_query = llm.condense_question(history, req.question)
    hits = retrieval.search(llm.embed_query(search_query), s.top_k, req.document_ids or None)
    hits = [h for h in hits if h["score"] >= s.min_score]
    if not hits:
        return ChatResponse(answer=NO_ANSWER, sources=[])

    # 4. number the excerpts so the model can cite them as [1], [2] ...
    contexts = [{**h, "index": i} for i, h in enumerate(hits, start=1)]
    answer = llm.generate_answer(req.question, contexts, history)
    if answer.strip() == NO_ANSWER:
        return ChatResponse(answer=NO_ANSWER, sources=[])

    # 5. return only the sources the model actually cited (fallback: everything retrieved)
    cited = {int(n) for grp in CITATION.findall(answer) for n in re.split(r"\s*,\s*", grp)}
    used = [c for c in contexts if c["index"] in cited] or contexts
    sources = [
        Source(
            index=c["index"],
            document_id=c["document_id"],
            filename=c["filename"],
            page=c["page"],
            snippet=c["content"][:400],
            score=round(float(c["score"]), 4),
        )
        for c in used
    ]
    return ChatResponse(answer=answer, sources=sources)
