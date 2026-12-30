"""RAG chat package for collateral-distribution run artifacts."""

from src.config import RAG_THREAD_ID as DEFAULT_THREAD_ID

from .manager import RagChatManager

__all__ = ["DEFAULT_THREAD_ID", "RagChatManager"]
