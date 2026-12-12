"""Finds every Source subclass in this folder. Drop a new file in and it is picked up."""

from __future__ import annotations

import importlib
import pkgutil

from .base import Blocked, Context, Source

_cache: dict[str, Source] | None = None


def all_sources() -> dict[str, Source]:
    global _cache
    if _cache is None:
        found: dict[str, Source] = {}
        for mod in pkgutil.iter_modules(__path__):
            if mod.name in ("base",) or mod.name.startswith("_"):
                continue
            module = importlib.import_module(f"{__name__}.{mod.name}")
            for obj in vars(module).values():
                if isinstance(obj, type) and issubclass(obj, Source) and obj is not Source and obj.name:
                    if obj.__module__ == module.__name__:
                        found[obj.name] = obj()
        _cache = dict(sorted(found.items(), key=lambda kv: kv[1].label.lower()))
    return _cache


__all__ = ["all_sources", "Source", "Context", "Blocked"]
