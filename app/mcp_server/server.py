"""MCP server: exposes the agency's data and knowledge base to any MCP client.

Tools (5)  -> same database-backed tools the chat agent uses (app/agent/tools.py)
Resource   -> probashi://pipeline/summary
Prompt     -> weekly_agency_report

Transports: stdio (`python -m app.mcp_server`) and Streamable HTTP at /mcp (mounted in app/main.py).
"""

import json

from mcp.server.mcpserver import MCPServer

from app.agent.tools import ToolContext, run_tool
from app.core.database import SessionLocal
from app.integrations.embeddings import get_embedding_client

mcp = MCPServer(
    "probashi-docs",
    instructions=(
        "Tools for a Bangladeshi overseas-recruitment agency: worker document checklists, "
        "expiring documents, pipeline stats and a requirements knowledge base."
    ),
)


async def _call(name: str, arguments: dict):
    async with SessionLocal() as session:
        ctx = ToolContext(session=session, embeddings=get_embedding_client())
        return await run_tool(name, arguments, ctx)


@mcp.tool()
async def get_expiring_documents(days: int = 30) -> dict:
    """List worker documents that are expired or expire within `days` days."""
    return await _call("get_expiring_documents", {"days": days})


@mcp.tool()
async def get_worker_checklist(worker: str) -> dict:
    """Get a worker's document checklist and next step. `worker` is a name, passport number or id."""
    return await _call("get_worker_checklist", {"worker": worker})


@mcp.tool()
async def search_workers(
    query: str | None = None,
    country: str | None = None,
    district: str | None = None,
    stage: str | None = None,
    limit: int = 10,
) -> dict:
    """Search workers by text, destination country, district or pipeline stage."""
    args = {"query": query, "country": country, "district": district, "stage": stage, "limit": limit}
    return await _call("search_workers", {k: v for k, v in args.items() if v is not None})


@mcp.tool()
async def get_pipeline_summary() -> dict:
    """Counts of workers per stage and documents per status."""
    return await _call("get_pipeline_summary", {})


@mcp.tool()
async def search_knowledge(query: str) -> dict:
    """Semantic search over the requirements/process knowledge base. found=false means nothing relevant."""
    return await _call("search_knowledge", {"query": query})


@mcp.resource("probashi://pipeline/summary", mime_type="application/json")
async def pipeline_summary_resource() -> str:
    """Live snapshot of the recruitment pipeline (JSON)."""
    return json.dumps(await _call("get_pipeline_summary", {}), indent=2)


@mcp.prompt()
def weekly_agency_report(days: int = 7) -> str:
    """Ask the model to write a weekly status report using this server's tools."""
    return (
        f"Write a short weekly status report for the agency owner. First call get_pipeline_summary, "
        f"then get_expiring_documents with days={days}. Report: (1) how many workers are at each stage, "
        f"(2) documents already expired or expiring within {days} days, grouped by worker, "
        f"(3) the three most urgent actions. Use only data returned by the tools."
    )
