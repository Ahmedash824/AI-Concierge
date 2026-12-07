"""Settings entry point (GASCO Mind layout): `from helpers.config import get_settings`.

The settings class lives in `core.config`; this module re-exports it.
"""

from core.config import PROJECT_ROOT, SRC_DIR, Settings, get_settings, resolve_path

__all__ = ["PROJECT_ROOT", "SRC_DIR", "Settings", "get_settings", "resolve_path"]
