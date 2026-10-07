"""Per-character upgrade choices (owned by the upgrade agent; builders: ask in UPGRADE.md).

walk   clip for "walk": "walk" (Casual_Walk) or "walk_f" (Walking_Woman)
hold   sides whose hand holds a builder prop ("r"): that hand keeps the sculpted
       meshfix curl the prop was placed against and gets no finger bones
grip   {"l"|"r": "cylinder"|"phone"|"bag"} finger-bone grip pose (else relaxed)
skirt  True for ankle-length garments: damp jog/run knee + hip swing (heel pokes through)
normals  True to bake the prep-mesh normal map (opt-in: artifacts on some meshes)
shoes  "sneaker" | "formal" | "heel" | "sandal" | None (texture detail pass)
face   face/eye/skin pass strengths (skin.py defaults when omitted)
"""

PROFILES = {
    "techie": dict(walk="walk", shoes="sneaker", normals=True),
    "corporate": dict(walk="walk_f", shoes="heel"),
    "collegegirl": dict(walk="walk_f", hold="r", shoes="sneaker",
                        face=dict(eye_hint=dict(xl=0.0338, xr=-0.0313, drop=0.1223), depth_gate=True, desat=0.0,
                  flush=0.5, lip=1.6)),
    "collegeguy": dict(walk="walk", hold="r", shoes="sneaker"),
    "swiggy": dict(walk="walk", hold="r", shoes="sneaker"),
    "uncle": dict(walk="walk", hold="r", shoes="sandal", skirt=True),
}


def get(cid):
    return PROFILES.get(cid, dict(walk="walk", shoes=None))
