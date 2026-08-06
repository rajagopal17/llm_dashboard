"""Finance skills package. Importing it registers all skills.

`registry.catalog()` / `registry.run_skill()` are the public entry points.
"""
from . import standard as _standard  # noqa: F401  (import triggers @register)
from . import price as _price        # noqa: F401
from .registry import all_skills, catalog, get, run_skill  # noqa: F401

__all__ = ["all_skills", "catalog", "get", "run_skill"]
