"""Machine-specific locations for the Blender pipeline, read from the environment.

Nothing in the pipeline hard-codes a home directory or a machine name. Every location that
differs between machines comes from one of these environment variables (all optional):

    BLR_WORK_DIR     root for everything generated or downloaded      default ~/blr-work
    BLENDER_BIN      the Blender executable (or a symlink to it)       default `blender` on PATH
    POLYHAVEN_DIR    Poly Haven CC0 assets (see fetch_assets.py)       default $BLR_WORK_DIR/assets
    BLR_PYLIB        extra site-packages (shapely, ...) added to sys.path
                                                                       default $BLR_WORK_DIR/pylib
    BLR_CHARS_DIR    character inputs/outputs (MakeHuman pipeline)     default $BLR_WORK_DIR/chars
    BLR_CHARS2_DIR   character inputs/outputs (AI-mesh pipeline)       default $BLR_WORK_DIR/chars2
    PW               node_modules/playwright for the logo rasteriser   default $BLR_WORK_DIR/node_modules/playwright

Layout under BLR_WORK_DIR (all created on demand):

    osm/raw.json, osm/district.json   Overpass dump and projected district (osm/fetch.py, project.py)
    plate/plate_b.json                plate from plate/plate_b.py
    out/, out_plate/, out_traffic/    build outputs (district.py, export_colliders.py, export_vehicles.py)
    work/<module>/                    scratch, renders and generated textures per module

Importing this module only reads the environment; it needs no Blender and no third-party packages.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

BLENDER_DIR = Path(__file__).resolve().parent
REPO_DIR = BLENDER_DIR.parent


def _env_path(name: str, default: Path | str) -> Path:
    return Path(os.environ.get(name) or default).expanduser()


WORK_DIR = _env_path("BLR_WORK_DIR", "~/blr-work")
BLENDER_BIN = os.environ.get("BLENDER_BIN") or "blender"
POLYHAVEN_DIR = _env_path("POLYHAVEN_DIR", WORK_DIR / "assets")
PYLIB = _env_path("BLR_PYLIB", WORK_DIR / "pylib")
CHARS_DIR = _env_path("BLR_CHARS_DIR", WORK_DIR / "chars")
CHARS2_DIR = _env_path("BLR_CHARS2_DIR", WORK_DIR / "chars2")
PLAYWRIGHT_DIR = _env_path("PW", WORK_DIR / "node_modules" / "playwright")

OSM_DIR = WORK_DIR / "osm"
PLATE_DIR = WORK_DIR / "plate"
SCRATCH_DIR = WORK_DIR / "work"
GHIBLI_TEX_DIR = SCRATCH_DIR / "ghibli_tex"


def add_pylib() -> None:
    """Append BLR_PYLIB to sys.path (after the stdlib and Blender's own packages) when it exists."""
    if PYLIB.is_dir() and str(PYLIB) not in sys.path:
        sys.path.append(str(PYLIB))


def blender_python() -> list[Path]:
    """Blender's bundled CPython interpreters, found next to BLENDER_BIN (sorted, may be empty).

    pylib packages are built for this interpreter, so plain-Python tools re-run themselves under it
    when shapely is not importable from the system Python.
    """
    exe = shutil.which(BLENDER_BIN) or BLENDER_BIN
    install = Path(exe).expanduser().resolve().parent
    found = sorted(install.glob("*/python/bin/python3.*"))  # Linux / Windows layout
    return found or sorted(install.parent.glob("Resources/*/python/bin/python3.*"))  # macOS app bundle
