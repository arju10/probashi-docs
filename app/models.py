"""Import every model so Alembic sees all tables on Base.metadata."""

from app.modules.auth.models import User  # noqa: F401
from app.modules.documents.models import WorkerDocument  # noqa: F401
from app.modules.knowledge.models import KnowledgeChunk  # noqa: F401
from app.modules.workers.models import Worker  # noqa: F401
