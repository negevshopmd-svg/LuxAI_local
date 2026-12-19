"""Shared extension reply type and localised text selection."""
from __future__ import annotations


def _tr3(ru, en, ro, language):
    return {"ru": ru, "en": en, "ro": ro}.get(language, ru)


class AsyncReply(str):
    """Returned by a chat handler that answers later through ``ExtensionsRuntime.chat_reply``."""
