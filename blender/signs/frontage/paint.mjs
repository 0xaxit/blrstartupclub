// Shared SVG painting helpers for the frontage atlases (interiors.mjs, atlas.mjs).
// Everything returns SVG markup strings. Gradient / filter ids come from a page-wide counter
// because every cell of an atlas page is an inline <svg> in one HTML document.

let uid = 0;

export const nid = (p = "g") => {
  uid += 1;

  return `${p}${uid}`;
};

// oxlint-disable no-bitwise -- seeded PRNG (mulberry32) needs 32-bit integer ops
export const rng = (seed) => {
  let a = seed >>> 0;

  return () => {
    a = (a + 0x6d_2b_79_f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);

    return ((t ^ (t >>> 14)) >>> 0) / 4_294_967_296;
  };
};
// oxlint-enable no-bitwise

const parse = (h) =>
  [1, 3, 5].map((i) => Number.parseInt(h.slice(i, i + 2), 16));

const toHex = (c) =>
  `#${c
    .map((v) =>
      Math.max(0, Math.min(255, Math.round(v)))
        .toString(16)
        .padStart(2, "0")
    )
    .join("")}`;

/** Mix hex colour a towards b by t (0..1). */
export const mix = (a, b, t) => {
  const x = parse(a);
  const y = parse(b);

  return toHex(x.map((v, i) => v + (y[i] - v) * t));
};

/** t > 0 lightens towards warm white, t < 0 darkens towards a cool deep shadow. */
export const shade = (c, t) =>
  t >= 0 ? mix(c, "#FFF8EA", t) : mix(c, "#1A1420", -t);

export const svg = (w, h, inner) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${inner}</svg>`;

/** Painterly filters: `wob` wobbles edges like gouache, `grain` is a paper/brush overlay. */
export const painterly = (seed, wobble = 2.2, freq = 0.035) => {
  const wob = nid("wob");
  const grain = nid("grn");
  const brush = nid("brs");

  const defs = `<filter id="${wob}" x="-2%" y="-2%" width="104%" height="104%">
      <feTurbulence type="fractalNoise" baseFrequency="${freq}" numOctaves="2" seed="${seed}" result="t"/>
      <feDisplacementMap in="SourceGraphic" in2="t" scale="${wobble}" xChannelSelector="R" yChannelSelector="G"/></filter>
    <filter id="${grain}"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="${seed + 7}"/>
      <feColorMatrix type="matrix" values="0 0 0 0 0.5  0 0 0 0 0.45  0 0 0 0 0.4  0 0 0 1.2 -0.35"/></filter>
    <filter id="${brush}"><feTurbulence type="fractalNoise" baseFrequency="0.012 0.09" numOctaves="3" seed="${seed + 3}"/>
      <feColorMatrix type="matrix" values="0 0 0 0 1  0 0 0 0 0.96  0 0 0 0 0.88  0 0 0 0.9 -0.42"/></filter>`;

  const overlay = (w, h, a = 0.22, b = 0.35) =>
    `<rect width="${w}" height="${h}" filter="url(#${grain})" opacity="${a}" style="mix-blend-mode:multiply"/>
     <rect width="${w}" height="${h}" filter="url(#${brush})" opacity="${b}" style="mix-blend-mode:soft-light"/>`;

  return { defs, overlay, wob };
};

/** Vertical linear gradient def + url. stops: [[offset, colour, opacity?], ...] */
export const lin = (stops, x2 = 0, y2 = 1, x1 = 0, y1 = 0) => {
  const id = nid("lg");

  const s = stops
    .map(
      ([o, c, a = 1]) =>
        `<stop offset="${o}" stop-color="${c}" stop-opacity="${a}"/>`
    )
    .join("");

  return {
    def: `<linearGradient id="${id}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}">${s}</linearGradient>`,
    url: `url(#${id})`,
  };
};

export const rad = (stops, cx = 0.5, cy = 0.5, r = 0.5) => {
  const id = nid("rg");

  const s = stops
    .map(
      ([o, c, a = 1]) =>
        `<stop offset="${o}" stop-color="${c}" stop-opacity="${a}"/>`
    )
    .join("");

  return {
    def: `<radialGradient id="${id}" cx="${cx}" cy="${cy}" r="${r}">${s}</radialGradient>`,
    url: `url(#${id})`,
  };
};

/** Soft glow blob (light pool, bokeh). */
export const glow = (x, y, rx, ry, col, a = 0.5) => {
  const g = rad([
    [0, col, a],
    [0.45, col, a * 0.45],
    [1, col, 0],
  ]);

  return `<defs>${g.def}</defs><ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${g.url}"/>`;
};

/** A shaded box: body gradient from lit (left) to shade (right), top lighter. */
export const sbox = (
  x,
  y,
  w,
  h,
  col,
  { lit = 0.18, dark = -0.22, top = 0, rx = 0 } = {}
) => {
  const g = lin(
    [
      [0, shade(col, lit)],
      [0.55, col],
      [1, shade(col, dark)],
    ],
    1,
    0
  );

  let s = `<defs>${g.def}</defs><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${g.url}"/>`;

  if (top) {
    s += `<rect x="${x}" y="${y - top}" width="${w}" height="${top}" fill="${shade(col, 0.32)}"/>`;
  }

  return s;
};

// ---------------------------------------------------------------- people ---
const SKINS = [
  "#C68A62",
  "#A8704B",
  "#8C5A3C",
  "#B97A57",
  "#7A4B31",
  "#D29A74",
];

const HAIRS = ["#1B130F", "#231812", "#2E2019", "#3A2A20", "#141010"];
export const skinOf = (r) => SKINS[Math.floor(r() * SKINS.length)];
export const hairOf = (r) => HAIRS[Math.floor(r() * HAIRS.length)];

const DEFAULT_ACCENT = "#C9A15A";

// Legs (or saree skirt / chair for seated figures). c is the figure context built in person().
const personLegs = (c) => {
  const { o, sit, sy, dress, pose, bottom, tg, bg } = c;
  let out = "";

  if (sit) {
    // chair seen from the front: back behind the torso, seat and legs either side of the knees
    const ch = o.chair ?? "#4A3326";

    if (o.chair !== "none") {
      out += `<rect x="-20" y="${-142 + sy - 6}" width="40" height="${142 - sy - 44}" rx="3" fill="${shade(ch, -0.15)}"/>`;
      out += `<rect x="-26" y="-52" width="52" height="7" rx="2" fill="${shade(ch, 0.15)}"/>`;
      out += `<rect x="-25" y="-45" width="4" height="45" fill="${shade(ch, -0.3)}"/><rect x="21" y="-45" width="4" height="45" fill="${shade(ch, -0.3)}"/>`;
    }

    out += `<path d="M-15 -48 L-15 -2 L-5 -2 L-4 -44 L4 -44 L5 -2 L15 -2 L15 -48Z" fill="${shade(bottom, -0.2)}"/>`;
    out += `<ellipse cx="-9" cy="-50" rx="10" ry="8" fill="${shade(bottom, 0.12)}"/><ellipse cx="9" cy="-50" rx="10" ry="8" fill="${bottom}"/>`;
    out += `<path d="M-19 -3 h14 v4 h-16z M5 -3 h14 l2 4 h-16z" fill="#221C18"/>`;
  } else if (dress === "saree") {
    out += `<path d="M-20 -78 Q-26 -30 -24 0 L24 0 Q26 -30 20 -78Z" fill="${tg.url}"/>`;
    out += `<path d="M-24 -6 L24 -6 L24 0 L-24 0Z" fill="${shade(o.accent ?? DEFAULT_ACCENT, 0)}" opacity=".9"/>`;
  } else {
    const spread = pose === "walk" ? 7 : 0;
    out += `<path d="M-15 -86 L${-15 - spread} -3 L${-4 - spread} -3 L0 -60 L${4 + spread} -3 L${15 + spread} -3 L15 -86Z" fill="${bg.url}"/>`;
    out += `<path d="M${-17 - spread} -4 h14 v4 h-16z M${3 + spread} -4 h14 l2 4 h-16z" fill="#221C18"/>`;
  }

  return out;
};

// Torso plus collar / neckline.
const personTorso = (c) => {
  const { o, sit, dress, side, sh, hem, tg, back, top } = c;
  let out = "";

  if (dress === "saree" && sit) {
    out += `<path d="M-17 ${sh + 2} Q-19 ${sh - 2} -11 ${sh - 3} L11 ${sh - 3} Q19 ${sh - 2} 17 ${sh + 2} L22 -44 L-22 -44Z" fill="${tg.url}"/>`;
    out += `<path d="M-22 -50 L22 -50 L20 -2 L-20 -2Z" fill="${tg.url}"/><path d="M-20 -6 L20 -6 L20 -2 L-20 -2Z" fill="${o.accent ?? DEFAULT_ACCENT}"/>`;
    out += `<path d="M${-12 * side} ${sh - 3} Q${10 * side} ${sh + 16} ${18 * side} -50 L${22 * side} -54 Q${16 * side} ${sh + 10} ${-4 * side} ${sh - 3}Z" fill="${shade(o.accent ?? DEFAULT_ACCENT, 0.05)}" opacity=".85"/>`;
  } else if (dress === "saree") {
    out += `<path d="M-17 ${sh + 2} Q-19 ${sh - 2} -11 ${sh - 3} L11 ${sh - 3} Q19 ${sh - 2} 17 ${sh + 2} L20 -78 L-20 -78Z" fill="${tg.url}"/>`;
    out += `<path d="M${-12 * side} ${sh - 3} Q${10 * side} ${sh + 20} ${18 * side} -70 L${24 * side} -78 Q${16 * side} ${sh + 10} ${-4 * side} ${sh - 3}Z" fill="${shade(o.accent ?? DEFAULT_ACCENT, 0.05)}" opacity=".85"/>`;
  } else {
    out += `<path d="M-19 ${sh + 4} Q-21 ${sh} -12 ${sh - 3} L12 ${sh - 3} Q21 ${sh} 19 ${sh + 4} L${dress === "kurta" ? 22 : 17} ${hem} L${dress === "kurta" ? -22 : -17} ${hem}Z" fill="${tg.url}"/>`;
  }

  // collar / neckline
  if (!back && dress === "shirt") {
    out += `<path d="M-6 ${sh - 3} L0 ${sh + 8} L6 ${sh - 3}Z" fill="${shade(top, 0.35)}"/>`;
  }

  return out;
};

// Arms (and any prop held: phone, bag).
const personArms = (c) => {
  const { o, sit, dress, skin, top, sh } = c;
  const armCol = dress === "tee" || dress === "saree" ? skin : top;

  const arm = (sx, path) =>
    `<path d="${path}" stroke="${shade(armCol, sx < 0 ? 0.1 : -0.25)}" stroke-width="8.5" fill="none" stroke-linecap="round"/>`;

  const a = o.arm ?? "none";
  const ah = sh + 4;
  let out = "";

  if (a === "up") {
    out += arm(-1, `M-17 ${ah} Q-24 ${ah + 30} -19 ${ah + 58}`);
    out += arm(1, `M17 ${ah} Q30 ${ah - 12} 26 ${ah - 40}`);
  } else if (a === "phone") {
    out += arm(-1, `M-17 ${ah} Q-22 ${ah + 30} -8 ${ah + 38} L-2 ${ah + 26}`);
    out += arm(1, `M17 ${ah} Q22 ${ah + 30} 19 ${ah + 58}`);
    out += `<rect x="-6" y="${ah + 18}" width="7" height="11" rx="1.5" fill="#1C1E22"/><rect x="-5" y="${ah + 19}" width="5" height="8" fill="#9FE3FF" opacity=".8"/>`;
  } else if (a === "out" || sit) {
    out += arm(
      -1,
      `M-17 ${ah} Q-24 ${ah + 22} ${sit ? -12 : -30} ${ah + (sit ? 40 : 30)}`
    );
    out += arm(
      1,
      `M17 ${ah} Q24 ${ah + 22} ${sit ? 14 : 32} ${ah + (sit ? 38 : 28)}`
    );
  } else if (a === "carry") {
    out += arm(-1, `M-17 ${ah} Q-22 ${ah + 30} -19 ${ah + 58}`);
    out += arm(1, `M17 ${ah} Q22 ${ah + 30} 20 ${ah + 56}`);
    out += `<path d="M14 ${ah + 50} h18 l2 26 h-22z" fill="${o.bag ?? "#E9DCC2"}"/><path d="M18 ${ah + 50} q5 -10 10 0" stroke="#6B4A2E" stroke-width="1.5" fill="none"/>`;
  } else {
    out += arm(-1, `M-17 ${ah} Q-22 ${ah + 30} -19 ${ah + 58}`);
    out += arm(1, `M17 ${ah} Q22 ${ah + 30} 19 ${ah + 58}`);
  }

  return out;
};

// Hair and face for a figure facing the viewer.
const personFrontHair = (c, hy) => {
  const { o, style, hair, side, skin } = c;
  let out = "";

  if (style === "long") {
    out += `<path d="M-12 ${hy + 2} Q-14 ${hy - 16} 0 ${hy - 14} Q14 ${hy - 16} 12 ${hy + 2} L13 ${hy + 24} L8 ${hy + 22} Q9 ${hy - 4} 0 ${hy - 7} Q-9 ${hy - 4} -8 ${hy + 22} L-13 ${hy + 24}Z" fill="${hair}"/>`;
  } else if (style === "bun") {
    out += `<path d="M-11 ${hy - 1} Q-12 ${hy - 15} 0 ${hy - 14} Q12 ${hy - 15} 11 ${hy - 1} Q8 ${hy - 8} 0 ${hy - 8} Q-8 ${hy - 8} -11 ${hy - 1}Z" fill="${hair}"/><circle cx="${9 * side}" cy="${hy - 10}" r="5.5" fill="${hair}"/>`;
  } else if (style === "cap") {
    out += `<path d="M-11 ${hy - 3} Q-10 ${hy - 16} 0 ${hy - 15} Q10 ${hy - 16} 11 ${hy - 3}Z" fill="${o.capCol ?? "#F2EFE6"}"/>`;
  } else if (style !== "bald") {
    out += `<path d="M-11 ${hy - 1} Q-12 ${hy - 16} 0 ${hy - 15} Q12 ${hy - 16} 11 ${hy - 1} Q9 ${hy - 9} 2 ${hy - 9} Q-7 ${hy - 8} -11 ${hy - 1}Z" fill="${hair}"/>`;
  }

  // soft face shading on the far side + hint of brows
  out += `<ellipse cx="${6 * side}" cy="${hy + 2}" rx="5" ry="10" fill="${shade(skin, -0.3)}" opacity=".35"/>`;
  out += `<path d="M-6 ${hy - 1} h4 M2 ${hy - 1} h4" stroke="${shade(skin, -0.5)}" stroke-width="1.4" opacity=".55"/>`;

  return out;
};

// Hair for a figure seen from behind.
const personBackHair = (c, hy) => {
  const { style, hair } = c;

  if (style === "long") {
    return `<path d="M-12 ${hy} Q-13 ${hy - 16} 0 ${hy - 14} Q13 ${hy - 16} 12 ${hy} L12 ${hy + 26} L-12 ${hy + 26}Z" fill="${hair}"/>`;
  }

  if (style === "bun") {
    return `<circle cx="0" cy="${hy + 8}" r="6" fill="${hair}"/>`;
  }

  return "";
};

// Neck, head, hair and rim light.
const personHead = (c) => {
  const { sh, hem, skin, back, hair, sg, side, rim } = c;
  const hy = sh - 16;
  let out = `<rect x="-4.5" y="${sh - 10}" width="9" height="10" fill="${shade(skin, -0.2)}"/>`;
  out += `<ellipse cx="0" cy="${hy}" rx="10.5" ry="12.5" fill="${back ? hair : sg.url}"/>`;
  out += back ? personBackHair(c, hy) : personFrontHair(c, hy);
  // rim light on the lit edge
  out += `<path d="M${-19 * side} ${sh + 4} L${-17 * side} ${hem}" stroke="${rim}" stroke-width="1.6" opacity=".45"/>`;
  out += `<path d="M${-10 * side} ${hy - 10} Q${-12 * side} ${hy} ${-9 * side} ${hy + 9}" stroke="${rim}" stroke-width="1.4" fill="none" opacity=".5"/>`;

  return out;
};

// Hem line of the top: kurtas hang lower than shirts, seated figures fold at the lap.
const hemLine = (dress, sit) => {
  if (dress === "kurta") {
    return sit ? -30 : -52;
  }

  return sit ? -52 : -86;
};

/**
 * A shaded figure, feet at (x, y), height h px. o = { pose: stand|walk|sit|back|lean,
 * top, bottom, skin, hair, style: short|long|bun|cap|bald, dress: shirt|kurta|saree|tee|coat,
 * side: -1|1 (which way the figure turns), arm: none|up|out|phone|carry, light: '#FFE' rim colour }.
 * Local design units: 170 tall, origin at the feet.
 */
export const person = (x, y, h, o = {}) => {
  const r = rng(o.seed ?? 1);
  const s = h / 170;
  const skin = o.skin ?? skinOf(r);
  const hair = o.hair ?? hairOf(r);
  const top = o.top ?? "#3E6FB0";
  const bottom = o.bottom ?? "#2B2F3A";
  const pose = o.pose ?? "stand";
  const dress = o.dress ?? "shirt";
  const style = o.style ?? "short";
  const side = o.side ?? (r() < 0.5 ? -1 : 1);
  const rim = o.light ?? "#FFF1D0";
  const back = pose === "back" || pose === "backsit";
  const sit = pose === "sit" || pose === "backsit";

  const tg = lin(
    [
      [0, shade(top, 0.22)],
      [0.5, top],
      [1, shade(top, -0.35)],
    ],
    1,
    0
  );

  const bg = lin(
    [
      [0, shade(bottom, 0.15)],
      [1, shade(bottom, -0.35)],
    ],
    1,
    0
  );

  const sg = rad(
    [
      [0, shade(skin, 0.15)],
      [0.7, skin],
      [1, shade(skin, -0.25)],
    ],
    0.4,
    0.35,
    0.7
  );

  // seated figures are shorter (thighs hidden)
  const sy = sit ? 34 : 0;
  // shoulder line
  const sh = -142 + sy;

  const c = {
    back,
    bg,
    bottom,
    dress,
    hair,
    hem: hemLine(dress, sit),
    o,
    pose,
    rim,
    sg,
    sh,
    side,
    sit,
    skin,
    style,
    sy,
    tg,
    top,
  };

  let out = `<defs>${tg.def}${bg.def}${sg.def}</defs>`;
  // ground shadow
  out += `<ellipse cx="0" cy="0" rx="${sit ? 26 : 22}" ry="4" fill="#000" opacity=".22"/>`;
  out += personLegs(c);
  out += personTorso(c);
  out += personArms(c);
  out += personHead(c);

  return `<g transform="translate(${x},${y}) scale(${s})">${out}</g>`;
};

/** Pick a varied figure. */
export const randomPerson = (x, y, h, seed, extra = {}) => {
  const r = rng(seed * 7 + 3);
  const female = r() < 0.5;

  const tops = [
    "#E07B39",
    "#2E4A7D",
    "#F2EDE3",
    "#6B8E4E",
    "#B0306A",
    "#3A3A3A",
    "#E8C07D",
    "#7B4F9E",
    "#C0392B",
    "#4F7DB8",
    "#D98BA0",
    "#1F7A74",
  ];

  const bottoms = [
    "#2B2F3A",
    "#3C4A63",
    "#E9E1D0",
    "#5A4636",
    "#1D1F24",
    "#7A6A58",
  ];

  const top = tops[Math.floor(r() * tops.length)];

  const dress = female
    ? ["kurta", "saree", "tee", "kurta"][Math.floor(r() * 4)]
    : ["shirt", "tee", "shirt"][Math.floor(r() * 3)];

  // Draw order of r() matters (seeded): accent, then bottom, then style.
  const accent = ["#C9A15A", "#8E1B3A", "#2E7D32", "#F4C95D"][
    Math.floor(r() * 4)
  ];

  const bottom =
    female && dress === "kurta"
      ? ["#F2EDE3", "#E7D6B8", "#2B2F3A"][Math.floor(r() * 3)]
      : bottoms[Math.floor(r() * bottoms.length)];

  let style = "";

  if (female) {
    style = r() < 0.55 ? "long" : "bun";
  } else {
    style = r() < 0.1 ? "cap" : "short";
  }

  return person(x, y, h, {
    accent,
    bottom,
    dress,
    seed,
    style,
    top,
    ...extra,
  });
};
