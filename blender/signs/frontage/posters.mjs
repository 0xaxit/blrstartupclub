// Painterly billboard (1024 x 384) and flex-poster (512 x 768) art for fr_art.png (atlas.mjs).
// Gouache-style: soft gradient light, rim light, painted fabric folds, bokeh, paper/brush texture.
// Fictional brands only (text comes from shops.json).
import { glow, lin, nid, painterly, rad, rng, shade } from "./paint.mjs";

const blurF = (sd) => {
  const id = nid("bf");

  return {
    def: `<filter id="${id}" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="${sd}"/></filter>`,
    url: `url(#${id})`,
  };
};

const bokeh = (r, n, w, h, cols, rMin = 8, rMax = 34, a = 0.35) => {
  const b = blurF(3);
  let s = `<defs>${b.def}</defs><g filter="${b.url}">`;

  for (let i = 0; i < n; i += 1) {
    const c = cols[Math.floor(r() * cols.length)];
    const rr = rMin + r() * (rMax - rMin);
    s += `<circle cx="${r() * w}" cy="${r() * h}" r="${rr}" fill="${c}" opacity="${a * (0.4 + r() * 0.6)}"/>`;
  }

  return `${s}</g>`;
};

/** A painted fabric ribbon between two offset curves, with sheen bands and a zari border. */
const ribbon = (pts, width, col, border, idSeed) => {
  const r = rng(idSeed);

  const g = lin(
    [
      [0, shade(col, -0.35)],
      [0.25, shade(col, 0.25)],
      [0.45, col],
      [0.65, shade(col, -0.3)],
      [0.85, shade(col, 0.15)],
      [1, shade(col, -0.2)],
    ],
    1,
    0.3
  );

  const [p0, p1, p2, p3] = pts;
  const off = (p, k) => [p[0] + width * k, p[1] + width * k * 0.08];
  const a = off(p0, 1);
  const b = off(p1, 1 + r() * 0.3);
  const c = off(p2, 1 - r() * 0.3);
  const d = off(p3, 1);
  const path = `M${p0} C${p1} ${p2} ${p3} L${d} C${c} ${b} ${a}Z`;
  const edge = `M${a} C${b} ${c} ${d}`;

  return `<defs>${g.def}</defs><path d="${path}" fill="${g.url}"/>
    <path d="${edge}" stroke="${border}" stroke-width="${Math.max(4, width * 0.12)}" fill="none"/>
    <path d="${edge}" stroke="#FFF2C0" stroke-width="1.5" fill="none" stroke-dasharray="3 5" opacity=".7"/>
    <path d="M${p0} C${p1} ${p2} ${p3}" stroke="#FFF6E0" stroke-width="2" fill="none" opacity=".35"/>`;
};

const textBlock = (b, x, c1, c2, shadow = "rgba(0,0,0,.35)") =>
  `<foreignObject x="${x}" y="40" width="560" height="300"><div xmlns="http://www.w3.org/1999/xhtml" style="display:flex;flex-direction:column;justify-content:center;height:300px;text-shadow:0 3px 10px ${shadow}">
    <div style="font:700 50px Kan;color:${c1}">${b.kn}</div>
    <div style="font:800 64px Playfair;color:${c2};line-height:1.1">${b.en}</div>
    <div style="font:600 30px Montserrat;color:${c2};opacity:.92;margin-top:10px">${b.tag}</div></div></foreignObject>`;

// ------------------------------------------------------------ billboards ---
const BILL = {
  beer(b, seed) {
    const r = rng(seed);

    const bg = lin([
      [0, "#0B2B2A"],
      [0.6, "#15514B"],
      [1, "#2E6B4F"],
    ]);

    let s = `<defs>${bg.def}</defs><rect width="1024" height="384" fill="${bg.url}"/>`;
    s += glow(790, 200, 360, 260, "#F5B24B", 0.55);
    s += bokeh(r, 30, 1024, 384, ["#FFE3A3", "#F5C06B", "#FFFFFF"], 5, 22, 0.3);

    // wheat stalks
    for (let k = 0; k < 9; k += 1) {
      const x = 600 + k * 45 + r() * 20;
      const tilt = (r() - 0.5) * 40;
      s += `<path d="M${x} 384 Q${x + tilt * 0.5} 250 ${x + tilt} 150" stroke="#C9A04A" stroke-width="3" fill="none" opacity=".75"/>`;

      for (let j = 0; j < 8; j += 1) {
        const t = j / 8;
        const px = x + tilt * (0.6 + t * 0.4);
        const py = 170 - j * 11;
        s += `<ellipse cx="${px - 5}" cy="${py}" rx="4" ry="9" transform="rotate(-25 ${px - 5} ${py})" fill="#E9C46A" opacity=".85"/><ellipse cx="${px + 5}" cy="${py - 4}" rx="4" ry="9" transform="rotate(25 ${px + 5} ${py - 4})" fill="#D9A441" opacity=".85"/>`;
      }
    }

    // the glass
    const beer = lin(
      [
        [0, "#FFD27A"],
        [0.5, "#F2A541"],
        [1, "#B8631A"],
      ],
      1,
      0
    );

    const beerV = lin([
      [0, "#FFE9B0", 0.9],
      [1, "#9A4A10", 0.2],
    ]);

    s += `<defs>${beer.def}${beerV.def}</defs>`;
    s += `<ellipse cx="790" cy="360" rx="120" ry="14" fill="#000" opacity=".35"/>`;
    s += `<path d="M705 100 L875 100 L852 352 Q790 366 728 352Z" fill="${beer.url}"/><path d="M705 100 L875 100 L852 352 Q790 366 728 352Z" fill="${beerV.url}" style="mix-blend-mode:soft-light"/>`;

    for (let i = 0; i < 60; i += 1) {
      s += `<circle cx="${730 + r() * 120}" cy="${150 + r() * 190}" r="${0.8 + r() * 2.2}" fill="#FFF6DD" opacity="${0.35 + r() * 0.5}"/>`;
    }

    s += `<path d="M698 104 Q720 70 760 82 Q790 60 820 80 Q860 66 882 100 Q872 128 790 128 Q708 128 698 104Z" fill="#FFF8E8"/><path d="M710 106 Q790 122 870 106" stroke="#E8D7B0" stroke-width="4" fill="none"/>`;
    s += `<path d="M722 140 L744 340" stroke="#FFF6DD" stroke-width="10" opacity=".45" stroke-linecap="round"/><path d="M858 140 L842 330" stroke="#FFE3A3" stroke-width="4" opacity=".5"/>`;

    for (let i = 0; i < 26; i += 1) {
      const x = 715 + r() * 150;
      const y = 140 + r() * 200;
      s += `<ellipse cx="${x}" cy="${y}" rx="2.2" ry="3.4" fill="#FFFFFF" opacity=".55"/><ellipse cx="${x - 0.6}" cy="${y - 1}" rx=".8" ry="1.2" fill="#fff"/>`;
    }

    return s + textBlock(b, 60, "#F5C06B", "#FFFFFF");
  },
  homes(b, seed) {
    const r = rng(seed);

    const sky = lin([
      [0, "#5E86C9"],
      [0.45, "#F2A6A0"],
      [0.8, "#FFD39A"],
      [1, "#FFE9C4"],
    ]);

    let s = `<defs>${sky.def}</defs><rect width="1024" height="384" fill="${sky.url}"/>`;
    s += glow(860, 280, 260, 140, "#FFE0A0", 0.6);
    const cl = blurF(8);
    s += `<defs>${cl.def}</defs><g filter="${cl.url}" opacity=".7">${Array.from({ length: 6 }, () => `<ellipse cx="${550 + r() * 470}" cy="${40 + r() * 90}" rx="${60 + r() * 60}" ry="${14 + r() * 10}" fill="#FFF1E6"/>`).join("")}</g>`;

    const tower = (x, w, h, col) => {
      const y = 384 - h;

      const front = lin(
        [
          [0, shade(col, 0.15)],
          [1, shade(col, -0.1)],
        ],
        1,
        0
      );

      let t = `<defs>${front.def}</defs><polygon points="${x + w},${y} ${x + w + 26},${y + 12} ${x + w + 26},384 ${x + w},384" fill="${shade(col, -0.35)}"/>`;
      t += `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${front.url}"/><rect x="${x - 4}" y="${y - 6}" width="${w + 8}" height="8" fill="${shade(col, 0.3)}"/>`;

      for (let rr = 0; rr < h / 26 - 1; rr += 1) {
        for (let c = 0; c < Math.floor(w / 26); c += 1) {
          const lit = r() < 0.35;
          t += `<rect x="${x + 8 + c * 26}" y="${y + 14 + rr * 26}" width="14" height="14" fill="${lit ? "#FFD27A" : "#6F8FB3"}" opacity="${lit ? 0.95 : 0.8}"/>`;
          t += `<rect x="${x + 6 + c * 26}" y="${y + 28 + rr * 26}" width="18" height="3" fill="${shade(col, 0.35)}"/>`;
        }
      }

      return t;
    };

    s +=
      tower(600, 110, 250, "#F4E3C0") +
      tower(760, 130, 310, "#FFFFFF") +
      tower(920, 100, 230, "#F2C6C2");

    // painted trees in front
    const tree = (x, y, sz) => {
      let t = "";

      for (let k = 0; k < 7; k += 1) {
        const c = ["#3E7432", "#4F8A3C", "#6BA24C", "#2F5E2A"][k % 4];
        t += `<ellipse cx="${x + (r() - 0.5) * sz * 1.6}" cy="${y - r() * sz * 0.8}" rx="${sz * (0.4 + r() * 0.3)}" ry="${sz * (0.3 + r() * 0.2)}" fill="${c}"/>`;
      }

      return `${
        t
      }<ellipse cx="${x - sz * 0.3}" cy="${y - sz * 0.6}" rx="${sz * 0.3}" ry="${sz * 0.15}" fill="#A6CF6E" opacity=".6"/>`;
    };

    s += tree(590, 370, 60) + tree(1000, 360, 70) + tree(730, 384, 40);
    s += `<rect x="0" y="366" width="1024" height="18" fill="#5F9A3A"/>`;

    return s + textBlock(b, 50, "#1F5AA6", "#1D2D6B", "rgba(255,255,255,.5)");
  },
  phone(b, seed) {
    const r = rng(seed);

    const bg = rad(
      [
        [0, "#5B6CFF"],
        [0.6, "#2A2E8C"],
        [1, "#12143F"],
      ],
      0.75,
      0.5,
      0.8
    );

    let s = `<defs>${bg.def}</defs><rect width="1024" height="384" fill="${bg.url}"/>`;
    s += bokeh(r, 30, 1024, 384, ["#7FD1FF", "#FF7AA2", "#FFFFFF"], 6, 24, 0.3);

    // monsoon rain
    for (let i = 0; i < 140; i += 1) {
      const x = r() * 1024;
      const y = r() * 384;
      s += `<path d="M${x} ${y} l-6 18" stroke="#CFE6FF" stroke-width="${0.8 + r()}" opacity="${0.15 + r() * 0.35}"/>`;
    }

    s += glow(800, 190, 260, 220, "#8FD8FF", 0.45);

    const scr = lin([
      [0, "#FF9E6B"],
      [0.45, "#FF5E8A"],
      [1, "#5B3BD1"],
    ]);

    const body = lin(
      [
        [0, "#3A3D44"],
        [0.5, "#15171A"],
        [1, "#2A2C31"],
      ],
      1,
      0
    );

    s += `<defs>${scr.def}${body.def}</defs><g transform="translate(730,30) rotate(10)">
      <rect x="6" y="10" width="160" height="320" rx="26" fill="#000" opacity=".35"/>
      <rect width="160" height="320" rx="24" fill="${body.url}"/><rect x="9" y="12" width="142" height="296" rx="17" fill="${scr.url}"/>
      <circle cx="104" cy="96" r="34" fill="#FFE3A0" opacity=".9"/>
      <path d="M9 220 Q60 180 100 214 Q130 236 151 206 L151 290 Q151 308 134 308 L26 308 Q9 308 9 290Z" fill="#2B1B5E" opacity=".85"/>
      <path d="M9 250 Q70 226 151 250 L151 290 Q151 308 134 308 L26 308 Q9 308 9 290Z" fill="#150F33"/>
      <path d="M18 20 L60 20 L20 150Z" fill="#fff" opacity=".12"/><rect x="0" y="0" width="160" height="320" rx="24" fill="none" stroke="#9AA6C8" stroke-width="2" opacity=".6"/></g>`;

    // sale burst, shaded
    const burst = rad([
      [0, "#FFF3A0"],
      [0.7, "#FFD400"],
      [1, "#E0A000"],
    ]);

    s += `<defs>${burst.def}</defs><g transform="translate(640,262) rotate(-8)"><polygon points="0,-72 20,-26 70,-42 38,0 70,42 20,26 0,72 -20,26 -70,42 -38,0 -70,-42 -20,-26" fill="${burst.url}"/><text x="0" y="12" text-anchor="middle" font-family="Archivo" font-size="34" fill="#C1121F">50%</text></g>`;

    return s + textBlock(b, 50, "#FFD400", "#FFFFFF");
  },
  silk(b, seed) {
    const r = rng(seed);

    const bg = rad(
      [
        [0, "#B52A4A"],
        [0.55, "#6E1230"],
        [1, "#2E0614"],
      ],
      0.72,
      0.45,
      0.8
    );

    let s = `<defs>${bg.def}</defs><rect width="1024" height="384" fill="${bg.url}"/>`;
    s += bokeh(
      r,
      26,
      1024,
      384,
      ["#FFD27A", "#F4C95D", "#FF9E7A"],
      6,
      26,
      0.35
    );
    s += glow(770, 170, 320, 220, "#FFCC80", 0.35);
    const cols = ["#C2185B", "#F2A413", "#00897B", "#6A1B9A", "#E65100"];

    for (let i = 0; i < 5; i += 1) {
      const x = 560 + i * 90;
      s += ribbon(
        [
          [x, -20],
          [x + 80 - i * 10, 120],
          [x - 60 + i * 12, 250],
          [x + 30, 400],
        ],
        110 - i * 8,
        cols[i],
        "#E7C35A",
        seed + i
      );
    }

    return s + textBlock(b, 60, "#F4C95D", "#FFF3D6");
  },
};

export const billboardSvg = (b, i) => {
  const p = painterly(300 + i * 11, 2.4, 0.03);
  const art = BILL[b.theme](b, 700 + i * 13);

  const base = {
    beer: "#15514B",
    homes: "#F2B6A0",
    phone: "#2A2E8C",
    silk: "#6E1230",
  }[b.theme];

  // the wobble filter pulls transparent pixels in at the edges: paint a base and overfill slightly
  return `<rect width="1024" height="384" fill="${base}"/><defs>${p.defs}</defs><g filter="url(#${p.wob})"><g transform="translate(-6,-3) scale(1.012 1.016)">${art}</g></g>${p.overlay(1024, 384, 0, 0.4)}`;
};

// ------------------------------------------------------------- posters ---
/** Gouache fashion figure, head centre at (0, 0), ~620 px tall, faceless. */
const limb = (c) =>
  lin(
    [
      [0, shade(c, 0.22)],
      [0.45, c],
      [1, shade(c, -0.4)],
    ],
    1,
    0
  );

const fold = (d, c, w = 3, a = 0.45) =>
  `<path d="${d}" stroke="${c}" stroke-width="${w}" fill="none" opacity="${a}" stroke-linecap="round"/>`;

const model = (theme, seed) => {
  const r = rng(seed);
  const skin = ["#B97A57", "#A8704B", "#C68A62"][Math.floor(r() * 3)];

  const skinG = rad(
    [
      [0, shade(skin, 0.2)],
      [0.7, skin],
      [1, shade(skin, -0.3)],
    ],
    0.35,
    0.3,
    0.8
  );

  let s = `<defs>${skinG.def}</defs>`;

  const head = (hair, long = false) => {
    let h = "";

    if (long) {
      h += `<path d="M-40 -10 Q-48 -70 0 -72 Q48 -70 40 -10 L46 150 Q20 120 30 20 Q0 -30 -30 20 Q-20 120 -46 150Z" fill="${hair}"/>`;
    }

    h += `<rect x="-14" y="30" width="28" height="44" fill="${shade(skin, -0.25)}"/>`;
    h += `<ellipse cx="0" cy="0" rx="34" ry="44" fill="${skinG.url}"/>`;
    h += `<ellipse cx="14" cy="6" rx="14" ry="34" fill="${shade(skin, -0.35)}" opacity=".35"/>`;
    h += `<path d="M-34 -6 Q-40 -58 0 -58 Q40 -58 36 -6 Q30 -34 6 -36 Q-24 -36 -34 -6Z" fill="${hair}"/>`;
    h += `<path d="M-20 -46 Q0 -56 20 -48" stroke="${shade(hair, 0.5)}" stroke-width="4" fill="none" opacity=".5"/>`;
    h += `<path d="M-30 -4 Q-34 20 -22 34" stroke="#FFE9C8" stroke-width="3" fill="none" opacity=".45"/>`;

    return h;
  };

  if (theme === "denim") {
    const jean = limb("#2E4A7D");
    const jacket = limb("#4F7DB8");
    s += `<defs>${jean.def}${jacket.def}</defs>`;
    s += `<path d="M-62 290 L-72 600 L-26 600 L-4 360 L4 360 L26 600 L72 600 L62 290Z" fill="${jean.url}"/>`;
    s += fold("M-50 420 Q-40 460 -48 520 M40 430 Q50 480 44 540", "#1C2E4A", 4);
    s += `<path d="M-76 600 L-22 600 L-20 626 L-86 626Z M22 600 L76 600 L86 626 L20 626Z" fill="#F2EDE3"/>`;
    s += `<path d="M-86 80 Q0 58 86 80 L100 310 L-100 310Z" fill="${jacket.url}"/>`;
    s += `<path d="M-30 78 L0 170 L30 78Z" fill="#F2EDE3"/><path d="M0 170 L0 310" stroke="#2E4A7D" stroke-width="4"/>`;
    s += fold(
      "M-60 120 Q-50 200 -66 280 M60 130 Q48 210 64 290 M-40 300 h80",
      "#2E4A7D",
      3
    );
    s += `<path d="M-86 88 Q-126 200 -108 318" stroke="${jacket.url}" stroke-width="30" fill="none" stroke-linecap="round"/><path d="M86 88 Q128 170 92 250" stroke="#3E68A0" stroke-width="30" fill="none" stroke-linecap="round"/>`;
    s += `<circle cx="-108" cy="330" r="16" fill="${skin}"/>`;
    s += head("#1d130e");
    s += `<path d="M-30 -6 h24 q2 14 -12 14 q-12 0 -12 -14z M6 -6 h24 q0 14 -12 14 q-14 0 -12 -14z" fill="#1A1A1A"/><path d="M-6 -4 h12" stroke="#1A1A1A" stroke-width="3"/><path d="M-26 -4 l8 0" stroke="#fff" stroke-width="2" opacity=".5"/>`;
  } else if (theme === "suit") {
    const cloth = limb("#2C323B");
    s += `<defs>${cloth.def}</defs>`;
    s += `<path d="M-58 300 L-64 600 L-22 600 L-2 370 L2 370 L22 600 L64 600 L58 300Z" fill="${cloth.url}"/>`;
    s += `<path d="M-68 600 L-18 600 L-16 622 L-80 622Z M18 600 L68 600 L80 622 L16 622Z" fill="#1A1A1A"/>`;
    s += `<path d="M-90 80 Q0 58 90 80 L98 330 L-98 330Z" fill="${cloth.url}"/>`;
    s += `<path d="M-28 78 L0 196 L28 78Z" fill="#F4F4F2"/><path d="M-6 96 L6 96 L10 180 L0 198 L-10 180Z" fill="#8E1B3A"/>`;
    s += `<path d="M-28 78 L-6 200 L-40 150Z M28 78 L6 200 L40 150Z" fill="#20252C"/>`;
    s += fold(
      "M-4 200 L-4 320 M-60 250 h30 M40 110 Q60 200 50 300",
      "#6B7480",
      2,
      0.5
    );
    s += `<path d="M-90 88 Q-120 220 -104 346" stroke="${cloth.url}" stroke-width="30" fill="none" stroke-linecap="round"/><path d="M90 88 Q120 220 104 346" stroke="#22272E" stroke-width="30" fill="none" stroke-linecap="round"/>`;
    s += `<circle cx="-104" cy="356" r="15" fill="${skin}"/><circle cx="104" cy="356" r="15" fill="${shade(skin, -0.25)}"/>`;
    s += head("#15100C");
    s += `<path d="M-30 12 Q0 56 30 12 Q24 40 0 44 Q-24 40 -30 12Z" fill="#15100C" opacity=".55"/>`;
  } else if (theme === "kurta") {
    const k = limb("#E07B39");
    s += `<defs>${k.def}</defs>`;
    s += `<path d="M-46 440 L-52 600 L-16 600 L0 450 L16 600 L52 600 L46 440Z" fill="#F2EDE3"/>`;
    s += `<path d="M-56 600 L-12 600 L-12 616 L-64 616Z M12 600 L56 600 L64 616 L12 616Z" fill="#C9A15A"/>`;
    s += `<path d="M-74 80 Q0 60 74 80 L118 470 L-118 470Z" fill="${k.url}"/>`;
    s += `<path d="M-118 455 L118 455 L118 470 L-118 470Z" fill="#8E1B3A"/>`;

    for (let i = 0; i < 9; i += 1) {
      s += `<circle cx="${-100 + i * 25}" cy="448" r="4" fill="#F4C95D"/>`;
    }

    s += `<path d="M-12 78 L0 150 L12 78Z" fill="#8E1B3A"/>`;
    s += fold(
      "M-40 200 Q-60 330 -80 450 M30 210 Q50 330 70 450 M0 250 Q-8 350 -4 450",
      "#9A4418",
      4,
      0.5
    );
    s += `<path d="M-74 88 Q-104 210 -88 312" stroke="${k.url}" stroke-width="28" fill="none" stroke-linecap="round"/><path d="M74 88 Q104 210 88 312" stroke="#B85E28" stroke-width="28" fill="none" stroke-linecap="round"/>`;
    s += `<path d="M-128 66 Q0 172 128 66 L116 112 Q0 200 -116 112Z" fill="#F2C6C2" opacity=".92"/>`;
    s += fold("M-110 90 Q0 170 110 90", "#FFF", 3, 0.4);
    s += head("#1d130e", true);
    s += `<circle cx="-34" cy="18" r="5" fill="#E7C35A"/><circle cx="34" cy="18" r="5" fill="#E7C35A"/><circle cx="0" cy="-12" r="3" fill="#C1121F"/>`;
  } else {
    // saree: pleats, pallu over the shoulder, zari border
    const body = limb("#1F6B3A");
    s += `<defs>${body.def}</defs>`;
    s += `<path d="M-60 200 Q-86 420 -96 610 L96 610 Q86 420 60 200Z" fill="${body.url}"/>`;

    for (let i = 0; i < 7; i += 1) {
      s += fold(
        `M${-30 + i * 10} 330 L${-50 + i * 17} 606`,
        i % 2 ? "#0F3F22" : "#5FA57A",
        3,
        0.55
      );
    }

    s += `<path d="M-96 590 L96 590 L96 612 L-96 612Z" fill="#E7C35A"/><path d="M-96 596 L96 596" stroke="#7A1230" stroke-width="3"/>`;
    s += `<path d="M-60 90 Q0 72 60 90 L66 200 L-66 200Z" fill="#7A1230"/>`;
    s += `<path d="M-60 88 Q20 120 64 200 L90 480 Q60 330 -10 220 Q-40 160 -60 88Z" fill="#2E8A50"/>`;
    s += `<path d="M64 200 L90 480" stroke="#E7C35A" stroke-width="10"/><path d="M-60 88 Q20 120 64 200" stroke="#E7C35A" stroke-width="8" fill="none"/>`;
    s += fold(
      "M-20 140 Q30 200 60 300 M0 120 Q50 200 72 380",
      "#0F3F22",
      3,
      0.5
    );
    s += `<path d="M-60 96 Q-92 210 -70 320" stroke="${shade(skin, 0)}" stroke-width="26" fill="none" stroke-linecap="round"/>`;
    s += `<path d="M-72 290 l-6 18 M-66 292 l-4 20" stroke="#E7C35A" stroke-width="4"/>`;
    s += head("#15100C");
    s += `<circle cx="30" cy="-44" r="18" fill="#15100C"/><circle cx="40" cy="-52" r="6" fill="#F7F3E8"/><circle cx="46" cy="-44" r="5" fill="#F7F3E8"/>`;
    s += `<circle cx="0" cy="-10" r="3.5" fill="#C1121F"/>`;
  }

  return s;
};

const POSTER_BG = {
  denim: ["#E8E4DA", "#1C2E4A", ["#9DB7D6", "#E9D9B8", "#6F8FB3"]],
  kurta: ["#FFF3D6", "#D6202B", ["#F7B267", "#F4845F", "#FFE0A0"]],
  saree: ["#E9DCC3", "#7A3B12", ["#E7C35A", "#9CCB86", "#F2A6A0"]],
  suit: ["#DCE3E6", "#20242B", ["#AFC0CC", "#E8E2D6", "#7D8B96"]],
};

export const posterCellHtml = (p, i, x, y, w, h) => {
  const [bg, ink, blobs] = POSTER_BG[p.theme];
  const r = rng(900 + i * 7);
  const pt = painterly(400 + i * 5, 2.6, 0.025);
  const bl = blurF(22);
  let art = `<rect width="512" height="768" fill="${bg}"/><defs>${bl.def}</defs><g filter="${bl.url}">`;

  for (let k = 0; k < 7; k += 1) {
    art += `<ellipse cx="${60 + r() * 400}" cy="${60 + r() * 560}" rx="${90 + r() * 120}" ry="${70 + r() * 110}" fill="${blobs[k % blobs.length]}" opacity=".55"/>`;
  }

  art += "</g>";
  // big brush sweeps behind the figure
  art += `<path d="M40 560 Q200 420 470 470" stroke="${ink}" stroke-width="70" fill="none" opacity=".12" stroke-linecap="round"/>`;
  art += glow(256, 300, 230, 260, "#FFF8EA", 0.55);
  const shadow = blurF(10);
  art += `<defs>${shadow.def}</defs><ellipse cx="256" cy="728" rx="120" ry="16" fill="#000" opacity=".25" filter="${shadow.url}"/>`;
  art += `<g transform="translate(256,118) scale(0.97)">${model(p.theme, 50 + i)}</g>`;
  const svgInner = `<rect width="512" height="768" fill="${bg}"/><defs>${pt.defs}</defs><g filter="url(#${pt.wob})"><g transform="translate(-4,-6) scale(1.016)">${art}</g></g>${pt.overlay(512, 768, 0, 0.45)}`;

  return `<div class="cell" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px;background:${bg}">
    <svg xmlns="http://www.w3.org/2000/svg" width="512" height="768" viewBox="0 0 512 768">${svgInner}</svg>
    <div style="position:absolute;left:0;right:0;bottom:0;height:120px;background:${ink};display:flex;flex-direction:column;align-items:center;justify-content:center;box-shadow:0 -6px 18px rgba(0,0,0,.25)">
    <div style="font:700 34px Kan;color:${bg}">${p.kn}</div><div style="font:800 44px Montserrat;color:${bg};letter-spacing:.04em">${p.en}</div></div></div>`;
};
