"""MPFB2 (MakeHuman) access helpers for the character pipeline.

MPFB is installed on m071 as a Blender extension (user_default/mpfb) with the
CC0 makehuman_system_assets pack unpacked into its user data dir. Blender
extensions live at an unknown module path, so services are looked up by
suffix (the MPFB sample-script quirk).
"""

import importlib
import sys


def _svc(package, key):
    for name in list(sys.modules):
        if name.endswith(package):
            mod = importlib.import_module(name)
            return getattr(mod, key)
    raise ImportError(f"MPFB module {package} not loaded (is the extension enabled?)")


def services():
    return {
        "Human": _svc("mpfb.services.humanservice", "HumanService"),
        "Asset": _svc("mpfb.services.assetservice", "AssetService"),
        "Export": _svc("mpfb.services.exportservice", "ExportService"),
        "Object": _svc("mpfb.services.objectservice", "ObjectService"),
        "Target": _svc("mpfb.services.targetservice", "TargetService"),
        "Location": _svc("mpfb.services.locationservice", "LocationService"),
    }


def asset(svc, fname, subdir):
    path = svc["Asset"].find_asset_absolute_path(fname, asset_subdir=subdir)
    if path is None:
        raise FileNotFoundError(f"MakeHuman asset {subdir}/{fname} missing")
    return path
