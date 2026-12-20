// Shop interior cards for props/frontage.py: blender/signs/frontage/fr_interiors.png (2048², RGBA).
//   cd blender/signs/frontage && CHROME=... node interiors.mjs
// Grid 4 x 8 of 512 x 256 cells (a 6 m x 3 m slice of shop seen through the glass at eye level).
// Rows 0-3: opaque back cards, index k = KINDS order. Rows 4-7: foreground cards (index 16 + k), transparent,
// content standing on the bottom edge (the shop floor) and reaching up to ~60% of the height; frontage.py
// hangs them ~0.4 m in front of the back card for parallax.
import { readFileSync, rmSync, writeFileSync } from "node:fs";

import { chromium } from "playwright";

import {
  glow,
  lin,
  mix,
  nid,
  painterly,
  person,
  randomPerson,
  rng,
  sbox,
  shade,
  svg,
} from "./paint.mjs";

const S = 2048;
const W = 512;
const H = 256;

// eye level: ~1.45 m of the 3 m card
const VY = 132;
const data = JSON.parse(readFileSync("shops.json", "utf-8"));
export const KINDS = data.interiors2;

// ------------------------------------------------------------ perspective ---
const room = (k) => {
  const f = (d) => 1 / (1 + d * (1 / k - 1));

  const P = (px, py, d) => {
    const s = f(d);

    return [W / 2 + (px - W / 2) * s, VY + (py - VY) * s];
  };

  const pts = (arr) =>
    arr
      .map((a) =>
        P(...a)
          .map((v) => v.toFixed(1))
          .join(",")
      )
      .join(" ");

  const depth = (d, inner) => {
    const s = f(d);

    return `<g transform="matrix(${s} 0 0 ${s} ${(W / 2) * (1 - s)} ${VY * (1 - s)})">${inner}</g>`;
  };

  return { P, depth, f, k, pts };
};

/** Room shell: ceiling, side walls, floor pattern, back wall, seams, lights. */
const shell = (R, o) => {
  const { pts, P } = R;

  const lg = [
    lin([
      [0, shade(o.ceil, -0.25)],
      [1, shade(o.ceil, 0.1)],
    ]),
    lin(
      [
        [0, shade(o.side, -0.2)],
        [1, shade(o.side, 0.12)],
      ],
      1,
      0
    ),
    lin(
      [
        [0, shade(o.side, 0.12)],
        [1, shade(o.side, -0.2)],
      ],
      1,
      0
    ),
    lin([
      [0, shade(o.floor, 0.08)],
      [1, shade(o.floor, -0.28)],
    ]),
    lin([
      [0, shade(o.back, 0.12)],
      [0.7, o.back],
      [1, shade(o.back, -0.18)],
    ]),
  ];

  let s = `<defs>${lg.map((g) => g.def).join("")}</defs>`;
  s += `<rect width="${W}" height="${H}" fill="${o.back}"/>`;
  s += `<polygon points="${pts([
    [0, 0, 0],
    [W, 0, 0],
    [W, 0, 1],
    [0, 0, 1],
  ])}" fill="${lg[0].url}"/>`;
  s += `<polygon points="${pts([
    [0, 0, 0],
    [0, 0, 1],
    [0, H, 1],
    [0, H, 0],
  ])}" fill="${lg[1].url}"/>`;
  s += `<polygon points="${pts([
    [W, 0, 0],
    [W, 0, 1],
    [W, H, 1],
    [W, H, 0],
  ])}" fill="${lg[2].url}"/>`;
  s += `<polygon points="${pts([
    [0, H, 0],
    [W, H, 0],
    [W, H, 1],
    [0, H, 1],
  ])}" fill="${lg[3].url}"/>`;
  const [bx0, by0] = P(0, 0, 1);
  const [bx1, by1] = P(W, H, 1);
  s += `<rect x="${bx0}" y="${by0}" width="${bx1 - bx0}" height="${by1 - by0}" fill="${lg[4].url}"/>`;
  // floor pattern
  const clip = nid("cl");
  s += `<clipPath id="${clip}"><polygon points="${pts([
    [0, H, 0],
    [W, H, 0],
    [W, H, 1],
    [0, H, 1],
  ])}"/></clipPath><g clip-path="url(#${clip})" opacity="${o.floorLines ?? 0.35}">`;
  const lineCol = shade(o.floor, o.floorDark ?? -0.4);
  const step = o.floorStep ?? 64;

  if (o.floorKind !== "plain") {
    for (let x = -W; x <= 2 * W; x += step) {
      const [ax, ay] = P(x, H, 0);
      const [cx, cy] = P(x, H, 1);
      s += `<line x1="${ax}" y1="${ay}" x2="${cx}" y2="${cy}" stroke="${lineCol}" stroke-width="${o.floorKind === "wood" ? 1.6 : 1}"/>`;
    }

    const n = o.floorKind === "wood" ? 0 : 7;

    for (let i = 1; i < n; i += 1) {
      const [, y] = P(0, H, i / n);
      s += `<line x1="0" y1="${y}" x2="${W}" y2="${y}" stroke="${lineCol}" stroke-width="1"/>`;
    }
  }

  s += "</g>";
  // soft seams (ambient occlusion)
  const blur = nid("bl");
  s += `<filter id="${blur}"><feGaussianBlur stdDeviation="3"/></filter><g filter="url(#${blur})" opacity=".45" stroke="#1a120c" stroke-width="5" fill="none">
    <polyline points="${pts([
      [0, H, 0],
      [0, H, 1],
      [W, H, 1],
      [W, H, 0],
    ])}"/>
    <polyline points="${pts([
      [0, 0, 0],
      [0, 0, 1],
      [W, 0, 1],
      [W, 0, 0],
    ])}" opacity=".6"/>
    <line x1="${bx0}" y1="${by0}" x2="${bx0}" y2="${by1}"/><line x1="${bx1}" y1="${by0}" x2="${bx1}" y2="${by1}"/></g>`;

  return s;
};

/** Ceiling lights + their floor pools. kind: down | pendant | tube | chandelier | bulb */
const lights = (R, kind, col, n = 4, depths = [0.25, 0.65]) => {
  const { P, f } = R;
  let s = "";

  for (const d of depths) {
    for (let i = 0; i < n; i += 1) {
      const px = ((i + 0.5) * W) / n;
      const [x, y] = P(px, 0, d);
      const sc = f(d);
      const [fx, fy] = P(px, H, d);
      s += glow(fx, fy, 60 * sc, 12 * sc, col, 0.35);

      if (kind === "down") {
        s += `<ellipse cx="${x}" cy="${y + 1.5 * sc}" rx="${7 * sc}" ry="${2 * sc}" fill="#FFFDF2"/>`;
        s += glow(x, y + 30 * sc, 40 * sc, 40 * sc, col, 0.22);
      } else if (kind === "tube") {
        s += `<rect x="${x - 34 * sc}" y="${y + 1}" width="${68 * sc}" height="${3.5 * sc}" rx="1.5" fill="#FFFFFF"/>`;
        s += glow(x, y + 8 * sc, 70 * sc, 26 * sc, col, 0.3);
      } else if (kind === "pendant" || kind === "bulb") {
        const ly = y + (kind === "bulb" ? 44 : 34) * sc;
        s += `<line x1="${x}" y1="${y}" x2="${x}" y2="${ly}" stroke="#1d1712" stroke-width="${1.3 * sc}"/>`;

        if (kind === "pendant") {
          s += `<path d="M${x - 11 * sc} ${ly + 9 * sc} L${x - 5 * sc} ${ly} L${x + 5 * sc} ${ly} L${x + 11 * sc} ${ly + 9 * sc}Z" fill="#2F3A33"/>`;
          s += glow(x, ly + 16 * sc, 36 * sc, 30 * sc, col, 0.4);
          s += `<ellipse cx="${x}" cy="${ly + 9 * sc}" rx="${8 * sc}" ry="${2.2 * sc}" fill="#FFF3C4"/>`;
        } else {
          s += glow(x, ly, 22 * sc, 22 * sc, col, 0.55);
          s += `<circle cx="${x}" cy="${ly}" r="${3.4 * sc}" fill="#FFE3A0"/>`;
        }
      } else if (kind === "chandelier") {
        const ly = y + 26 * sc;
        s += `<line x1="${x}" y1="${y}" x2="${x}" y2="${ly}" stroke="#B8923F" stroke-width="${1.2 * sc}"/>`;
        s += glow(x, ly + 8 * sc, 44 * sc, 34 * sc, col, 0.45);

        for (let k = -3; k <= 3; k += 1) {
          s += `<circle cx="${x + k * 5 * sc}" cy="${ly + (8 - Math.abs(k)) * sc}" r="${2 * sc}" fill="#FFF4D2"/>`;
        }

        s += `<path d="M${x - 16 * sc} ${ly + 2 * sc} Q${x} ${ly + 16 * sc} ${x + 16 * sc} ${ly + 2 * sc}" stroke="#E2C37A" stroke-width="${1.3 * sc}" fill="none"/>`;
      }
    }
  }

  return s;
};

/** Quads along a side wall: items(i, n) -> colour or null. side -1 left, 1 right. */
const sideRow = (R, side, py0, py1, d0, d1, n, colour, gap = 0.12) => {
  const { pts } = R;
  const x = side < 0 ? 0 : W;
  let s = "";

  for (let i = 0; i < n; i += 1) {
    const c = colour(i, n);

    if (!c) {
      continue;
    }

    const a = d0 + ((d1 - d0) * i) / n;
    const b = d0 + ((d1 - d0) * (i + 1 - gap)) / n;
    s += `<polygon points="${pts([
      [x, py0, a],
      [x, py0, b],
      [x, py1, b],
      [x, py1, a],
    ])}" fill="${c}"/>`;
  }

  return s;
};

const sideShelf = (R, side, py, d0, d1, col) => {
  const { pts } = R;
  const x = side < 0 ? 0 : W;
  const ix = side < 0 ? 26 : W - 26;

  return `<polygon points="${pts([
    [x, py, d0],
    [x, py, d1],
    [ix, py, d1],
    [ix, py, d0],
  ])}" fill="${shade(col, 0.1)}"/>
    <polygon points="${pts([
      [ix, py, d0],
      [ix, py, d1],
      [ix, py + 3, d1],
      [ix, py + 3, d0],
    ])}" fill="${shade(col, -0.3)}"/>`;
};

// ---------------------------------------------------------------- objects ---
const pick = (r, a) => a[Math.floor(r() * a.length)];

const GARMENTS = [
  "#C0392B",
  "#2E4A7D",
  "#E8C07D",
  "#6B8E4E",
  "#F4F1EA",
  "#D98BA0",
  "#3A3A3A",
  "#7B4F9E",
  "#E07B39",
  "#1F7A74",
  "#F2C94C",
  "#8E1B3A",
];

const SILK = [
  "#C2185B",
  "#E65100",
  "#6A1B9A",
  "#00897B",
  "#F9A825",
  "#1565C0",
  "#2E7D32",
  "#AD1457",
  "#D84315",
  "#4527A0",
  "#B71C1C",
  "#00695C",
];

const garment = (x, y, w, h, col) => {
  const g = lin(
    [
      [0, shade(col, 0.18)],
      [0.5, col],
      [1, shade(col, -0.35)],
    ],
    1,
    0
  );

  return `<defs>${g.def}</defs><path d="M${x + w / 2} ${y - 5} q-3 -4 0 -6" stroke="#777" stroke-width="1" fill="none"/>
    <path d="M${x} ${y + 3} Q${x + w / 2} ${y - 3} ${x + w} ${y + 3} L${x + w + 1.5} ${y + h} Q${x + w / 2} ${y + h + 2} ${x - 1.5} ${y + h}Z" fill="${g.url}"/>
    <path d="M${x + w * 0.35} ${y + 6} L${x + w * 0.3} ${y + h}" stroke="${shade(col, -0.4)}" stroke-width="1" opacity=".5"/>`;
};

const rack = (x0, x1, y, r, hMin = 38, hMax = 58, pal = GARMENTS) => {
  let s = `<rect x="${x0 - 4}" y="${y - 3}" width="${x1 - x0 + 8}" height="3" fill="#A8A29A"/>`;

  for (let x = x0; x < x1 - 6; x += 7 + r() * 3) {
    s += garment(x, y, 9 + r() * 3, hMin + r() * (hMax - hMin), pick(r, pal));
  }

  return s;
};

const folded = (x, y, w, h, col, border) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${col}"/><rect x="${x}" y="${y}" width="${w}" height="${Math.max(1, h * 0.22)}" fill="${shade(col, 0.28)}"/>${border ? `<rect x="${x}" y="${y + h - 1.6}" width="${w}" height="1.6" fill="${border}"/>` : ""}`;

const plant = (x, y, s = 1, pot = "#B8612E") => {
  let out = `<path d="M${x - 8 * s} ${y - 16 * s} h${16 * s} l-${2 * s} ${16 * s} h-${12 * s}z" fill="${pot}"/>`;
  const leaves = ["#4F8A3C", "#3E7432", "#6BA24C"];

  for (let k = 0; k < 7; k += 1) {
    const a = -Math.PI / 2 + (k - 3) * 0.38;
    const l = (22 + (k % 3) * 6) * s;
    out += `<path d="M${x} ${y - 16 * s} Q${x + Math.cos(a) * l * 0.6 - 4} ${y - 16 * s + Math.sin(a) * l * 0.6} ${x + Math.cos(a) * l} ${y - 16 * s + Math.sin(a) * l}" stroke="${leaves[k % 3]}" stroke-width="${4 * s}" stroke-linecap="round" fill="none"/>`;
  }

  return out;
};

const bistroTable = (x, y, w, col = "#3B2418", top = "#6E4A34") =>
  `<ellipse cx="${x}" cy="${y}" rx="${w / 2}" ry="${w * 0.07}" fill="${shade(top, 0.15)}"/><rect x="${x - w / 2}" y="${y}" width="${w}" height="3" fill="${shade(top, -0.3)}"/>
    <rect x="${x - 2}" y="${y + 3}" width="4" height="${256 - y - 6}" fill="${col}"/><ellipse cx="${x}" cy="253" rx="${w * 0.25}" ry="2.5" fill="${col}"/>`;

const chairBack = (x, y, s, col) =>
  `<g transform="translate(${x},${y}) scale(${s})"><rect x="-12" y="-48" width="24" height="30" rx="3" fill="${col}"/><rect x="-12" y="-20" width="3" height="20" fill="${shade(col, -0.3)}"/><rect x="9" y="-20" width="3" height="20" fill="${shade(col, -0.3)}"/><rect x="-14" y="-22" width="28" height="4" fill="${shade(col, 0.2)}"/></g>`;

const cup = (x, y, col = "#F4F1EA") =>
  `<path d="M${x - 4} ${y - 7} h8 l-1 7 h-6z" fill="${col}"/><ellipse cx="${x}" cy="${y - 7}" rx="4" ry="1.2" fill="#6B4028"/>`;

/** Glass display counter across [x0, x1], top at yt, contents(x0, x1, yGlassTop, yGlassBottom). */
const glassCounter = (
  x0,
  x1,
  yt,
  base,
  contents = () => "",
  glassTint = "#DDF0F4"
) => {
  const gl = lin([
    [0, glassTint, 0.55],
    [1, glassTint, 0.15],
  ]);

  const yb = 256;
  const gBottom = yt + (yb - yt) * 0.52;

  let s = sbox(x0, gBottom, x1 - x0, yb - gBottom, base, {
    dark: -0.3,
    lit: 0.12,
  });

  s += `<rect x="${x0}" y="${yt}" width="${x1 - x0}" height="${gBottom - yt}" fill="${shade(base, 0.55)}" opacity=".35"/>`;
  s += contents(x0 + 3, x1 - 3, yt + 3, gBottom - 2);
  s += `<defs>${gl.def}</defs><rect x="${x0}" y="${yt}" width="${x1 - x0}" height="${gBottom - yt}" fill="${gl.url}"/>`;
  s += `<rect x="${x0 - 1}" y="${yt - 2}" width="${x1 - x0 + 2}" height="3" fill="#E8EEF0"/>`;
  s += `<path d="M${x0 + 8} ${yt + 3} L${x0 + 22} ${gBottom - 3}" stroke="#fff" stroke-width="3" opacity=".35"/>`;
  s += `<rect x="${x0}" y="${gBottom}" width="${x1 - x0}" height="2" fill="${shade(base, -0.4)}"/>`;
  s += `<rect x="${x0}" y="${yb - 5}" width="${x1 - x0}" height="5" fill="${shade(base, -0.55)}"/>`;

  return s;
};

const bottles = (x0, x1, y, r, pal, h0 = 14) => {
  let s = "";

  for (let x = x0; x < x1 - 4; x += 6 + r() * 2) {
    const h = h0 + r() * 8;
    const c = pick(r, pal);
    s += `<rect x="${x}" y="${y - h}" width="4.5" height="${h}" rx="1.3" fill="${c}"/><rect x="${x + 1.2}" y="${y - h - 4}" width="2" height="5" fill="${shade(c, -0.3)}"/><rect x="${x + 0.6}" y="${y - h + 2}" width="1" height="${h - 4}" fill="#fff" opacity=".35"/>`;
  }

  return s;
};

const spines = (x0, x1, y, r, hMin = 14, hMax = 22) => {
  const pal = [
    "#8E1B3A",
    "#2E4A7D",
    "#E8C07D",
    "#3F6B3A",
    "#C0392B",
    "#F2EDE3",
    "#1F3556",
    "#D98A2B",
    "#5A3D6E",
    "#2A6F6A",
    "#B8A58A",
  ];

  let s = "";

  for (let x = x0; x < x1 - 2;) {
    const w = 2.5 + r() * 3.5;
    const h = hMin + r() * (hMax - hMin);
    const c = pick(r, pal);
    const lean = r() < 0.05 ? 3 : 0;
    s += `<path d="M${x} ${y} L${x + lean} ${y - h} h${w} L${x + w} ${y}Z" fill="${c}"/><rect x="${x}" y="${y - h * 0.7}" width="${w}" height="1.2" fill="${shade(c, 0.5)}" opacity=".7"/>`;
    x += w + 0.4;
  }

  return s;
};

// ------------------------------------------------------------ the kinds ---
// back(r, R) -> inner svg on an opaque room; fg(r) -> transparent foreground.
const K = {};

K.cafe = {
  back(r, R) {
    let s = "";
    // exposed brick back wall + shelves + chalkboard + counter
    s += R.depth(
      1,
      (() => {
        let b = "";

        for (let row = 0; row < 26; row += 1) {
          for (let c = 0; c < 20; c += 1) {
            const x = c * 27 + (row % 2) * 13;
            b += `<rect x="${x}" y="${row * 10}" width="25" height="8.5" fill="${mix("#B8643F", "#8A4A30", r())}" opacity=".55"/>`;
          }
        }

        b += `<rect x="40" y="40" width="130" height="80" rx="3" fill="#26282A" stroke="#7A5234" stroke-width="6"/>`;

        for (let i = 0; i < 6; i += 1) {
          b += `<path d="M56 ${56 + i * 10} h${40 + r() * 60}" stroke="#F4F1EA" stroke-width="3" opacity=".75" stroke-linecap="round"/>`;
        }

        b += `<path d="M130 60 q10 -10 20 0 q-10 10 -20 0" stroke="#F2A541" stroke-width="2.5" fill="none"/>`;

        for (const sy of [64, 104]) {
          b += `<rect x="290" y="${sy}" width="200" height="5" fill="#5A3622"/>`;
          b += bottles(
            296,
            486,
            sy,
            r,
            ["#C98E5E", "#6B4028", "#E8C07D", "#7FA56A", "#F4F1EA"],
            10
          );
        }

        b += plant(470, 64, 0.7);
        // counter with espresso machine and barista
        b += randomPerson(360, 214, 150, 11, {
          arm: "out",
          dress: "tee",
          top: "#2F3A33",
        });
        b += sbox(250, 170, 262, 86, "#5A3622", { top: 5 });
        b += sbox(300, 142, 70, 28, "#B9C0C4", { lit: 0.4 });
        b += `<rect x="306" y="148" width="58" height="8" fill="#3A3A3A"/><rect x="316" y="160" width="6" height="8" fill="#222"/><rect x="346" y="160" width="6" height="8" fill="#222"/>`;
        b += `<rect x="400" y="150" width="60" height="20" fill="#E9F3F4" opacity=".6"/>`;

        for (let i = 0; i < 5; i += 1) {
          b += `<ellipse cx="${408 + i * 11}" cy="164" rx="5" ry="3" fill="${pick(r, ["#C98E5E", "#E8C07D", "#8B5E3C"])}"/>`;
        }

        return b;
      })()
    );
    s += sideRow(
      R,
      -1,
      60,
      110,
      0.15,
      0.85,
      3,
      (i) => ["#E8C07D", "#7FA56A", "#D9A441"][i]
    );
    s += sideRow(R, 1, 50, 100, 0.2, 0.8, 2, (i) => ["#F2EDE3", "#C0392B"][i]);
    s += R.depth(
      0.55,
      `${bistroTable(120, 190, 60)}${randomPerson(95, 256, 150, 3, { pose: "sit" })}${randomPerson(148, 256, 150, 4, { pose: "sit", side: -1 })}${cup(112, 190)}${cup(128, 190)}`
    );
    s += lights(R, "pendant", "#FFD890", 4, [0.3, 0.7]);

    return s;
  },
  fg(_r) {
    let s = "";
    s += randomPerson(78, 256, 145, 21, { pose: "sit", side: 1 });
    s += randomPerson(152, 256, 145, 22, {
      arm: "phone",
      pose: "sit",
      side: -1,
    });
    s += bistroTable(115, 196, 92);
    s += cup(100, 196) + cup(126, 196, "#E8C07D");
    s += `<path d="M110 196 h14 v-3 h-14z" fill="#F4E3C0"/>`;
    s += randomPerson(345, 256, 145, 23, { chair: "none", pose: "backsit" });
    s += chairBack(345, 256, 1.25, "#2F3A33");
    s += bistroTable(395, 196, 86);
    s += randomPerson(430, 256, 145, 24, { pose: "sit", side: -1 });
    s += cup(385, 196) + cup(405, 196);
    s += plant(500, 256, 1.5, "#7A4A2C");

    return s;
  },
  room: {
    back: "#A45A3A",
    ceil: "#4A3222",
    floor: "#8A5A3A",
    floorKind: "wood",
    floorLines: 0.3,
    floorStep: 22,
    k: 0.62,
    side: "#B06A45",
  },
};

const mann = (x, col, dress = true) =>
  `<g transform="translate(${x},256)"><rect x="-1.5" y="-40" width="3" height="40" fill="#555"/><rect x="-14" y="-3" width="28" height="3" fill="#555"/><path d="M-15 -128 Q0 -136 15 -128 L${dress ? 24 : 16} ${dress ? -42 : -80} L${dress ? -24 : -16} ${dress ? -42 : -80}Z" fill="${col}"/><path d="M-15 -128 Q0 -136 15 -128 L${dress ? 24 : 16} ${dress ? -42 : -80}" stroke="${shade(col, -0.35)}" stroke-width="4" fill="none" opacity=".5"/><ellipse cx="0" cy="-146" rx="9" ry="11" fill="#ECE4D8"/><rect x="-3" y="-136" width="6" height="8" fill="#DDD2C2"/></g>`;

K.boutique = {
  back(r, R) {
    let s = R.depth(
      1,
      `${rack(30, 230, 70, r)}${rack(290, 480, 70, r)}
      <rect x="236" y="30" width="48" height="190" fill="#E8DCC6"/><rect x="242" y="36" width="36" height="150" fill="#CFE0E6" opacity=".8"/>
      ${[0, 1, 2].map((row) => `<rect x="30" y="${150 + row * 22}" width="200" height="3" fill="#B38F66"/>${Array.from({ length: 9 }, (_, i) => folded(34 + i * 21, 150 + row * 22 - 10, 18, 10, pick(r, GARMENTS))).join("")}`).join("")}
      ${[0, 1, 2].map((row) => `<rect x="290" y="${150 + row * 22}" width="190" height="3" fill="#B38F66"/>${Array.from({ length: 9 }, (_, i) => folded(294 + i * 20, 150 + row * 22 - 10, 17, 10, pick(r, GARMENTS))).join("")}`).join("")}`
    );

    s += sideRow(R, -1, 50, 150, 0.1, 0.9, 10, () => pick(r, GARMENTS), 0.35);
    s += sideRow(R, 1, 50, 150, 0.1, 0.9, 10, () => pick(r, GARMENTS), 0.35);
    // mannequins mid-room + shopper
    s += R.depth(
      0.6,
      `${mann(170, "#B0306A")}${mann(215, "#2E4A7D", false)}${randomPerson(330, 256, 150, 31, { arm: "out", side: -1 })}`
    );
    s += R.depth(
      0.35,
      randomPerson(420, 256, 150, 32, {
        arm: "carry",
        bag: "#E9C46A",
        pose: "walk",
      })
    );
    s += lights(R, "down", "#FFF3D6", 5, [0.2, 0.5, 0.8]);

    return s;
  },
  fg(r) {
    let s = "";
    s += `<rect x="40" y="148" width="4" height="108" fill="#8F8A84"/><rect x="200" y="148" width="4" height="108" fill="#8F8A84"/>`;
    s += rack(36, 208, 152, r, 50, 72);
    s += `<rect x="30" y="252" width="184" height="4" fill="#6F6A64"/>`;
    s += sbox(300, 206, 120, 50, "#8B5E3C", { top: 4 });

    for (let i = 0; i < 5; i += 1) {
      s += folded(306 + i * 22, 190, 20, 12, pick(r, GARMENTS));
      s += folded(306 + i * 22, 178, 20, 12, pick(r, GARMENTS));
    }

    s += randomPerson(262, 256, 150, 41, {
      arm: "carry",
      bag: "#C0392B",
      side: 1,
    });
    s += randomPerson(470, 256, 148, 42, { side: -1 });

    return s;
  },
  room: {
    back: "#F6EEE0",
    ceil: "#F4EEE4",
    floor: "#C9A77E",
    floorKind: "wood",
    floorLines: 0.25,
    floorStep: 26,
    k: 0.64,
    side: "#EFE4D2",
  },
};

K.sarees = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="20" y="20" width="472" height="150" fill="#8A5A2E"/>`;

        for (let row = 0; row < 7; row += 1) {
          for (let c = 0; c < 12; c += 1) {
            const x = 26 + c * 39;
            const y = 26 + row * 20.5;
            b += `<rect x="${x}" y="${y}" width="35" height="17" fill="#5A3A1E"/>`;

            for (let k = 0; k < 3; k += 1) {
              b += folded(
                x + 1.5,
                y + 1.5 + k * 5,
                32,
                5,
                pick(r, SILK),
                "#E7C35A"
              );
            }
          }
        }

        // draped saree held up by the salesman
        const c1 = pick(r, SILK);

        const g = lin(
          [
            [0, shade(c1, 0.3)],
            [0.4, c1],
            [0.7, shade(c1, -0.3)],
            [1, shade(c1, 0.1)],
          ],
          1,
          0
        );

        b += `<defs>${g.def}</defs><path d="M200 120 Q260 108 320 120 L330 230 Q260 240 190 230Z" fill="${g.url}"/><path d="M190 222 Q260 232 330 222 L330 230 Q260 240 190 230Z" fill="#E7C35A"/>`;
        b += person(260, 250, 150, {
          arm: "up",
          bottom: "#F2EDE3",
          dress: "shirt",
          seed: 51,
          top: "#F2EDE3",
        });
        b += `<rect x="0" y="200" width="512" height="56" fill="#FBF8F0"/><rect x="0" y="200" width="512" height="3" fill="#E6DFCF"/>`;

        return b;
      })()
    );

    s += sideRow(R, -1, 30, 150, 0.05, 0.95, 14, () => pick(r, SILK), 0.1);
    s += sideRow(R, 1, 30, 150, 0.05, 0.95, 14, () => pick(r, SILK), 0.1);
    s += R.depth(
      0.5,
      `${person(120, 256, 150, { accent: "#F9A825", dress: "saree", pose: "sit", seed: 52, style: "bun", top: "#1565C0" })}${person(400, 256, 150, { bottom: "#F2EDE3", dress: "kurta", pose: "sit", seed: 53, style: "long", top: "#D98BA0" })}`
    );
    s += lights(R, "chandelier", "#FFE6A8", 3, [0.35, 0.75]);

    return s;
  },
  fg(r) {
    let s = sbox(0, 196, 512, 60, "#F4F0E6", {
      dark: -0.15,
      lit: 0.05,
      top: 3,
    });

    // sarees unfolded across the counter in overlapping fans
    for (let i = 0; i < 9; i += 1) {
      const x = 20 + i * 54 + r() * 10;
      const c = pick(r, SILK);

      const g = lin(
        [
          [0, shade(c, 0.25)],
          [1, shade(c, -0.25)],
        ],
        1,
        1
      );

      s += `<defs>${g.def}</defs><path d="M${x} 196 Q${x + 25} ${186 - r() * 8} ${x + 60} 196 L${x + 64} 238 L${x - 4} 238Z" fill="${g.url}"/><path d="M${x - 4} 232 L${x + 64} 232 L${x + 64} 238 L${x - 4} 238Z" fill="#E7C35A"/>`;
    }

    s += person(140, 256, 150, {
      accent: "#F4C95D",
      dress: "saree",
      pose: "back",
      seed: 61,
      style: "bun",
      top: "#2E7D32",
    });
    s += person(330, 256, 150, {
      bottom: "#F2EDE3",
      dress: "kurta",
      pose: "back",
      seed: 62,
      style: "long",
      top: "#E07B39",
    });

    return s;
  },
  room: {
    back: "#F1DFA9",
    ceil: "#F2E8CF",
    floor: "#F4F0E6",
    floorKind: "plain",
    k: 0.66,
    side: "#EAD7A6",
  },
};

const screen = (x, y, w, h, seed) => {
  const q = rng(seed);
  const sky = pick(q, ["#2E7BC6", "#7A4DFF", "#FF7A59", "#1F9E77", "#12303F"]);

  const g = lin([
    [0, shade(sky, 0.35)],
    [1, sky],
  ]);

  return `<defs>${g.def}</defs><rect x="${x - 2}" y="${y - 2}" width="${w + 4}" height="${h + 4}" fill="#101418"/><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${g.url}"/>
        <path d="M${x} ${y + h} L${x + w * 0.35} ${y + h * (0.4 + q() * 0.3)} L${x + w * 0.6} ${y + h * 0.75} L${x + w * 0.8} ${y + h * 0.5} L${x + w} ${y + h}Z" fill="${pick(q, ["#44D17A", "#FFC83D", "#1B5E20", "#F4F1EA"])}" opacity=".75"/>
        <circle cx="${x + w * 0.75}" cy="${y + h * 0.3}" r="${h * 0.14}" fill="#FFF3C4" opacity=".8"/>`;
};

K.electronics = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="0" y="0" width="512" height="26" fill="#0E4C92"/><rect x="0" y="26" width="512" height="4" fill="#F2A413"/>`;

        for (let row = 0; row < 2; row += 1) {
          for (let c = 0; c < 5; c += 1) {
            b += screen(24 + c * 96, 44 + row * 66, 84, 50, row * 5 + c + 7);
          }
        }

        b += `<rect x="16" y="178" width="480" height="4" fill="#9AA3AB"/>`;

        return b;
      })()
    );

    // appliances down the side walls
    s += sideRow(
      R,
      -1,
      96,
      256,
      0.08,
      0.92,
      6,
      (i) => (i % 2 ? "#E9ECEF" : "#C9CED3"),
      0.08
    );
    s += sideRow(
      R,
      1,
      150,
      256,
      0.08,
      0.92,
      7,
      (i) => (i % 3 ? "#F4F6F8" : "#B8BEC4"),
      0.08
    );
    s += sideRow(R, 1, 180, 205, 0.08, 0.92, 7, () => "#4A5058", 0.5);
    s += R.depth(
      0.55,
      `${randomPerson(200, 256, 150, 71, { arm: "out", dress: "shirt", top: "#0E4C92" })}${randomPerson(290, 256, 150, 72, { side: -1 })}`
    );
    s += lights(R, "tube", "#EAF4FF", 3, [0.2, 0.5, 0.8]);
    // glossy floor reflection of the TV wall
    s += `<rect x="130" y="222" width="252" height="10" fill="#7FB6E6" opacity=".18"/>`;

    return s;
  },
  fg(r) {
    let s = sbox(40, 206, 170, 50, "#FFFFFF", { top: 4 });

    for (let i = 0; i < 3; i += 1) {
      const x = 52 + i * 52;
      s += `<path d="M${x} 204 l6 -26 h34 l-6 26z" fill="#1C1F24"/><path d="M${x + 7} 200 l5 -19 h28 l-5 19z" fill="${pick(r, ["#2EC5FF", "#7A4DFF", "#44D17A"])}" opacity=".85"/><rect x="${x - 3}" y="203" width="44" height="3" fill="#9AA3AB"/>`;
    }

    s += `<rect x="320" y="120" width="150" height="90" fill="#101418"/><rect x="326" y="126" width="138" height="78" fill="#2E7BC6"/><path d="M326 204 L380 150 L420 186 L464 160 L464 204Z" fill="#7FD1FF" opacity=".6"/><rect x="390" y="210" width="10" height="20" fill="#333"/><rect x="360" y="228" width="70" height="28" fill="#E9ECEF"/>`;
    s += randomPerson(262, 256, 150, 81, {
      arm: "out",
      dress: "shirt",
      side: 1,
      top: "#0E4C92",
    });

    return s;
  },
  room: {
    back: "#F2F5F8",
    ceil: "#EEF2F5",
    floor: "#D9DEE3",
    floorKind: "tile",
    floorLines: 0.25,
    floorStep: 60,
    k: 0.6,
    side: "#E6EBEF",
  },
};

K.mobiles = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="0" y="0" width="512" height="256" fill="#FFD84D"/><rect x="0" y="0" width="512" height="30" fill="#D6202B"/>`;
        b += `<rect x="170" y="44" width="172" height="120" rx="6" fill="#FFFFFF"/>${glow(256, 104, 110, 80, "#FFFFFF", 0.5)}`;
        b += `<g transform="translate(226,54) rotate(-8)"><rect width="46" height="94" rx="7" fill="#15171A"/><rect x="3" y="5" width="40" height="84" rx="4" fill="#7A4DFF"/><circle cx="30" cy="30" r="14" fill="#FF7AA2" opacity=".8"/></g>`;

        // accessory hooks full of cases
        for (const [x0, x1] of [
          [20, 160],
          [352, 492],
        ]) {
          for (let row = 0; row < 5; row += 1) {
            for (let x = x0; x < x1; x += 14) {
              b += `<rect x="${x}" y="${46 + row * 28}" width="10" height="20" rx="2" fill="${pick(r, ["#2EC5FF", "#FF7AA2", "#44D17A", "#15171A", "#F2F2EE", "#FFC83D", "#7A4DFF"])}"/><rect x="${x + 3}" y="${43 + row * 28}" width="4" height="3" fill="#888"/>`;
            }
          }
        }

        return b;
      })()
    );

    s += sideRow(R, -1, 150, 256, 0.1, 0.9, 1, () => "#F2F2EE");
    s += sideRow(R, -1, 150, 175, 0.1, 0.9, 5, () => "#BFE6F2", 0.05);
    s += R.depth(
      0.6,
      `${randomPerson(100, 256, 150, 91, { arm: "out", dress: "tee", top: "#D6202B" })}${randomPerson(380, 256, 150, 92, { arm: "phone", side: -1 })}`
    );
    s += lights(R, "tube", "#FFFFFF", 3, [0.15, 0.45, 0.8]);

    return s;
  },
  fg(r) {
    const phones = (x0, x1, y0) => {
      let t = "";

      for (let x = x0 + 4; x < x1 - 10; x += 18) {
        t += `<rect x="${x}" y="${y0 + 4}" width="10" height="18" rx="2" fill="#15171A"/><rect x="${x + 1.2}" y="${y0 + 6}" width="7.6" height="14" fill="${pick(r, ["#2EC5FF", "#7A4DFF", "#FF7AA2", "#44D17A"])}" opacity=".85"/>`;
      }

      return t;
    };

    let s = glassCounter(20, 300, 190, "#F2F2EE", phones);
    s += person(160, 256, 150, {
      arm: "out",
      bottom: "#2B2F3A",
      pose: "back",
      seed: 101,
      top: "#2E4A7D",
    });
    s += glassCounter(360, 512, 200, "#D6202B", phones);

    return s;
  },
  room: {
    back: "#FFD84D",
    ceil: "#FFFFFF",
    floor: "#E9E6E0",
    floorKind: "tile",
    floorLines: 0.2,
    floorStep: 56,
    k: 0.58,
    side: "#F7F4EC",
  },
};

const trays = (x0, x1, y0, y1) => {
  let t = "";

  for (let x = x0 + 4; x < x1 - 20; x += 30) {
    t += `<rect x="${x}" y="${y1 - 12}" width="26" height="10" fill="#5A1420"/><path d="M${x + 3} ${y1 - 9} q10 8 20 0" stroke="#F2C14E" stroke-width="2.5" fill="none"/><circle cx="${x + 13}" cy="${y1 - 5}" r="1.6" fill="#44D17A"/>`;
  }

  return t + glow((x0 + x1) / 2, y1 - 8, (x1 - x0) / 2, 14, "#FFE6A8", 0.4);
};

K.jewellery = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="0" y="0" width="512" height="18" fill="#C9A15A"/>`;

        for (let c = 0; c < 5; c += 1) {
          const x = 18 + c * 98;
          b += `<rect x="${x}" y="36" width="88" height="130" fill="#3A0C14" stroke="#C9A15A" stroke-width="3"/>${glow(x + 44, 90, 60, 70, "#FFE6A8", 0.35)}`;
          {
            const cx = x + 44;
            b += `<path d="M${cx - 26} 160 L${cx - 26} 122 Q${cx - 26} 104 ${cx - 9} 101 L${cx - 7} 74 Q${cx} 64 ${cx + 7} 74 L${cx + 9} 101 Q${cx + 26} 104 ${cx + 26} 122 L${cx + 26} 160Z" fill="#8E2230"/>`;
            b += `<path d="M${cx - 20} 100 Q${cx} 138 ${cx + 20} 100" stroke="#F2C14E" stroke-width="4" fill="none"/><path d="M${cx - 15} 104 Q${cx} 128 ${cx + 15} 104" stroke="#FFE08A" stroke-width="2.5" fill="none" stroke-dasharray="2.5 2"/><path d="M${cx - 5} 124 l5 9 l5 -9z" fill="#D6202B"/>`;

            for (let q = 0; q < 4; q += 1) {
              b += `<ellipse cx="${x + 14 + q * 20}" cy="158" rx="8" ry="3" fill="none" stroke="#F2C14E" stroke-width="2"/>`;
            }
          }
        }

        b += `<rect x="0" y="176" width="512" height="80" fill="#4A0E18"/>`;

        return b;
      })()
    );

    s += R.depth(
      0.7,
      `${randomPerson(150, 256, 150, 111, { dress: "shirt", top: "#1F1F2A" })}${randomPerson(360, 256, 150, 112, { arm: "out", dress: "shirt", side: -1, top: "#1F1F2A" })}`
    );
    s += sideRow(R, -1, 40, 160, 0.1, 0.9, 4, () => "#3A0C14", 0.15);
    s += sideRow(R, 1, 40, 160, 0.1, 0.9, 4, () => "#CFE0E6", 0.15);
    s += lights(R, "chandelier", "#FFE6A8", 3, [0.3, 0.7]);

    return s;
  },
  fg(_r) {
    let s = glassCounter(0, 512, 184, "#5A1420", trays, "#FFF4DA");
    s += `<rect x="0" y="182" width="512" height="3" fill="#C9A15A"/>`;
    s += person(130, 256, 150, {
      accent: "#AD1457",
      dress: "saree",
      pose: "back",
      seed: 121,
      style: "bun",
      top: "#F9A825",
    });
    s += person(200, 256, 150, {
      dress: "shirt",
      pose: "back",
      seed: 122,
      style: "short",
      top: "#F2EDE3",
    });
    s += person(400, 256, 150, {
      bottom: "#F2EDE3",
      dress: "kurta",
      pose: "back",
      seed: 123,
      style: "long",
      top: "#00897B",
    });

    return s;
  },
  room: {
    back: "#7A1F2B",
    ceil: "#5A1420",
    floor: "#8E2230",
    floorKind: "plain",
    k: 0.62,
    side: "#6E1A26",
  },
};

const tray = (x, y, w, c, sweet) => {
  let t = `<rect x="${x}" y="${y}" width="${w}" height="6" fill="#C9CFD2"/>`;

  for (let k = 0; k < 7; k += 1) {
    const px = x + 4 + (k % 4) * (w / 4.4);
    const py = y - 3 - Math.floor(k / 4) * 5;

    if (sweet === "diamond") {
      t += `<path d="M${px} ${py} l5 -4 l5 4 l-5 4z" fill="${c}"/><path d="M${px + 2} ${py - 1} l3 -2" stroke="#fff" opacity=".6"/>`;
    } else if (sweet === "coil") {
      t += `<circle cx="${px + 5}" cy="${py}" r="4.5" fill="none" stroke="${c}" stroke-width="2.4"/>`;
    } else {
      t += `<ellipse cx="${px + 5}" cy="${py}" rx="5.5" ry="4" fill="${c}"/><ellipse cx="${px + 4}" cy="${py - 1.5}" rx="2" ry="1" fill="#fff" opacity=".4"/>`;
    }
  }

  return t;
};

K.sweets = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="0" y="0" width="512" height="30" fill="#C1121F"/><path d="M0 30 h512" stroke="#F2A413" stroke-width="4"/>`;

        for (let row = 0; row < 3; row += 1) {
          b += `<rect x="20" y="${76 + row * 34}" width="472" height="4" fill="#9B6B3E"/>`;

          for (let x = 26; x < 480; x += 30) {
            const c = pick(r, [
              "#C1121F",
              "#F2A413",
              "#FFFFFF",
              "#2E7D32",
              "#E86A33",
              "#F7D774",
            ]);

            b += `<rect x="${x}" y="${52 + row * 34}" width="26" height="24" fill="${c}"/><rect x="${x}" y="${52 + row * 34}" width="26" height="5" fill="${shade(c, 0.35)}"/><rect x="${x + 8}" y="${60 + row * 34}" width="10" height="8" fill="${shade(c, -0.3)}" opacity=".5"/>`;
          }
        }

        b += `<rect x="30" y="160" width="452" height="96" fill="#D9DEE3"/>`;

        return b;
      })()
    );

    s += R.depth(
      0.85,
      `${person(130, 256, 150, { arm: "out", seed: 131, style: "cap", top: "#F2EDE3" })}${person(300, 256, 150, { seed: 132, side: -1, style: "cap", top: "#F2EDE3" })}${sbox(40, 190, 432, 66, "#BFC6CC", { top: 4 })}`
    );
    s += R.depth(
      0.45,
      `${randomPerson(420, 256, 150, 133, { arm: "carry", bag: "#C1121F" })}`
    );
    s += sideRow(
      R,
      1,
      60,
      150,
      0.1,
      0.9,
      6,
      () => pick(r, ["#C1121F", "#F2A413", "#2E7D32"]),
      0.3
    );
    s += lights(R, "tube", "#FFFFFF", 3, [0.2, 0.6]);

    return s;
  },
  fg(r) {
    const fill = (x0, x1, y0, y1) => {
      let t = "";

      const kinds = [
        ["#E8A317", "block"],
        ["#F2F0E6", "diamond"],
        ["#E86A33", "coil"],
        ["#6B3A1E", "ball"],
        ["#7FB24A", "diamond"],
        ["#F7D774", "block"],
        ["#E7A1B3", "ball"],
        ["#C98E5E", "ball"],
      ];

      let i = 0;

      for (let x = x0; x < x1 - 50; x += 56) {
        const [c, sh] = kinds[i % kinds.length];
        i += 1;
        t += tray(x, y1 - 24, 50, c, sh);
        t += tray(x, y1 - 4, 50, pick(r, kinds)[0], pick(r, kinds)[1]);
      }

      return t;
    };

    return (
      person(300, 256, 150, {
        arm: "out",
        seed: 141,
        style: "cap",
        top: "#F2EDE3",
      }) + glassCounter(10, 502, 168, "#C9CFD2", fill, "#EAF6F8")
    );
  },
  room: {
    back: "#FFF3DC",
    ceil: "#FBF7EE",
    floor: "#E7E2D8",
    floorKind: "tile",
    floorLines: 0.3,
    floorStep: 48,
    k: 0.6,
    side: "#F4EAD6",
  },
};

K.bakery = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="0" y="0" width="512" height="256" fill="#F3D9A8"/>`;

        for (let row = 0; row < 4; row += 1) {
          const y = 60 + row * 36;
          b += `<rect x="30" y="${y}" width="452" height="6" fill="#8B5E3C"/>`;

          for (let x = 36; x < 474; x += 22 + r() * 6) {
            const c = pick(r, ["#C98E5E", "#B5651D", "#E0A85E", "#8B5E3C"]);
            b +=
              row < 2
                ? `<ellipse cx="${x + 9}" cy="${y - 7}" rx="11" ry="7" fill="${c}"/><path d="M${x + 3} ${y - 9} l4 -3 M${x + 9} ${y - 10} l4 -3" stroke="${shade(c, 0.4)}" stroke-width="1.5"/>`
                : `<circle cx="${x + 6}" cy="${y - 6}" r="6" fill="${c}"/><circle cx="${x + 5}" cy="${y - 8}" r="2" fill="${shade(c, 0.4)}"/>`;
          }
        }

        b += `<rect x="190" y="12" width="132" height="36" rx="4" fill="#3A2A20"/><path d="M204 26 h60 M204 36 h90" stroke="#F4F1EA" stroke-width="3" opacity=".8"/>`;

        return b;
      })()
    );

    s += R.depth(
      0.75,
      `${sbox(60, 196, 392, 60, "#8B5E3C", { top: 4 })}${person(260, 196, 110, { arm: "out", seed: 151, style: "cap", top: "#F2EDE3" })}`
    );
    s += R.depth(0.4, randomPerson(90, 256, 150, 152, { side: 1 }));
    s += lights(R, "pendant", "#FFE3A8", 4, [0.35, 0.7]);

    return s;
  },
  fg(r) {
    const cakes = (x0, x1, y0, y1) => {
      let t = "";

      for (let x = x0 + 4; x < x1 - 30; x += 40) {
        const c = pick(r, [
          "#F4B6C2",
          "#6B3A1E",
          "#FFF3D6",
          "#E8C07D",
          "#C8E6C9",
        ]);

        t += `<rect x="${x}" y="${y1 - 22}" width="30" height="20" rx="2" fill="${c}"/><rect x="${x}" y="${y1 - 14}" width="30" height="3" fill="${shade(c, -0.3)}"/><path d="M${x} ${y1 - 22} q7 -4 15 0 q7 -4 15 0" fill="${shade(c, 0.4)}"/><circle cx="${x + 15}" cy="${y1 - 25}" r="2.5" fill="#C1121F"/>`;
      }

      return t;
    };

    return (
      glassCounter(20, 330, 180, "#8B5E3C", cakes, "#FFF8EA") +
      randomPerson(420, 256, 150, 161, {
        arm: "carry",
        bag: "#E8DCC2",
        side: -1,
      })
    );
  },
  room: {
    back: "#F8E1B8",
    ceil: "#F8E7C8",
    floor: "#B8864F",
    floorKind: "wood",
    floorLines: 0.3,
    floorStep: 24,
    k: 0.62,
    side: "#F2D8A8",
  },
};

K.pharmacy = {
  back(r, R) {
    const boxes = (x0, x1, y) => {
      let t = "";

      for (let x = x0; x < x1 - 8; x += 9 + r() * 4) {
        const h = 10 + r() * 8;

        const c = pick(r, [
          "#FFFFFF",
          "#FFFFFF",
          "#F4F1EA",
          "#DCEFF8",
          "#FFF3D6",
        ]);

        t += `<rect x="${x}" y="${y - h}" width="8" height="${h}" fill="${c}"/><rect x="${x}" y="${y - h + 3}" width="8" height="2.5" fill="${pick(r, ["#2E7D32", "#1565C0", "#C1121F", "#F2A413", "#7B4F9E"])}"/>`;
      }

      return t;
    };

    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="0" y="0" width="512" height="28" fill="#1B8A4A"/>`;
        b += `<g transform="translate(256,14)"><rect x="-9" y="-3" width="18" height="6" fill="#fff"/><rect x="-3" y="-9" width="6" height="18" fill="#fff"/></g>`;

        for (let row = 0; row < 6; row += 1) {
          const y = 52 + row * 26;
          b += `<rect x="10" y="${y}" width="492" height="3" fill="#B8C4BE"/>${boxes(14, 498, y)}`;
        }

        return b;
      })()
    );

    s += sideRow(
      R,
      -1,
      40,
      200,
      0.05,
      0.95,
      16,
      () => pick(r, ["#FFFFFF", "#DCEFF8", "#F4F1EA"]),
      0.1
    );
    s += sideRow(
      R,
      1,
      40,
      200,
      0.05,
      0.95,
      16,
      () => pick(r, ["#FFFFFF", "#FFF3D6", "#E3F2E6"]),
      0.1
    );
    s += R.depth(
      0.7,
      `${person(200, 256, 150, { arm: "out", bottom: "#2B2F3A", dress: "coat", seed: 171, top: "#FAFAFA" })}${person(330, 256, 150, { bottom: "#2E7D32", dress: "kurta", seed: 172, side: -1, style: "bun", top: "#FAFAFA" })}${sbox(60, 206, 392, 50, "#DDE4E1", { top: 4 })}`
    );
    s += lights(R, "tube", "#F4FFF8", 3, [0.2, 0.55, 0.85]);

    return s;
  },
  fg() {
    let s = sbox(20, 200, 330, 56, "#E8EEEB", { top: 4 });
    s += `<rect x="20" y="198" width="330" height="4" fill="#1B8A4A"/>`;
    s += `<rect x="60" y="182" width="30" height="16" fill="#FFFFFF"/><rect x="100" y="186" width="18" height="12" fill="#DCEFF8"/><rect x="260" y="178" width="46" height="20" fill="#2B2F3A"/><rect x="264" y="181" width="38" height="12" fill="#7FD1FF"/>`;
    s += person(150, 256, 150, {
      dress: "shirt",
      pose: "back",
      seed: 181,
      top: "#C0392B",
    });
    s += person(215, 256, 150, {
      accent: "#F9A825",
      dress: "saree",
      pose: "back",
      seed: 182,
      style: "bun",
      top: "#6A1B9A",
    });
    s += person(440, 256, 150, {
      arm: "carry",
      bag: "#FFFFFF",
      seed: 183,
      side: -1,
    });

    return s;
  },
  room: {
    back: "#F4F8F6",
    ceil: "#F7FAF8",
    floor: "#E3E8E6",
    floorKind: "tile",
    floorLines: 0.25,
    floorStep: 56,
    k: 0.62,
    side: "#EEF3F0",
  },
};

K.books = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = "";

        for (let row = 0; row < 7; row += 1) {
          const y = 36 + row * 31;
          b += spines(8, 504, y, r, 16, 26);
          b += `<rect x="4" y="${y}" width="504" height="5" fill="#6B4028"/>`;
        }

        b += `<rect x="4" y="0" width="6" height="256" fill="#6B4028"/><rect x="170" y="0" width="6" height="256" fill="#6B4028"/><rect x="336" y="0" width="6" height="256" fill="#6B4028"/><rect x="502" y="0" width="6" height="256" fill="#6B4028"/>`;
        b += `<path d="M380 30 L360 256 M410 30 L390 256" stroke="#8B5E3C" stroke-width="4"/>${Array.from({ length: 8 }, (_, i) => `<path d="M${378 - i * 2.6} ${56 + i * 26} h30" stroke="#8B5E3C" stroke-width="3"/>`).join("")}`;

        return b;
      })()
    );

    // side-wall shelves of spines
    for (let row = 0; row < 5; row += 1) {
      s += sideRow(
        R,
        -1,
        40 + row * 36,
        64 + row * 36,
        0.05,
        0.95,
        18,
        () =>
          pick(r, [
            "#8E1B3A",
            "#2E4A7D",
            "#E8C07D",
            "#3F6B3A",
            "#C0392B",
            "#F2EDE3",
          ]),
        0.05
      );
      s += sideRow(
        R,
        1,
        40 + row * 36,
        64 + row * 36,
        0.05,
        0.95,
        18,
        () => pick(r, ["#1F3556", "#D98A2B", "#5A3D6E", "#2A6F6A", "#B8A58A"]),
        0.05
      );
    }

    s += R.depth(
      0.55,
      `${randomPerson(160, 256, 150, 191, { arm: "phone", side: 1 })}${randomPerson(300, 256, 150, 192, { pose: "back" })}`
    );
    s += lights(R, "pendant", "#FFD27A", 3, [0.35, 0.75]);

    return s;
  },
  fg(r) {
    const table = (x0, x1) => {
      let t = sbox(x0, 204, x1 - x0, 52, "#6B4028", { top: 4 });

      for (let x = x0 + 4; x < x1 - 16; x += 20) {
        let y = 202;

        for (let k = 0; k < 2 + Math.floor(r() * 3); k += 1) {
          const c = pick(r, [
            "#8E1B3A",
            "#2E4A7D",
            "#E8C07D",
            "#3F6B3A",
            "#C0392B",
            "#F2EDE3",
            "#1F3556",
            "#D98A2B",
          ]);

          t += `<rect x="${x + r() * 2}" y="${y - 5}" width="16" height="5" fill="${c}"/><rect x="${x}" y="${y - 5}" width="16" height="1.3" fill="#F4F1EA" opacity=".7"/>`;
          y -= 5;
        }
      }

      return t;
    };

    return `${table(20, 200)}${table(300, 470)}${randomPerson(250, 256, 150, 201, { arm: "out", side: -1 })}${randomPerson(490, 256, 150, 202, { pose: "back" })}`;
  },
  room: {
    back: "#4A2E1E",
    ceil: "#6E4A34",
    floor: "#7A5234",
    floorKind: "wood",
    floorLines: 0.35,
    floorStep: 20,
    k: 0.6,
    side: "#5A3A26",
  },
};

const chair = (x) =>
  `<g transform="translate(${x},256)"><rect x="-4" y="-40" width="8" height="40" fill="#8F959A"/><ellipse cx="0" cy="-2" rx="22" ry="3" fill="#8F959A"/><rect x="-24" y="-80" width="48" height="42" rx="6" fill="#1D1F24"/><rect x="-20" y="-120" width="40" height="44" rx="8" fill="#2A2D33"/></g>`;

const chairWith = (x, seed) =>
  `<g transform="translate(${x},256)"><rect x="-5" y="-50" width="10" height="50" fill="#9AA0A5"/><ellipse cx="0" cy="-3" rx="30" ry="4" fill="#9AA0A5"/></g>${person(x, 206, 120, { bottom: "#7F8A92", pose: "back", seed, style: seed % 2 ? "long" : "short", top: "#7F8A92" })}<rect x="${x - 34}" y="170" width="68" height="40" rx="8" fill="#1D1F24"/><rect x="${x - 30}" y="120" width="60" height="54" rx="10" fill="#26292F"/><ellipse cx="${x}" cy="118" rx="12" ry="13" fill="#1B130F"/>`;

K.salon = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = "";

        for (let c = 0; c < 4; c += 1) {
          const x = 30 + c * 118;
          b += `<rect x="${x}" y="40" width="96" height="120" rx="6" fill="#D5E6EE"/><rect x="${x + 6}" y="46" width="84" height="108" rx="4" fill="${mix("#CFE0E6", "#F8E6E8", 0.4)}"/>`;

          for (let k = 0; k < 7; k += 1) {
            b += `<circle cx="${x + 6 + k * 14}" cy="37" r="3.5" fill="#FFF6DA"/>${glow(x + 6 + k * 14, 37, 9, 9, "#FFF6DA", 0.5)}`;
          }

          b += `<rect x="${x}" y="164" width="96" height="6" fill="#F2F2EE"/>${bottles(x + 6, x + 90, 164, r, ["#E7A1B3", "#7FB7D8", "#F2F2EE", "#2B2B2B", "#F2A413"], 8)}`;
        }

        return b;
      })()
    );

    s += R.depth(
      0.75,
      `${chair(90)}${chair(210)}${chair(330)}${person(260, 256, 150, { arm: "up", dress: "tee", seed: 211, style: "bun", top: "#1D1F24" })}${person(420, 256, 150, { arm: "out", bottom: "#1D1F24", dress: "kurta", seed: 212, style: "long", top: "#E7A1B3" })}`
    );
    s += lights(R, "down", "#FFF1E6", 4, [0.25, 0.6]);

    return s;
  },
  fg() {
    return `${chairWith(110, 221)}${chairWith(380, 222)}${person(470, 256, 150, { arm: "up", dress: "tee", seed: 223, side: -1, style: "bun", top: "#1D1F24" })}
      <rect x="220" y="196" width="40" height="60" fill="#F2F2EE"/><rect x="220" y="196" width="40" height="4" fill="#E7A1B3"/>${bottles(224, 258, 196, rng(9), ["#E7A1B3", "#7FB7D8", "#2B2B2B"], 8)}`;
  },
  room: {
    back: "#F8E6E8",
    ceil: "#FBF1F1",
    floor: "#EDE6E4",
    floorKind: "tile",
    floorLines: 0.2,
    floorStep: 64,
    k: 0.64,
    side: "#F5DCE0",
  },
};

K.optics = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="0" y="0" width="512" height="24" fill="#1D5C8A"/>`;

        for (let row = 0; row < 5; row += 1) {
          const y = 52 + row * 26;
          b += `<rect x="20" y="${y + 9}" width="472" height="3" fill="#D8CFC2"/>`;

          for (let k = 0; k < 11; k += 1) {
            const x = 30 + k * 42;

            const c = pick(r, [
              "#222",
              "#8B5E3C",
              "#1D5C8A",
              "#B0306A",
              "#C9A15A",
              "#2E7D32",
            ]);

            b += `<rect x="${x}" y="${y - 3}" width="13" height="9" rx="4" fill="#DCEFF8" stroke="${c}" stroke-width="2.4"/><rect x="${x + 17}" y="${y - 3}" width="13" height="9" rx="4" fill="#DCEFF8" stroke="${c}" stroke-width="2.4"/><path d="M${x + 13} ${y} h4" stroke="${c}" stroke-width="2"/>`;
          }
        }

        b += `<rect x="440" y="190" width="40" height="56" fill="#fff" stroke="#ccc"/>${[0, 1, 2, 3, 4].map((i) => `<rect x="${452 + i * 2}" y="${196 + i * 9}" width="${16 - i * 4}" height="${6 - i}" fill="#222"/>`).join("")}`;

        return b;
      })()
    );

    s += R.depth(
      0.7,
      `${sbox(80, 200, 300, 56, "#FFFFFF", { top: 4 })}${person(230, 200, 110, { dress: "coat", seed: 231, top: "#FAFAFA" })}`
    );
    s += sideRow(R, 1, 50, 170, 0.1, 0.9, 3, () => "#CFE0E6", 0.2);
    s += lights(R, "down", "#FFFBEE", 5, [0.25, 0.6]);

    return s;
  },
  fg() {
    let s = sbox(250, 196, 130, 60, "#FFFFFF", { top: 4 });
    s += `<rect x="262" y="176" width="3" height="20" fill="#9AA3AB"/><rect x="258" y="176" width="40" height="18" fill="#DCEFF8" stroke="#9AA3AB"/>`;

    for (let i = 0; i < 4; i += 1) {
      s += `<g transform="translate(${310 + i * 16},190)"><circle r="4" fill="none" stroke="#222" stroke-width="1.8"/><circle cx="9" r="4" fill="none" stroke="#222" stroke-width="1.8"/></g>`;
    }

    s += person(170, 256, 150, {
      arm: "up",
      bottom: "#F2EDE3",
      dress: "kurta",
      seed: 241,
      side: 1,
      style: "long",
      top: "#D98BA0",
    });
    s += person(460, 256, 150, { seed: 242, side: -1, top: "#2E4A7D" });

    return s;
  },
  room: {
    back: "#FBFBF8",
    ceil: "#FFFFFF",
    floor: "#DAD4CA",
    floorKind: "wood",
    floorLines: 0.2,
    floorStep: 30,
    k: 0.64,
    side: "#F4F6F8",
  },
};

const mug = (x, y) =>
  `<rect x="${x}" y="${y - 12}" width="8" height="12" rx="1" fill="#F2A541"/><rect x="${x}" y="${y - 14}" width="8" height="3" fill="#FFF6DD"/>${glow(x + 4, y - 6, 8, 8, "#F2A541", 0.4)}`;

const high = (x) =>
  `<rect x="${x - 36}" y="176" width="72" height="5" fill="#6B4028"/><rect x="${x - 3}" y="181" width="6" height="75" fill="#2A1A10"/>`;

K.pub = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="10" y="20" width="492" height="120" fill="#F2A541" opacity=".28"/>${glow(256, 80, 260, 70, "#F2A541", 0.4)}`;

        for (let row = 0; row < 3; row += 1) {
          const y = 60 + row * 36;
          b += bottles(
            20,
            492,
            y,
            r,
            ["#C98A2B", "#3F7A3A", "#E8E4DA", "#8C2F1E", "#D9A441"],
            18
          );
          b += `<rect x="14" y="${y}" width="484" height="4" fill="#6B4028"/>`;
        }

        b += `<path d="M390 14 q10 -10 20 0 t20 0 t20 0" stroke="#FF6FB5" stroke-width="3" fill="none" style="filter:drop-shadow(0 0 3px #ff6fb5)"/>`;
        b += person(200, 190, 120, {
          arm: "out",
          dress: "tee",
          seed: 251,
          top: "#1D1F24",
        });
        b += sbox(0, 168, 512, 88, "#5A3622", { top: 6 });

        return b;
      })()
    );

    s += R.depth(
      0.55,
      `${randomPerson(110, 256, 150, 252, { pose: "sit" })}${randomPerson(160, 256, 150, 253, { pose: "sit", side: -1 })}${randomPerson(380, 256, 150, 254, { arm: "phone", pose: "sit" })}`
    );
    s += lights(R, "bulb", "#FFB347", 5, [0.3, 0.6]);

    return s;
  },
  fg(r) {
    return `${randomPerson(70, 256, 150, 261, { arm: "out" })}${randomPerson(150, 256, 150, 262, { arm: "phone", side: -1 })}${high(110)}${mug(95, 176)}${mug(118, 176)}
      ${randomPerson(420, 256, 150, 263, { pose: "back" })}${high(430)}${mug(420, 176)}${mug(444, 176)}${pick(r, [""])}`;
  },
  room: {
    back: "#3A2418",
    ceil: "#2A1A10",
    floor: "#2A1A10",
    floorDark: 0.2,
    floorKind: "wood",
    floorLines: 0.4,
    floorStep: 22,
    k: 0.6,
    side: "#3A2418",
  },
};

const shoe = (x, y, c) =>
  `<path d="M${x} ${y} q0 -8 6 -8 q4 0 7 4 l8 2 q3 1 3 4 z" fill="${c}"/><path d="M${x} ${y} h24" stroke="${shade(c, -0.5)}" stroke-width="1.6"/><path d="M${x + 4} ${y - 6} l4 2" stroke="#fff" opacity=".5"/>`;

K.shoes = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = "";

        for (let row = 0; row < 6; row += 1) {
          const y = 50 + row * 30;
          b += `<rect x="20" y="${y}" width="472" height="4" fill="#8B5E3C"/>`;

          for (let x = 26; x < 480; x += 32) {
            b += shoe(
              x,
              y,
              pick(r, [
                "#1D1F24",
                "#8B5E3C",
                "#F2F2EE",
                "#C0392B",
                "#2E4A7D",
                "#E8C07D",
                "#E7A1B3",
                "#6B8E4E",
              ])
            );
          }
        }

        return b;
      })()
    );

    s += sideRow(
      R,
      -1,
      50,
      200,
      0.1,
      0.9,
      10,
      () => pick(r, ["#1D1F24", "#8B5E3C", "#F2F2EE", "#C0392B"]),
      0.55
    );
    s += R.depth(
      0.6,
      `${sbox(160, 226, 180, 30, "#6B4028", { top: 3 })}${randomPerson(200, 256, 150, 271, { pose: "sit" })}${person(300, 256, 150, { arm: "out", dress: "tee", seed: 272, top: "#1D1F24" })}`
    );
    s += lights(R, "down", "#FFF3D6", 4, [0.25, 0.6]);

    return s;
  },
  fg(r) {
    let s = "";

    for (const [x, h] of [
      [40, 70],
      [120, 50],
      [390, 60],
    ]) {
      s += sbox(x, 256 - h, 60, h, "#F2F2EE", { top: 4 });

      for (let k = 0; k < 2; k += 1) {
        const c = pick(r, [
          "#1D1F24",
          "#8B5E3C",
          "#C0392B",
          "#2E4A7D",
          "#F2A413",
        ]);

        s += `<path d="M${x + 6 + k * 26} ${256 - h} q0 -9 7 -9 q4 0 8 4 l7 2 q3 1 3 5 z" fill="${c}"/>`;
      }
    }

    s += randomPerson(270, 256, 145, 281, {
      chair: "#6B4028",
      pose: "sit",
      side: -1,
    });
    s += `<rect x="300" y="236" width="36" height="20" fill="#E8DCC2"/><rect x="300" y="236" width="36" height="4" fill="#C0392B"/>`;
    s += person(210, 256, 145, {
      arm: "out",
      dress: "tee",
      seed: 282,
      top: "#1D1F24",
    });

    return s;
  },
  room: {
    back: "#EFE7D8",
    ceil: "#F4F1EA",
    floor: "#A57C55",
    floorKind: "wood",
    floorLines: 0.3,
    floorStep: 24,
    k: 0.62,
    side: "#E8E0D2",
  },
};

const garland = (x, y, len, c) => {
  let t = `<line x1="${x}" y1="${y}" x2="${x}" y2="${y + len}" stroke="#4F6A2A" stroke-width="1"/>`;

  for (let k = 0; k < len; k += 4) {
    t += `<circle cx="${x + (k % 8 ? 1.5 : -1.5)}" cy="${y + k}" r="3.2" fill="${c}"/>`;
  }

  return t;
};

K.florist = {
  back(r, R) {
    const bucket = (x, y, c, n = 9) => {
      let t = "";

      for (let k = 0; k < n; k += 1) {
        const bx = x + (k - n / 2) * 4 + r() * 3;
        const by = y - 22 - r() * 16;
        t += `<path d="M${x} ${y - 10} L${bx} ${by}" stroke="#4F7A2E" stroke-width="1.5"/><circle cx="${bx}" cy="${by}" r="${4 + r() * 2}" fill="${c}"/><circle cx="${bx - 1}" cy="${by - 1}" r="1.6" fill="${shade(c, 0.5)}"/>`;
      }

      return `${t}<path d="M${x - 14} ${y - 12} h28 l-3 14 h-22z" fill="#8F959A"/>`;
    };

    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="0" y="0" width="512" height="16" fill="#4F6A2A"/>`;

        for (let x = 20; x < 500; x += 12) {
          b += garland(
            x,
            16,
            50 + r() * 70,
            pick(r, ["#F2A413", "#FFB000", "#E86A33", "#FFFFFF", "#F7F3E8"])
          );
        }

        b += `<rect x="20" y="170" width="472" height="6" fill="#7A5A3A"/>`;

        for (let x = 40; x < 480; x += 38) {
          b += bucket(
            x,
            176,
            pick(r, [
              "#C1121F",
              "#F4B6C2",
              "#FFFFFF",
              "#F2A413",
              "#B0306A",
              "#FFE08A",
            ])
          );
        }

        return b;
      })()
    );

    s += R.depth(
      0.6,
      `${person(300, 256, 150, { accent: "#F9A825", arm: "out", dress: "saree", seed: 291, style: "bun", top: "#2E7D32" })}${plant(120, 256, 1.8, "#8B5E3C")}`
    );
    s += lights(R, "bulb", "#FFE6A8", 4, [0.3, 0.7]);

    return s;
  },
  fg(r) {
    let s = "";

    for (let x = 30; x < 500; x += 54) {
      const c = pick(r, [
        "#C1121F",
        "#F4B6C2",
        "#FFFFFF",
        "#F2A413",
        "#B0306A",
        "#E86A33",
      ]);

      for (let k = 0; k < 14; k += 1) {
        const bx = x + (k - 7) * 3 + r() * 4;
        const by = 196 - r() * 40;
        s += `<path d="M${x} 214 L${bx} ${by}" stroke="#4F7A2E" stroke-width="1.8"/><circle cx="${bx}" cy="${by}" r="${5 + r() * 2.5}" fill="${c}"/><circle cx="${bx - 1.2}" cy="${by - 1.2}" r="2" fill="${shade(c, 0.5)}"/>`;
      }

      s += `<path d="M${x - 20} 212 h40 l-4 44 h-32z" fill="${pick(r, ["#8F959A", "#2E7BC6", "#C0392B"])}"/><path d="M${x - 20} 212 h40 v3 h-40z" fill="#fff" opacity=".3"/>`;
    }

    return s;
  },
  room: {
    back: "#DDEBD2",
    ceil: "#E6EFE0",
    floor: "#B8B2A6",
    floorKind: "tile",
    floorLines: 0.3,
    floorStep: 50,
    k: 0.64,
    side: "#CFE0C4",
  },
};

K.office = {
  back(r, R) {
    let s = R.depth(
      1,
      (() => {
        let b = `<rect x="40" y="40" width="140" height="80" fill="#FFFFFF" stroke="#B8C0C4" stroke-width="3"/><path d="M52 60 h60 M52 74 h90 M52 88 h40" stroke="#2E7BC6" stroke-width="3"/><path d="M120 100 l20 -20 l20 10" stroke="#C0392B" stroke-width="3" fill="none"/>`;
        b += plant(470, 200, 2, "#EDEDED") + plant(40, 200, 1.6, "#2B2F3A");

        return b;
      })()
    );

    s += R.depth(
      0.8,
      `<rect x="0" y="40" width="512" height="150" fill="#CFE0E6" opacity=".35"/><rect x="0" y="40" width="512" height="3" fill="#9AA3AB"/>${[0, 1, 2, 3].map((i) => `<rect x="${i * 128}" y="40" width="3" height="216" fill="#9AA3AB"/>`).join("")}`
    );

    const desk = (x, seed) =>
      `${person(x, 256, 150, { pose: "sit", seed, top: pick(r, ["#4E6E8E", "#D6D6D6", "#E07B39", "#2E4A7D"]) })}<rect x="${x - 50}" y="180" width="100" height="5" fill="#E9E3D7"/><rect x="${x - 46}" y="185" width="4" height="71" fill="#9AA3AB"/><rect x="${x + 42}" y="185" width="4" height="71" fill="#9AA3AB"/><rect x="${x - 20}" y="148" width="40" height="28" fill="#20262B"/><rect x="${x - 17}" y="151" width="34" height="22" fill="#7FB7D8" opacity=".8"/><rect x="${x - 3}" y="176" width="6" height="4" fill="#333"/>`;

    s += R.depth(0.5, `${desk(130, 301)}${desk(380, 302)}`);
    s += lights(R, "tube", "#EEF6FF", 3, [0.2, 0.5, 0.8]);

    return s;
  },
  fg(r) {
    let s = "";

    for (const [x, seed] of [
      [100, 311],
      [256, 312],
      [412, 313],
    ]) {
      s += `<rect x="${x - 24}" y="146" width="48" height="32" fill="#20262B"/><rect x="${x - 21}" y="149" width="42" height="26" fill="${pick(r, ["#7FB7D8", "#F2F2EE", "#2E7BC6"])}" opacity=".85"/><rect x="${x - 3}" y="178" width="6" height="8" fill="#333"/>`;
      s += `<rect x="${x - 70}" y="186" width="140" height="5" fill="#E9E3D7"/><rect x="${x - 66}" y="191" width="4" height="65" fill="#9AA3AB"/><rect x="${x + 62}" y="191" width="4" height="65" fill="#9AA3AB"/>`;
      s += person(x + 8, 256, 150, {
        pose: "back",
        seed,
        style: seed % 2 ? "long" : "short",
        top: pick(r, ["#4E6E8E", "#D6D6D6", "#E07B39", "#2E4A7D", "#6B8E4E"]),
      });
      s += `<rect x="${x - 10}" y="170" width="40" height="44" rx="6" fill="#1D1F24"/>`;
    }

    return s;
  },
  room: {
    back: "#E8EEF1",
    ceil: "#EEF3F5",
    floor: "#8C979E",
    floorKind: "tile",
    floorLines: 0.2,
    floorStep: 70,
    k: 0.58,
    side: "#DCE6EA",
  },
};

// extra side-wall dressing so no card shows a bare wall
const shelvesBoth = (
  r,
  R,
  pal,
  rows = 4,
  n = 12,
  gap = 0.3,
  sides = [-1, 1],
  y0 = 50,
  dy = 34,
  hh = 20
) => {
  let t = "";

  for (const sd of sides) {
    for (let k = 0; k < rows; k += 1) {
      t += sideShelf(R, sd, y0 + k * dy + hh, 0.05, 0.95, "#B8A58A");
      t += sideRow(
        R,
        sd,
        y0 + k * dy,
        y0 + k * dy + hh,
        0.05,
        0.95,
        n,
        () => pick(r, pal),
        gap
      );
    }
  }

  return t;
};

const SIDES = {
  bakery: (r, R) =>
    shelvesBoth(r, R, ["#C98E5E", "#B5651D", "#E0A85E", "#8B5E3C"], 4, 12, 0.3),
  boutique: (r, R) =>
    shelvesBoth(r, R, GARMENTS, 1, 10, 0.3, [-1, 1], 170, 30, 16),
  electronics: (r, R) =>
    shelvesBoth(
      r,
      R,
      ["#1C1F24", "#2E7BC6", "#9AA3AB"],
      2,
      8,
      0.4,
      [-1, 1],
      40,
      30,
      20
    ),
  florist: (r, R) =>
    shelvesBoth(
      r,
      R,
      ["#F2A413", "#FFB000", "#E86A33", "#FFFFFF", "#C1121F"],
      3,
      14,
      0.4
    ),
  jewellery: (r, R) =>
    shelvesBoth(r, R, ["#F2C14E", "#FFE08A", "#C9A15A"], 3, 6, 0.6, [-1]),
  mobiles: (r, R) =>
    shelvesBoth(
      r,
      R,
      ["#2EC5FF", "#FF7AA2", "#44D17A", "#15171A", "#FFC83D", "#7A4DFF"],
      4,
      14,
      0.4,
      [1]
    ),
  office: (r, R) =>
    shelvesBoth(
      r,
      R,
      ["#E9E3D7", "#2E4A7D", "#6B8E4E"],
      2,
      8,
      0.4,
      [-1],
      60,
      40,
      22
    ),
  optics: (r, R) =>
    shelvesBoth(
      r,
      R,
      ["#222", "#8B5E3C", "#1D5C8A", "#B0306A", "#C9A15A"],
      5,
      14,
      0.5,
      [-1],
      44,
      26,
      10
    ),
  pub: (r, R) =>
    shelvesBoth(r, R, ["#C98A2B", "#3F7A3A", "#8C2F1E", "#D9A441"], 3, 22, 0.5),
  salon: (r, R) =>
    shelvesBoth(
      r,
      R,
      ["#E7A1B3", "#7FB7D8", "#F2F2EE", "#2B2B2B", "#F2A413"],
      3,
      16,
      0.5
    ),
  shoes: (r, R) =>
    shelvesBoth(
      r,
      R,
      ["#1D1F24", "#8B5E3C", "#F2F2EE", "#C0392B", "#2E4A7D", "#E8C07D"],
      5,
      10,
      0.5,
      [1],
      44,
      30,
      10
    ),
  sweets: (r, R) =>
    shelvesBoth(
      r,
      R,
      ["#C1121F", "#F2A413", "#FFFFFF", "#2E7D32"],
      3,
      10,
      0.2,
      [-1]
    ),
};

// ------------------------------------------------------------------ page ---
const CELL = { cols: 4, h: 256, w: 512 };

const backCell = (kind, i) => {
  const spec = K[kind];
  const r = rng(1000 + i * 17);
  const R = room(Math.min(0.84, spec.room.k + 0.16));
  const p = painterly(40 + i, 1.8, 0.04);

  const inner = `<defs>${p.defs}</defs><g filter="url(#${p.wob})">${shell(R, spec.room)}${(SIDES[kind] ?? (() => ""))(r, R)}${spec.back(r, R)}</g>
    <rect width="${W}" height="${H}" fill="url(#vig${i})"/>${p.overlay(W, H, 0, 0.3)}`;

  const vig = `<defs><radialGradient id="vig${i}" cx="0.5" cy="0.45" r="0.75"><stop offset="0.6" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#1a1008" stop-opacity=".35"/></radialGradient></defs>`;
  const x = (i % CELL.cols) * CELL.w;
  const y = Math.floor(i / CELL.cols) * CELL.h;

  return `<div class="cell" style="left:${x}px;top:${y}px">${svg(W, H, vig + inner)}</div>`;
};

const fgCell = (kind, i) => {
  const spec = K[kind];
  const r = rng(5000 + i * 31);
  const f = nid("fgf");

  const defs = `<filter id="${f}" x="-2%" y="-2%" width="104%" height="104%">
    <feTurbulence type="fractalNoise" baseFrequency="0.04" numOctaves="2" seed="${i + 90}" result="t"/>
    <feDisplacementMap in="SourceGraphic" in2="t" scale="1.6" xChannelSelector="R" yChannelSelector="G" result="d"/>
    <feTurbulence type="fractalNoise" baseFrequency="0.35" numOctaves="1" seed="${i + 91}" result="n"/>
    <feColorMatrix in="n" type="matrix" values="0 0 0 0 0.55  0 0 0 0 0.5  0 0 0 0 0.45  0 0 0 0 1" result="g"/>
    <feComposite in="g" in2="d" operator="in" result="gi"/>
    <feBlend in="d" in2="gi" mode="multiply" result="m"/>
    <feComposite in="m" in2="d" operator="in"/></filter>`;

  const inner = `<defs>${defs}</defs><g filter="url(#${f})">${spec.fg(r)}</g>`;
  const idx = 16 + i;
  const x = (idx % CELL.cols) * CELL.w;
  const y = Math.floor(idx / CELL.cols) * CELL.h;

  return `<div class="cell" style="left:${x}px;top:${y}px">${svg(W, H, inner)}</div>`;
};

const html = `<!doctype html><html><head><meta charset="utf-8"><style>
html, body { margin: 0; background: transparent; }
.cell { position: absolute; width: ${W}px; height: ${H}px; overflow: hidden; }
</style></head><body><div style="position:relative;width:${S}px;height:${S}px">
${KINDS.map(backCell).join("")}${KINDS.map(fgCell).join("")}</div></body></html>`;

const browser = await chromium.launch({
  executablePath: process.env.CHROME,
  headless: true,
});

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: S, width: S },
});

writeFileSync("_fr_interiors.html", html);

await page.goto(`file://${process.cwd()}/_fr_interiors.html`);

await page.screenshot({
  clip: { height: S, width: S, x: 0, y: 0 },
  omitBackground: true,
  path: "fr_interiors.png",
});

await browser.close();

rmSync("_fr_interiors.html", { force: true });
