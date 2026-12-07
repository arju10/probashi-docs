"""Database-backed tools shared by the chat agent AND the MCP server.

Each tool is a thin wrapper that calls the real services (which call the repositories),
so there is a single source of truth for business logic.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.integrations.embeddings import EmbeddingClient
from app.integrations.llm import ToolDefinition
from app.modules.dashboard.services import DashboardService
from app.modules.documents.repositories import DocumentRepository
from app.modules.documents.services import DocumentService
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.services import KnowledgeService
from app.modules.workers.models import Stage
from app.modules.workers.repositories import WorkerRepository
from app.modules.workers.services import WorkerService


@dataclass
class ToolContext:
    session: AsyncSession
    embeddings: EmbeddingClient

    @property
    def documents(self) -> DocumentService:
        return DocumentService(DocumentRepository(self.session), WorkerRepository(self.session))

    @property
    def workers(self) -> WorkerService:
        return WorkerService(WorkerRepository(self.session), DocumentRepository(self.session))

    @property
    def knowledge(self) -> KnowledgeService:
        return KnowledgeService(KnowledgeRepository(self.session), self.embeddings)

    @property
    def dashboard(self) -> DashboardService:
        return DashboardService(WorkerRepository(self.session), DocumentRepository(self.session))


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    handler: Callable[[ToolContext, dict], Awaitable[Any]]

    def definition(self) -> ToolDefinition:
        return ToolDefinition(self.name, self.description, self.input_schema)


# ---------------------------------------------------------------- handlers


async def _get_expiring_documents(ctx: ToolContext, args: dict) -> Any:
    days = int(args.get("days", 30))
    days = max(0, min(days, 365))
    items = await ctx.documents.expiring(days)
    return {
        "within_days": days,
        "count": len(items),
        "documents": [i.model_dump(mode="json") for i in items[:25]],
        "note": "days_left is negative when the document has already expired.",
    }


async def _resolve_worker(ctx: ToolContext, reference: str):
    """Find a worker by numeric id, passport number, or (part of) a name."""
    reference = reference.strip()
    repo = ctx.workers.workers
    if reference.isdigit():
        worker = await repo.get(int(reference))
        if worker:
            return [worker]
    by_passport = await repo.get_by_passport(reference)
    if by_passport:
        return [by_passport]
    return await repo.find_by_name(reference)


async def _get_worker_checklist(ctx: ToolContext, args: dict) -> Any:
    reference = str(args.get("worker", "")).strip()
    if not reference:
        return {"error": "Provide the worker's name, passport number or id."}
    matches = await _resolve_worker(ctx, reference)
    if not matches:
        return {"found": False, "message": f"No worker matches '{reference}'."}
    if len(matches) > 1:
        return {
            "found": False,
            "message": "Several workers match; ask which one is meant.",
            "candidates": [
                {"id": w.id, "name": w.full_name, "passport_no": w.passport_no, "country": w.destination_country}
                for w in matches
            ],
        }
    checklist = await ctx.documents.checklist(matches[0].id)
    return {"found": True, **checklist.model_dump(mode="json")}


async def _search_workers(ctx: ToolContext, args: dict) -> Any:
    stage = args.get("stage")
    if stage and stage not in {s.value for s in Stage}:
        return {"error": f"Unknown stage '{stage}'. Valid: {', '.join(s.value for s in Stage)}."}
    result = await ctx.workers.list(
        q=args.get("query"),
        country=args.get("country"),
        stage=Stage(stage) if stage else None,
        district=args.get("district"),
        limit=min(int(args.get("limit", 10)), 25),
        offset=0,
    )
    return {
        "total_matching": result.total,
        "workers": [
            {
                "id": w.id,
                "name": w.full_name,
                "country": w.destination_country,
                "job_title": w.job_title,
                "district": w.district,
                "stage": w.stage.value,
            }
            for w in result.items
        ],
    }


async def _get_pipeline_summary(ctx: ToolContext, args: dict) -> Any:
    return (await ctx.dashboard.summary()).model_dump(mode="json")


async def _search_knowledge(ctx: ToolContext, args: dict) -> Any:
    query = str(args.get("query", "")).strip()
    if len(query) < 3:
        return {"error": "Provide a longer search query."}
    result = await ctx.knowledge.search(query)
    payload = result.model_dump(mode="json")
    if not result.found:
        payload["note"] = "Nothing relevant is in the knowledge base. Tell the user you could not find it."
    return payload


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool(
            name="get_expiring_documents",
            description=(
                "List worker documents (passport, medical, police clearance, visa, etc.) that are "
                "expired or will expire within N days, with the worker's name and country. "
                "Use for questions about deadlines, renewals and what needs attention soon."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "Look-ahead window in days (default 30)."}
                },
            },
            handler=_get_expiring_documents,
        ),
        Tool(
            name="get_worker_checklist",
            description=(
                "Get one worker's document checklist: which documents are verified, missing, rejected, "
                "pending or expired, plus the next step. Identify the worker by name, passport number or id."
            ),
            input_schema={
                "type": "object",
                "properties": {"worker": {"type": "string", "description": "Name, passport number or id."}},
                "required": ["worker"],
            },
            handler=_get_worker_checklist,
        ),
        Tool(
            name="search_workers",
            description=(
                "Search workers by free text, destination country, district or pipeline stage "
                "(registered, documents, medical, training, bmet, visa, flight, deployed)."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Name, passport or phone fragment."},
                    "country": {"type": "string"},
                    "district": {"type": "string"},
                    "stage": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
            handler=_search_workers,
        ),
        Tool(
            name="get_pipeline_summary",
            description="Agency-wide counts: workers per stage, documents per status, and documents expiring in 30 days.",
            input_schema={"type": "object", "properties": {}},
            handler=_get_pipeline_summary,
        ),
        Tool(
            name="search_knowledge",
            description=(
                "Search the agency knowledge base (document requirements, process notes, country guides) "
                "for general how-to / requirement questions. Returns relevant passages or found=false."
            ),
            input_schema={
                "type": "object",
                "properties": {"query": {"type": "string", "description": "What to look up."}},
                "required": ["query"],
            },
            handler=_search_knowledge,
        ),
    ]
}


async def run_tool(name: str, arguments: dict, ctx: ToolContext) -> Any:
    tool = TOOLS.get(name)
    if not tool:
        return {"error": f"Unknown tool '{name}'."}
    try:
        return await tool.handler(ctx, arguments or {})
    except AppError as exc:
        return {"error": exc.message}
    except (ValueError, TypeError):
        return {"error": "Invalid tool arguments."}
