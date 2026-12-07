from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from app.core.config import get_settings
from app.core.database import engine
from app.core.error_handlers import register_error_handlers
from app.mcp_server.http import MCPGateway
from app.modules.auth.controllers import router as auth_router
from app.modules.chat.controllers import router as chat_router
from app.modules.dashboard.controllers import router as dashboard_router
from app.modules.documents.controllers import router as documents_router
from app.modules.knowledge.controllers import router as knowledge_router
from app.modules.workers.controllers import router as workers_router

settings = get_settings()
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

mcp_gateway = MCPGateway()


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with mcp_gateway.session_manager.run():
        yield
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "AI document-tracking assistant for overseas-recruitment agencies. "
        "Use **POST /api/v1/auth/login**, then click *Authorize* and paste the token."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)

api_v1 = APIRouter(prefix=settings.api_v1_prefix)
for router in (
    auth_router,
    workers_router,
    documents_router,
    dashboard_router,
    knowledge_router,
    chat_router,
):
    api_v1.include_router(router)
app.include_router(api_v1)


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok"}


# MCP over Streamable HTTP (JWT-protected). Both spellings avoid a redirect for POST requests.
app.router.routes.append(Route("/mcp", mcp_gateway))
app.router.routes.append(Route("/mcp/", mcp_gateway))

if FRONTEND_DIR.is_dir():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

    @app.get("/", include_in_schema=False)
    async def root():
        return RedirectResponse("/app/")
