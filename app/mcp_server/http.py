"""Streamable-HTTP transport for the MCP server, guarded by the same JWT as the REST API."""

from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse

from app.core.database import SessionLocal
from app.core.exceptions import AppError
from app.core.security import decode_access_token
from app.mcp_server.server import mcp
from app.modules.auth.repositories import UserRepository
from app.modules.auth.services import AuthService


class MCPGateway:
    """ASGI wrapper: require `Authorization: Bearer <jwt>` and serve the MCP app at /mcp."""

    def __init__(self) -> None:
        # Host-header (DNS-rebinding) checks are off because every request needs a valid JWT
        # and the public hostname is not known ahead of time (e.g. on Render).
        self.inner = mcp.streamable_http_app(
            streamable_http_path="/",
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )

    async def _authorised(self, scope) -> bool:
        headers = dict(scope.get("headers") or [])
        value = headers.get(b"authorization", b"").decode()
        scheme, _, token = value.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return False
        try:
            user_id = decode_access_token(token)
            async with SessionLocal() as session:
                await AuthService(UserRepository(session)).get_user_for_token(user_id)
        except AppError:
            return False
        return True

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.inner(scope, receive, send)
            return
        if not await self._authorised(scope):
            response = JSONResponse(
                {"error": {"code": "unauthorized", "message": "Bearer token required."}},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        scope = {**scope, "path": "/", "raw_path": b"/"}
        await self.inner(scope, receive, send)

    @property
    def session_manager(self):
        return mcp.session_manager
