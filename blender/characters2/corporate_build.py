"""build2.py for corporate, with the corporate props registered into props.py.

    ~/opt/blender -b --python corporate_build.py -- --id corporate --rigged raw/rigged.glb --render all

Same arguments as build2.py. The shared scripts are not edited: this wrapper
adds corporate_props.corporate_lanyard / corporate_tote to the `props` module
so SPECS["corporate"]["props"] can name them, then runs build2.main().
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import props  # noqa: E402
import corporate_props  # noqa: E402

props.corporate_lanyard = corporate_props.corporate_lanyard
props.corporate_tote = corporate_props.corporate_tote

import corporate_fix  # noqa: E402
import hair2  # noqa: E402

_add_cards = hair2.add_cards


def _cards_after_fix(ctx, cfg):
    # hair2.add_cards runs right after texture.process: repaint the pale wisps first
    corporate_fix.run(ctx)
    obj = _add_cards(ctx, cfg)
    if ctx["spec"].get("ponytail_cards"):
        corporate_fix.ponytail_cards(ctx, cfg.get("color", "#17110f"), ctx["spec"]["ponytail_cards"])
    return obj


hair2.add_cards = _cards_after_fix

import build2  # noqa: E402

build2.main()
