"""Per-character settings for build2.py (AI-mesh pipeline).

Keys
  height       metres, feet to crown (roster.ts heightMetres + hair)
  skin_target  sRGB hex the mean skin texel is pulled toward (warm South Indian)
  skin_mix     0..1 how far to pull (0.4-0.6 keeps the generator's shading)
  sharpen      UnsharpMask percent for the albedo (0 = off)
  logos        list of chest/back prints stamped into the albedo:
               file (in ~/indiranagar/chars/logos), width m, below_neck m
               (centre drop from the neck joint), x m, side "front"|"back"
  garments     recolour passes: exclude (bones whose polygons are skipped),
               sat_max/lum_max colour window, target hex, mix
  ao           0..1 strength of a baked Cycles AO multiply on the albedo
  hair_cards   dict(style, color, cards, lum_max) -> hair2.add_cards strand cards
  head_scale   shrink the head about the neck joint (generators make heads ~8% big)
  hand_curl    degrees of relaxed finger curl sculpted into the rest mesh (rigs have no finger bones)
  bag_yaw_deg  laptop_sling: bag normal angle from +Y (back) toward +X (left)
  props        functions in props.py, called in order with the build ctx
  prop_tris    tris reserved for props (body gets the rest of --tris)
"""

SPECS = {
    "techie": dict(
        height=1.74,
        skin_target="#8f5b3e",
        skin_mix=0.55,
        sharpen=60,
        # left-chest print clear of the sling strap + a big back print for the
        # third-person camera (the strap crosses the chest centre)
        # left-chest print only: the back print was read as a garbled bleed in-game (r2)
        # upgrade u4: the wrapped strap crosses x~0.05 at the old height; print moved up and out, clear of it
        logos=[dict(file="devfolio_white.png", width=0.13, below_neck=0.105, x=0.125, side="front")],
        # r1: the charcoal hoodie went to a black blob under toon light -> heather charcoal
        garments=[dict(exclude=("head", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"), sat_max=0.22, lum_max=0.42, target="#45484e", mix=0.9)],
        ao=0.55,
        # upgrade u6: the strap now wraps the flank, so the bag can sit at the side hip where it
        # shows from the front (u5 critics: strap ends in mid-air, no bag)
        bag_yaw_deg=50,
        hand_curl=45,
        # u5/u6 critics (5 of 6): head small for the hoodie -> less shrink
        head_scale=0.98,
        # strand cards over the sculpted hair (r1-r2 critic: helmet hair)
        hair_cards=dict(style="sweep", color="#1d1613", cards=340, lum_max=0.3),
        props=["airpods", "laptop_sling"],
        prop_tris=4400,
    ),
    # built with corporate_build.py (registers corporate_props.* into props)
    "corporate": dict(
        height=1.69,
        skin_target="#87583f",
        skin_mix=0.6,  # corporate: blouse is excluded by skin_mask, one global pass is enough
        sharpen=60,
        ao=0.5,
        hand_curl=45,
        head_scale=0.93,
        hair_cards=dict(style="pulled_back", color="#17110f", cards=230, lum_max=0.3),
        tote_yaw_deg=42,
        tote_top=0.07,
        props=["corporate_lanyard", "corporate_tote"],
        prop_tris=6400,  # props ~3.4k + hair cards ~3.3k (hair2 is not counted by build2)
        stripe_count=26,
        ponytail_cards=130,
        ponytail_slim=0.78,
        clip_below_apex=0.05,
    ),
    # built with collegegirl_build.py (right-arm hold pose + wine glass on hand_r, collegegirl_glass.py)
    "collegegirl": dict(
        height=1.66,
        skin_target="#8d5a3c",
        # low global mix: texture.skin_mask also catches the mustard kurti; the face gets
        # its own pass toward face_target (collegegirl_hair.face_tone)
        skin_mix=0.45,
        face_target="#9a6648",  # r1: face darker than the kurti, muddy
        sharpen=60,
        ao=0.5,
        hand_curl=45,
        head_scale=0.92,  # v2 mesh r4 critic: head large, reads 13 years old (v1 was 0.97)
        # r0: gathered hair behind the left ear read as a grey sack -> cards over it too (collegegirl_hair.py)
        hair_cards=dict(style="pulled_back_cg", color="#241812", cards=240, lum_max=0.3),
        props=[],
        prop_tris=6000,  # hair cards ~5k + wine glass ~0.9k
    ),
    # built with collegeguy_build.py (registers collegeguy_props.backpack / kf_bottle into props)
    "collegeguy": dict(
        height=1.72,
        # the skin mask also catches the khaki cargos, so the target is back-solved for the face:
        # mesh v1 (mask mean 103,86,65, skin 151,103,72) used #4d3c2f; mesh v2 (concept v2, mask
        # mean 105,90,72, skin 161,116,90) -> #473323 lands the face near #82563e at mix 0.6
        skin_target="#4d3c2f",  # mesh v1 (shipped); use "#473323" with mesh v2
        skin_mix=0.6,
        sharpen=60,
        ao=0.5,
        hand_curl=45,
        head_scale=0.93,
        hair_cards=dict(style="sweep", color="#17110e", cards=380, lum_max=0.3),
        grip_curl=40,
        props=["albedo_fix", "backpack", "kf_bottle"],
        pack_w=0.41,  # finisher f0: pack body must read at the shoulder line from the front
        pack_drop=0.0,
        sternum=True,
        strap_thick=0.03,
        prop_tris=6200,
    ),
    "swiggy": dict(
        height=1.72,
        skin_target="#8a5a3c",
        skin_mix=0.5,
        sharpen=60,
        # official white Swiggy pin (swiggy_pin_white.png, from the 2024 Wikipedia SVG) on the
        # left chest, outboard of the bag strap; a second pin on the right sleeve as on the real
        # uniform (Commons SUN_Mobility_Swiggy_Bike.png), stamped by swiggy_props
        logos=[dict(file="swiggy_pin_white.png", width=0.05, below_neck=0.16, x=0.13, side="front")],
        sleeve_logo=dict(side="r", width=0.048, down=0.065),
        # the generator's light-grey thermal under-sleeve read as a separate tube with a hard cuff ->
        # repaint it to bare forearm skin (arms/hands only; tee is saturated orange so it stays out)
        garments=[dict(exclude=("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r",
                                "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"),
                       sat_max=0.17, lum_max=0.95, target="#8c5f45", mix=0.9, vote=0.5, shade_min=0.94, shade_max=1.06, shade_gamma=0.3)],
        ao=0.65,
        hand_curl=45,
        head_scale=0.97,
        hair_cards=dict(style="crop", color="#18120f", cards=320, lum_max=0.3),
        bag=dict(w=0.38, h=0.37, d=0.29, top_above_neck=-0.125, gap=0.004, strap_x=0.078, strap_w=0.04),
        phone=dict(side="r"),
        # swiggy_* live in swiggy_props.py; build through swiggy_build.py
        helmet=dict(side="l"),
        props=["swiggy_sleeve_logo", "swiggy_bag", "swiggy_phone", "swiggy_helmet_worn"],
        prop_tris=5200,
    ),
    "uncle": dict(
        height=1.68,
        skin_target="#946040",
        skin_mix=0.65,
        # r2 critic: the check pattern tore into jagged streaks; sharpening amplified it
        sharpen=0,  # r3: checks still smeared/streaked with 25
        # r2 critic: black speckles on the mundu -> luminance-only clean of the white cloth
        # (legs + pelvis, torso/arms/feet excluded; saturated gold border and skin stay out;
        # vote>1 disables the majority repaint so the thin border is never painted over)
        garments=[dict(exclude=("spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r",
                                "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
                                "foot_l", "foot_r", "ball_l", "ball_r"),
                       sat_max=0.14, lum_max=1.01, target="#ebe5d6", mix=0.8, vote=1.01, shade_min=0.82),
                  # r2/r3: the near-black sandal soles read as a "black paddle" foot in-game -> brown leather
                  dict(exclude=("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "clavicle_l",
                                "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l",
                                "hand_r", "thigh_l", "thigh_r", "calf_l", "calf_r"),
                       sat_max=0.6, lum_max=0.2, warm_lum_max=0.2, target="#5b3f2c", mix=0.75, vote=1.01,
                       shade_min=0.75)],
        ao=0.5,
        # regular 3D-projected gingham over the generator's smeared check (uncle_props.gingham)
        gingham=dict(cell=0.028),
        # straight kasavu hem band (uncle_props.hem_border)
        hem_border=dict(width=0.026),
        # critic: tumbler 'thimble-small' next to the hand
        tumbler_scale=1.2,
        hand_curl=45,
        head_scale=0.94,
        # grey hair: uncle_props.grey_hair_shell picks low-saturation polys (hair2 picks dark ones)
        grey_hair=True,
        hair_cards=dict(style="combed", color="#9a958f", cards=420, lum_max=0.3),
        # r1 critic: helmet hair, no strays -> more flyaways, thinner cards (uncle_build patches the style)
        hair_style_extra=dict(flyaway=0.2, width=(0.011, 0.018), wave=0.55),
        # the shoe/shin facing test fails under the ankle-length mundu; uncle_build flips it
        flip_facing=True,
        # mundu re-weighted as one wrapped tube (uncle_props.skirt_weights)
        skirt=True,
        # v2 weights: left/right blend spans the tube's own half-width, pelvis keeps 30% all the way down
        skirt_args=dict(blend=0.85, pel_floor=0.3, hem_follow=0.25),
        # tumbler+davara and the right-arm coffee hold are added by uncle_build.py after the clips
        props=[],
        # hair cards (~4k) + tumbler/davara (~1.8k, added after the clips) come out of the 28k
        prop_tris=6200,
    ),
}
