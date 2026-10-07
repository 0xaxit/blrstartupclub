"""build2.py with the Swiggy rider's own props registered (no shared-script edits).

    ~/opt/blender -b --python swiggy_build.py -- --id swiggy --rigged raw/rigged.glb --render all
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build2  # noqa: E402
import props  # noqa: E402
import swiggy_props  # noqa: E402

for _name in ("swiggy_sleeve_logo", "swiggy_bag", "swiggy_phone", "swiggy_helmet", "swiggy_helmet_worn"):
    setattr(props, _name, getattr(swiggy_props, _name))

if __name__ == "__main__":
    build2.main()
