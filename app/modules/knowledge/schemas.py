from pydantic import BaseModel


class KnowledgeHit(BaseModel):
    source: str
    title: str
    content: str
    score: float


class KnowledgeSearchResult(BaseModel):
    query: str
    found: bool  # False when nothing scored above the relevance threshold
    hits: list[KnowledgeHit]
