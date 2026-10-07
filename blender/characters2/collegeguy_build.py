"""build2.py for collegeguy with its character-specific props registered.

    ~/opt/blender -b --python collegeguy_build.py -- --id collegeguy --rigged raw/rigged.glb --render all

Same arguments as build2.py. Shared scripts stay untouched: this only adds
collegeguy_props.* to the `props` module before build2 runs, and wraps
build2.build_clips so the bottle is re-aimed once the idle clip exists (the
mocap wrist pose tipped it ~50 deg forward, r2 check).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build2  # noqa: E402
import collegeguy_props  # noqa: E402

collegeguy_props.register()
_build_clips = build2.build_clips


def _build_clips_then_aim(arm):
    speeds = _build_clips(arm)
    collegeguy_props.aim_bottle(arm)
    return speeds


build2.build_clips = _build_clips_then_aim
build2.main()
