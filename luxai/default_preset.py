"""Construct a built-in preset with its stable, persisted identifier."""

import re


def built_in(category, title, action, target="", phrases=(), location="desktop"):
    return {
        "id": "built_" + re.sub(r"[^a-z0-9]+", "_", action + "_" + target + "_" + category.lower()).strip("_"),
        "category": category, "title": title, "action": action,
        "target": target, "location": location, "phrases": list(phrases),
        "enabled": True, "builtin": True, "learned": False,
    }
