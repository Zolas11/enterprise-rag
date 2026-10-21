from app.api.v1.health import router as health_router
from app.api.v1.auth import router as auth_router
from app.api.v1.settings import router as settings_router
from app.api.v1.knowledge_base import router as knowledge_base_router
from app.api.v1.document import router as document_router
from app.api.v1.chat import router as chat_router

__all__ = [
    "health_router",
    "auth_router",
    "settings_router",
    "knowledge_base_router",
    "document_router",
    "chat_router",
]