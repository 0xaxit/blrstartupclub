// Render the frontage sign + art atlases (2048² each) for props/frontage.py.
//   cd blender/signs/frontage && CHROME=... node atlas.mjs
// Cell layout must match the *_uv helpers in props/frontage.py.
import { readFileSync, rmSync, writeFileSync } from "node:fs";

import { chromium } from "playwright";

import { billboardSvg, posterCellHtml } from "./posters.mjs";

const S = 2048;
const FASCIA = { cols: 3, h: 136, rows: 12, w: 682 };
const PYLON = { cols: 8, h: 138, w: 256, y0: 1632 };
const INTERIOR = { cols: 4, h: 256, w: 512 };
const BILL = { cols: 2, h: 384, w: 1024, y0: 512 };
const POSTER = { h: 768, w: 512, y0: 1280 };

const data = JSON.parse(readFileSync("shops.json", "utf-8"));

const FONTS = `
@font-face { font-family: Kan; src: url(src/NotoSansKannada-Bold.ttf); }
@font-face { font-family: KanSerif; src: url(src/NotoSerifKannada.ttf); font-weight: 100 900; }
@font-face { font-family: Baloo; src: url(src/BalooTamma2.ttf); font-weight: 400 800; }
@font-face { font-family: Oswald; src: url(src/Oswald.ttf); font-weight: 200 700; }
@font-face { font-family: Playfair; src: url(src/PlayfairDisplay.ttf); font-weight: 400 900; }
@font-face { font-family: Montserrat; src: url(src/Montserrat.ttf); font-weight: 100 900; }
@font-face { font-family: Pacifico; src: url(src/Pacifico-Regular.ttf); }
@font-face { font-family: Archivo; src: url(src/ArchivoBlack-Regular.ttf); }
html, body { margin: 0; background: transparent; }
.cell { position: absolute; overflow: hidden; box-sizing: border-box; }
`;

const EN = {
  archivo: "400 1em Archivo",
  montserrat: "800 1em Montserrat",
  oswald: "600 1em Oswald",
  pacifico: "400 1em Pacifico",
  playfair: "800 1em Playfair",
};

const KN = {
  baloo: "800 1em Baloo",
  noto: "700 1em Kan",
  serif: "800 1em KanSerif",
};

const parseHex = (h) =>
  [1, 3, 5].map((i) => Number.parseInt(h.slice(i, i + 2), 16));

const hexMix = (hex, other, t) => {
  const a = parseHex(hex);
  const b = parseHex(other);

  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(",")})`;
};

// ------------------------------------------------------------ signs ---
const fascia = (shop, i) => {
  const x = (i % FASCIA.cols) * FASCIA.w;
  const y = Math.floor(i / FASCIA.cols) * FASCIA.h;
  const light = hexMix(shop.bg, "#ffffff", 0.12);
  const dark = hexMix(shop.bg, "#000000", 0.18);
  const glow = `0 0 6px ${hexMix(shop.fg, shop.bg, 0.4)}`;
  const kn = `<div class="fit kn" style="font:${KN[shop.fkn]};font-size:${shop.layout === "side" ? 58 : 46}px;line-height:1.08;color:${shop.fg};text-shadow:${glow}">${shop.kn}</div>`;
  const en = `<div class="fit en" style="font:${EN[shop.fen]};font-size:${shop.layout === "side" ? 50 : 38}px;line-height:1.12;color:${shop.fg};letter-spacing:${shop.fen === "pacifico" ? 0 : 0.04}em;text-shadow:${glow}">${shop.en}</div>`;

  const body =
    shop.layout === "side"
      ? `<div style="display:flex;align-items:center;justify-content:center;gap:22px;height:100%;padding:0 26px">${kn}<div style="width:4px;height:70px;background:${shop.fg};opacity:.55;border-radius:2px"></div>${en}</div>`
      : `<div style="display:flex;flex-direction:column;align-items:center;justify-content:center;height:100%;padding:0 24px;gap:0">${kn}${en}</div>`;

  return `<div class="cell fascia" data-maxw="${shop.layout === "side" ? 300 : 620}" style="left:${x}px;top:${y}px;width:${FASCIA.w}px;height:${FASCIA.h}px;background:linear-gradient(180deg,${light},${shop.bg} 45%,${dark})">
    <div style="position:absolute;inset:7px;border:2px solid ${shop.fg};opacity:.28;border-radius:4px"></div>${body}</div>`;
};

const pylon = (shop, i) => {
  const x = (i % PYLON.cols) * PYLON.w;
  const y = PYLON.y0 + Math.floor(i / PYLON.cols) * PYLON.h;
  const light = hexMix(shop.bg, "#ffffff", 0.1);

  return `<div class="cell fascia" data-maxw="228" style="left:${x}px;top:${y}px;width:${PYLON.w}px;height:${PYLON.h}px;background:linear-gradient(180deg,${light},${shop.bg});border:3px solid #2a2a2a">
    <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;height:100%;gap:2px">
    <div class="fit" style="font:${KN[shop.fkn]};font-size:28px;line-height:1.1;color:${shop.fg}">${shop.kn}</div>
    <div class="fit" style="font:${EN[shop.fen]};font-size:30px;line-height:1.15;color:${shop.fg}">${shop.en}</div></div></div>`;
};

// ------------------------------------------------------ interiors ---
const svg = (w, h, inner) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${inner}</svg>`;

const spots = (n, y, col = "#FFF6DA") => {
  let s = "";

  for (let k = 0; k < n; k += 1) {
    const x = ((k + 0.5) * 512) / n;
    s += `<ellipse cx="${x}" cy="${y + 26}" rx="30" ry="40" fill="${col}" opacity=".18"/><circle cx="${x}" cy="${y}" r="5" fill="#fffef5"/>`;
  }

  return s;
};

const person = (x, y, s, shirt, hair = "#2b1d16", skin = "#B97A57") =>
  `<g transform="translate(${x},${y}) scale(${s})"><path d="M-16 60 Q-18 18 0 16 Q18 18 16 60 Z" fill="${shirt}"/><circle cx="0" cy="4" r="10" fill="${skin}"/><path d="M-10 2 Q0 -12 10 2 Q6 -4 0 -4 Q-6 -4 -10 2Z" fill="${hair}"/></g>`;

const garments = [
  "#C0392B",
  "#2E4A7D",
  "#E8C07D",
  "#6B8E4E",
  "#F4F1EA",
  "#D98BA0",
  "#3A3A3A",
  "#7B4F9E",
  "#E07B39",
];

const rail = (x0, y, n, seed) => {
  let s = `<rect x="${x0 - 6}" y="${y - 4}" width="${n * 15 + 12}" height="4" fill="#8d8a86"/>`;

  for (let k = 0; k < n; k += 1) {
    const c = garments[(k * 7 + seed) % garments.length];
    const h = 58 + ((k * 13 + seed) % 4) * 8;
    s += `<path d="M${x0 + k * 15} ${y} l13 0 l2 ${h} l-17 0z" fill="${c}"/><path d="M${x0 + k * 15 + 1} ${y} l3 0 l0 ${h} l-4 0z" fill="#000" opacity=".12"/>`;
  }

  return s;
};

const mannequin = (x, y, dress) =>
  `<g transform="translate(${x},${y})"><circle cx="0" cy="0" r="8" fill="#ECE4D8"/><path d="M-12 12 Q0 6 12 12 L16 70 L-16 70Z" fill="${dress}"/><rect x="-1.5" y="70" width="3" height="40" fill="#555"/><rect x="-12" y="108" width="24" height="4" fill="#555"/></g>`;

const INTERIORS = {
  bakery: () => {
    let sweets = "";

    const cols = [
      "#F2A413",
      "#E86A33",
      "#F7D774",
      "#7FB24A",
      "#E7A1B3",
      "#FFF0C2",
      "#B5651D",
    ];

    for (let k = 0; k < 18; k += 1) {
      const x = 40 + k * 24;
      sweets += `<ellipse cx="${x}" cy="176" rx="10" ry="5" fill="${cols[k % cols.length]}"/><ellipse cx="${x + 6}" cy="172" rx="9" ry="4.5" fill="${cols[(k + 3) % cols.length]}"/>`;
    }

    let boxes = "";

    for (let r = 0; r < 3; r += 1) {
      for (let k = 0; k < 14; k += 1) {
        const c = ["#C1121F", "#F2A413", "#FFFFFF", "#2E7D32"][(k + r * 2) % 4];
        boxes += `<rect x="${34 + k * 32}" y="${40 + r * 34}" width="26" height="24" fill="${c}" opacity=".9"/>`;
      }

      boxes += `<rect x="28" y="${64 + r * 34}" width="456" height="5" fill="#9B6B3E"/>`;
    }

    return svg(
      512,
      256,
      `<rect width="512" height="256" fill="#F8E7C8"/><rect width="512" height="22" fill="#FFF7E6"/>${spots(6, 12)}${boxes}
      <rect x="20" y="150" width="472" height="70" fill="#E9F3F4" opacity=".85"/><rect x="20" y="150" width="472" height="6" fill="#C9CFD2"/>${sweets}
      <rect x="20" y="192" width="472" height="3" fill="#C9CFD2"/><rect x="0" y="220" width="512" height="36" fill="#B8864F"/>${person(420, 110, 1.1, "#F4F1EA")}`
    );
  },
  boutique: () =>
    svg(
      512,
      256,
      `<defs><linearGradient id="bw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FBF3E6"/><stop offset="1" stop-color="#E8D7BF"/></linearGradient></defs>
      <rect width="512" height="256" fill="url(#bw)"/><rect width="512" height="20" fill="#FFF8EC"/>${spots(7, 10)}
      <rect x="0" y="206" width="512" height="50" fill="#C9A77E"/><rect x="0" y="206" width="512" height="3" fill="#B38F66"/>
      ${rail(24, 88, 11, 1)}${rail(300, 80, 12, 4)}
      ${mannequin(215, 96, "#B0306A")}${mannequin(250, 100, "#2E4A7D")}${mannequin(285, 96, "#E8C07D")}
      <rect x="150" y="170" width="200" height="40" fill="#8B5E3C"/><rect x="160" y="160" width="40" height="10" fill="#6B8E4E"/><rect x="210" y="162" width="40" height="8" fill="#F4F1EA"/><rect x="300" y="160" width="40" height="10" fill="#C0392B"/>
      <rect x="470" y="40" width="30" height="170" fill="#E4CFAF"/>`
    ),
  cafe: () => {
    let lamps = "";

    for (let k = 0; k < 6; k += 1) {
      const x = 45 + k * 84;
      lamps += `<line x1="${x}" y1="0" x2="${x}" y2="58" stroke="#222" stroke-width="2"/><path d="M${x - 16} 72 L${x - 8} 56 L${x + 8} 56 L${x + 16} 72Z" fill="#2F3A33"/><ellipse cx="${x}" cy="80" rx="42" ry="30" fill="#FFD890" opacity=".25"/><circle cx="${x}" cy="73" r="6" fill="#FFF3C4"/>`;
    }

    let jars = "";

    for (let k = 0; k < 10; k += 1) {
      jars += `<rect x="${300 + k * 18}" y="${78 - (k % 3) * 3}" width="12" height="${16 + (k % 3) * 3}" rx="2" fill="${["#C98E5E", "#6B4028", "#E8C07D", "#7FA56A"][k % 4]}"/>`;
    }

    return svg(
      512,
      256,
      `<rect width="512" height="256" fill="#9A6440"/><rect x="0" y="0" width="512" height="120" fill="#C98E5E"/>
      <rect x="0" y="118" width="512" height="4" fill="#6B4028"/>
      <rect x="36" y="26" width="120" height="78" fill="#2B2B2B" stroke="#7A5234" stroke-width="5"/>
      <path d="M50 44h80M50 58h60M50 72h86M50 86h50" stroke="#F4F1EA" stroke-width="3" opacity=".8"/>
      <rect x="290" y="94" width="200" height="5" fill="#6B4028"/>${jars}${lamps}
      <rect x="0" y="206" width="512" height="50" fill="#6E4A34"/>
      <rect x="330" y="150" width="170" height="60" fill="#5A3622"/><rect x="360" y="126" width="46" height="24" fill="#BFC5C8"/>
      ${person(110, 130, 1.35, "#E07B39")}${person(150, 132, 1.3, "#2E4A7D", "#111")}
      <rect x="80" y="175" width="100" height="6" fill="#3B2418"/><rect x="126" y="181" width="6" height="30" fill="#3B2418"/>
      ${person(250, 130, 1.3, "#F4F1EA")}<rect x="220" y="175" width="70" height="6" fill="#3B2418"/><rect x="252" y="181" width="6" height="30" fill="#3B2418"/>
      <circle cx="470" cy="190" r="22" fill="#4F8A3C"/><rect x="460" y="200" width="20" height="16" fill="#B8612E"/>`
    );
  },
  electronics: () => {
    let phones = "";
    const scr = ["#2EC5FF", "#7A4DFF", "#FF7AA2", "#44D17A", "#FFC83D"];

    for (let r = 0; r < 3; r += 1) {
      for (let k = 0; k < 12; k += 1) {
        phones += `<rect x="${30 + k * 22}" y="${50 + r * 42}" width="14" height="28" rx="2" fill="#15171a"/><rect x="${31.5 + k * 22}" y="${53 + r * 42}" width="11" height="22" fill="${scr[(k + r) % 5]}" opacity=".85"/>`;
      }
    }

    return svg(
      512,
      256,
      `<rect width="512" height="256" fill="#F2F5F8"/><rect width="512" height="24" fill="#0E4C92"/>
      <rect x="0" y="24" width="512" height="10" fill="#FFFFFF"/>${phones}
      <rect x="310" y="44" width="170" height="96" fill="#101418"/><rect x="316" y="50" width="158" height="84" fill="#2E7BC6"/>
      <path d="M316 134 L380 80 L430 118 L474 90 L474 134Z" fill="#7FD1FF" opacity=".6"/>
      <rect x="0" y="206" width="512" height="50" fill="#D9DEE3"/>
      <rect x="60" y="176" width="180" height="34" fill="#FFFFFF"/><rect x="60" y="172" width="180" height="5" fill="#0E4C92"/>
      <rect x="300" y="170" width="180" height="40" fill="#FFFFFF"/><rect x="330" y="160" width="30" height="12" fill="#222"/><rect x="380" y="158" width="40" height="14" fill="#333"/>
      ${person(270, 128, 1.3, "#0E4C92", "#111")}`
    );
  },
  office: () => {
    let slats = "";

    for (let k = 0; k < 64; k += 1) {
      slats += `<rect x="${k * 8}" y="20" width="6" height="${120 + ((k * 37) % 5) * 10}" fill="#E4E8EA" opacity="${k % 9 < 5 ? 0.92 : 0.25}"/>`;
    }

    return svg(
      512,
      256,
      `<rect width="512" height="256" fill="#B9C3C8"/><rect width="512" height="20" fill="#EEF3F5"/>
      <rect x="40" y="6" width="120" height="6" fill="#FFFFFF"/><rect x="200" y="6" width="120" height="6" fill="#FFFFFF"/><rect x="360" y="6" width="120" height="6" fill="#FFFFFF"/>
      <rect x="0" y="120" width="512" height="100" fill="#8C979E"/>
      <rect x="30" y="150" width="140" height="8" fill="#E9E3D7"/><rect x="60" y="128" width="30" height="22" fill="#20262B"/><rect x="110" y="128" width="30" height="22" fill="#20262B"/>
      <rect x="260" y="150" width="140" height="8" fill="#E9E3D7"/><rect x="290" y="128" width="30" height="22" fill="#20262B"/><rect x="340" y="128" width="30" height="22" fill="#20262B"/>
      ${person(200, 120, 1.1, "#4E6E8E")}${person(430, 124, 1.1, "#D6D6D6")}
      ${slats}<rect x="0" y="220" width="512" height="36" fill="#6F7A80"/>`
    );
  },
  optics: () => {
    let glasses = "";

    for (let r = 0; r < 4; r += 1) {
      for (let k = 0; k < 9; k += 1) {
        const x = 40 + k * 48;
        const y = 44 + r * 30;
        const c = ["#222", "#8B5E3C", "#1D5C8A", "#B0306A"][(k + r) % 4];
        glasses += `<circle cx="${x}" cy="${y}" r="7" fill="none" stroke="${c}" stroke-width="2.5"/><circle cx="${x + 18}" cy="${y}" r="7" fill="none" stroke="${c}" stroke-width="2.5"/><line x1="${x + 7}" y1="${y}" x2="${x + 11}" y2="${y}" stroke="${c}" stroke-width="2"/>`;
      }

      glasses += `<rect x="24" y="${54 + r * 30}" width="440" height="3" fill="#D8CFC2"/>`;
    }

    return svg(
      512,
      256,
      `<rect width="512" height="256" fill="#FBF8F2"/><rect width="512" height="22" fill="#FFFFFF"/>${spots(6, 11, "#FFFBEE")}${glasses}
      <rect x="470" y="30" width="30" height="150" fill="#DCE9F0"/><rect x="0" y="206" width="512" height="50" fill="#D8C7AE"/>
      <rect x="80" y="168" width="300" height="42" fill="#FFFFFF"/><rect x="80" y="164" width="300" height="5" fill="#C9A15A"/>
      ${person(230, 126, 1.25, "#F4F1EA", "#111")}`
    );
  },
  pub: () => {
    let bottles = "";

    for (let r = 0; r < 3; r += 1) {
      for (let k = 0; k < 26; k += 1) {
        const c = ["#C98A2B", "#3F7A3A", "#E8E4DA", "#8C2F1E", "#D9A441"][
          (k * 3 + r) % 5
        ];

        const h = 20 + ((k + r) % 3) * 4;
        bottles += `<rect x="${24 + k * 18}" y="${62 + r * 34 - h}" width="9" height="${h}" rx="2" fill="${c}" opacity=".95"/><rect x="${26.5 + k * 18}" y="${56 + r * 34 - h}" width="4" height="7" fill="${c}"/>`;
      }

      bottles += `<rect x="16" y="${62 + r * 34}" width="480" height="4" fill="#6B4028"/>`;
    }

    let bulbs = "";

    for (let k = 0; k < 8; k += 1) {
      const x = 32 + k * 64;
      bulbs += `<line x1="${x}" y1="0" x2="${x}" y2="${22 + (k % 2) * 8}" stroke="#111" stroke-width="1.5"/><circle cx="${x}" cy="${26 + (k % 2) * 8}" r="5" fill="#FFD27A"/><circle cx="${x}" cy="${26 + (k % 2) * 8}" r="16" fill="#FFB347" opacity=".22"/>`;
    }

    return svg(
      512,
      256,
      `<rect width="512" height="256" fill="#3A2418"/><rect x="0" y="0" width="512" height="140" fill="#5A3622"/>
      <rect x="10" y="10" width="492" height="120" fill="#F2A541" opacity=".22"/>${bottles}${bulbs}
      <text x="400" y="30" font-family="Pacifico" font-size="22" fill="#FF6FB5" style="filter:drop-shadow(0 0 4px #ff6fb5)">cheers</text>
      <rect x="0" y="160" width="512" height="54" fill="#6B4028"/><rect x="0" y="156" width="512" height="6" fill="#A0703F"/>
      ${person(90, 110, 1.35, "#C0392B")}${person(140, 112, 1.3, "#1D5C8A", "#111")}${person(330, 110, 1.35, "#E8C07D")}${person(380, 114, 1.3, "#3F7A3A", "#111")}
      <rect x="0" y="214" width="512" height="42" fill="#2A1A10"/>`
    );
  },
  shutter: () => {
    let ribs = "";

    for (let y = 0; y < 256; y += 8) {
      ribs += `<rect x="0" y="${y}" width="512" height="3" fill="#C4C8CA"/><rect x="0" y="${y + 5}" width="512" height="3" fill="#8E9396"/>`;
    }

    return svg(
      512,
      256,
      `<rect width="512" height="256" fill="#A9AEB1"/>${ribs}<rect x="0" y="0" width="10" height="256" fill="#7B8083"/><rect x="502" y="0" width="10" height="256" fill="#7B8083"/>
      <rect x="0" y="240" width="512" height="16" fill="#6E7376"/><rect x="236" y="244" width="40" height="8" fill="#3A3A3A"/>`
    );
  },
};

const interiorCell = (kind, i) => {
  const x = (i % INTERIOR.cols) * INTERIOR.w;
  const y = Math.floor(i / INTERIOR.cols) * INTERIOR.h;

  return `<div class="cell" style="left:${x}px;top:${y}px;width:${INTERIOR.w}px;height:${INTERIOR.h}px">${INTERIORS[kind]()}</div>`;
};

// ------------------------------------------------ billboards + posters ---
// Painterly art lives in posters.mjs (shared helpers in paint.mjs).
const billCell = (b, i) => {
  const x = (i % BILL.cols) * BILL.w;
  const y = BILL.y0 + Math.floor(i / BILL.cols) * BILL.h;

  return `<div class="cell" style="left:${x}px;top:${y}px;width:${BILL.w}px;height:${BILL.h}px">${svg(1024, 384, billboardSvg(b, i))}</div>`;
};

const posterCell = (p, i) =>
  posterCellHtml(p, i, i * POSTER.w, POSTER.y0, POSTER.w, POSTER.h);

// ------------------------------------------------------------ pages ---
const page_ = (cells) =>
  `<!doctype html><html><head><meta charset="utf-8"><style>${FONTS}</style></head><body><div style="position:relative;width:${S}px;height:${S}px">${cells}</div></body></html>`;

const signsHtml = page_(
  data.shops.map(fascia).join("") +
    data.pylon.map((idx, i) => pylon(data.shops[idx], i)).join("")
);

const artHtml = page_(
  data.interiors.map(interiorCell).join("") +
    data.billboards.map(billCell).join("") +
    data.posters.map(posterCell).join("")
);

const browser = await chromium.launch({
  executablePath: process.env.CHROME,
  headless: true,
});

const page = await browser.newPage({
  deviceScaleFactor: 1,
  viewport: { height: S, width: S },
});

for (const [name, html] of [
  ["fr_signs", signsHtml],
  ["fr_art", artHtml],
]) {
  // oxlint-disable-next-line no-await-in-loop -- one page, pages render in order
  writeFileSync(`_${name}.html`, html);
  // oxlint-disable-next-line no-await-in-loop -- see above
  await page.goto(`file://${process.cwd()}/_${name}.html`);
  // oxlint-disable-next-line no-await-in-loop -- see above
  await page.evaluate(async () => {
    await document.fonts.ready;

    for (const el of document.querySelectorAll(".fit")) {
      const max = Number(el.closest(".fascia")?.dataset.maxw ?? 600);
      el.style.whiteSpace = "nowrap";
      let size = Number(getComputedStyle(el).fontSize.replace("px", ""));

      while (el.scrollWidth > max && size > 12) {
        size -= 1;
        el.style.fontSize = `${size}px`;
      }

      el.style.whiteSpace = "nowrap";
    }
  });
  // oxlint-disable-next-line no-await-in-loop -- see above
  await page.screenshot({
    clip: { height: S, width: S, x: 0, y: 0 },
    omitBackground: true,
    path: `${name}.png`,
  });
}

await browser.close();

for (const name of ["fr_signs", "fr_art"]) {
  rmSync(`_${name}.html`, { force: true });
}
