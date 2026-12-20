"use client";

import { useEffect, useRef } from "react";

import { footpathPoint } from "./explore-avenue";
import type { AvenueRoute } from "./explore-avenue";
import type { CollisionWorld } from "./explore-colliders";
import type { ExploreStore } from "./explore-store";
import { gameStore } from "./game/game-store";
import type { Interactable } from "./game/interactables";

// GTA-style radar: a round window onto the district that rotates with the
// camera (camera forward is always up) and stays centred on the player.
// Static layers are painted once into a large offscreen canvas; each frame
// stamps a rotated window of it, then the blips (offices yellow, hotspots
// cyan; clamped to the rim when out of range), the north marker and the
// player arrow (the body's facing relative to the camera).

const COLORS = {
  arrow: "#ffffff",
  arrowEdge: "#101418",
  avenue: "#e2b64a",
  building: "#48505a",
  ground: "#262b31",
  hotspot: "#38e1ff",
  metro: "#9a6bd6",
  north: "#ffffff",
  office: "#ffcc33",
  park: "#3c6440",
  rim: "rgba(8, 10, 12, 0.9)",
  road: "#8d959e",
  water: "#3b6f99",
} as const;

/** Metres from the centre to the rim. */
const VIEW_RADIUS = 110;
const RIM_PX = 4;
const MIN_ROAD_PX = 1.2;
const AVENUE_BOOST = 1.15;
const ARROW_SIZE = 7;
const BLIP_SIZE = 7;
const BLIP_EDGE_INSET = 9;
const NORTH_BADGE = 8;
const ACTIVE_PULSE_HZ = 2;

// Far blips pinned to the rim: only the nearest few, a little smaller, and
// spread apart (and away from the north badge) so they never stack.
const MAX_RIM_BLIPS = 4;
const RIM_BLIP_SCALE = 0.8;
const RIM_BLIP_GAP = 2.6;

interface RimBlip {
  angle: number;
  distance: number;
  kind: Interactable["kind"];
  id: string;
}

const TAU = Math.PI * 2;

/** Pushes rim angles apart by at least `gap`, never onto `avoid`. */
const spreadRim = (blips: RimBlip[], gap: number, avoid: number) => {
  blips.sort((a, b) => a.angle - b.angle);

  const clear = (angle: number) => {
    const d = Math.abs(
      Math.atan2(Math.sin(angle - avoid), Math.cos(angle - avoid))
    );

    return d >= gap;
  };

  let previous = Number.NEGATIVE_INFINITY;

  for (const blip of blips) {
    let angle = Math.max(blip.angle, previous + gap);

    if (!clear(angle)) {
      const offset = Math.atan2(
        Math.sin(angle - avoid),
        Math.cos(angle - avoid)
      );

      angle = avoid + (offset < 0 ? -gap : gap);
      angle = Math.max(angle, previous + gap);
    }

    blip.angle = angle % TAU;
    previous = angle;
  }
};

interface Projection {
  /** Pixels per metre in the offscreen map. */
  scale: number;
  x: (x: number) => number;
  y: (z: number) => number;
}

const projection = (world: CollisionWorld, scale: number): Projection => {
  const { minX, minZ } = world.bounds;

  return { scale, x: (x) => (x - minX) * scale, y: (z) => (z - minZ) * scale };
};

const tracePath = (
  ctx: CanvasRenderingContext2D,
  pts: Float32Array,
  p: Projection,
  close: boolean
) => {
  ctx.beginPath();

  for (let i = 0; i < pts.length; i += 2) {
    const x = p.x(pts[i]);
    const y = p.y(pts[i + 1]);

    if (i === 0) {
      ctx.moveTo(x, y);
    } else {
      ctx.lineTo(x, y);
    }
  }

  if (close) {
    ctx.closePath();
  }
};

const paintAvenue = (
  ctx: CanvasRenderingContext2D,
  route: AvenueRoute,
  p: Projection
) => {
  const { polyline, width } = route.avenue;
  const path = new Float32Array(polyline.flat());
  ctx.lineCap = "butt";
  ctx.strokeStyle = COLORS.avenue;
  ctx.lineWidth = width * p.scale * AVENUE_BOOST;
  tracePath(ctx, path, p, false);
  ctx.stroke();
};

const paintStatic = (
  world: CollisionWorld,
  p: Projection,
  route: AvenueRoute | null
): HTMLCanvasElement => {
  const { minX, maxX, minZ, maxZ } = world.bounds;
  const canvas = document.createElement("canvas");
  canvas.width = Math.ceil((maxX - minX) * p.scale);
  canvas.height = Math.ceil((maxZ - minZ) * p.scale);
  const ctx = canvas.getContext("2d");

  if (!ctx) {
    return canvas;
  }

  const { minimap } = world;
  ctx.fillStyle = COLORS.ground;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = COLORS.park;

  for (const park of minimap.parks) {
    tracePath(ctx, park, p, true);
    ctx.fill();
  }

  ctx.fillStyle = COLORS.water;

  for (const lake of minimap.water) {
    tracePath(ctx, lake, p, true);
    ctx.fill();
  }

  ctx.fillStyle = COLORS.building;

  for (const building of minimap.buildings) {
    tracePath(ctx, building, p, true);
    ctx.fill();
  }

  ctx.strokeStyle = COLORS.road;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  for (const road of minimap.roads) {
    ctx.lineWidth = Math.max(MIN_ROAD_PX, road.width * p.scale);
    tracePath(ctx, road.pts, p, false);
    ctx.stroke();
  }

  ctx.strokeStyle = COLORS.metro;
  ctx.setLineDash([3 * p.scale, 2 * p.scale]);
  ctx.lineWidth = Math.max(MIN_ROAD_PX, 2.5 * p.scale);

  for (const line of minimap.metro) {
    tracePath(ctx, line, p, false);
    ctx.stroke();
  }

  ctx.setLineDash([]);

  if (route) {
    paintAvenue(ctx, route, p);
  }

  return canvas;
};

// Briefcase (office) and cup (hotspot) glyphs on a dark disc.
const drawBlip = (
  ctx: CanvasRenderingContext2D,
  kind: Interactable["kind"],
  x: number,
  y: number,
  size: number,
  glow: number
) => {
  const color = kind === "office" ? COLORS.office : COLORS.hotspot;
  ctx.save();
  ctx.translate(x, y);

  if (glow > 0) {
    ctx.beginPath();
    ctx.arc(0, 0, size * (1.3 + glow * 0.5), 0, Math.PI * 2);
    ctx.fillStyle = `rgba(255, 255, 255, ${0.25 * glow})`;
    ctx.fill();
  }

  ctx.beginPath();
  ctx.arc(0, 0, size, 0, Math.PI * 2);
  ctx.fillStyle = COLORS.arrowEdge;
  ctx.fill();
  ctx.lineWidth = size * 0.22;
  ctx.strokeStyle = color;
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.strokeStyle = color;
  const s = size * 0.5;

  if (kind === "office") {
    // Briefcase: wide body, low flat handle.
    ctx.fillRect(-s * 1.05, -s * 0.35, s * 2.1, s * 1.25);
    ctx.lineWidth = size * 0.13;
    ctx.beginPath();
    ctx.moveTo(-s * 0.45, -s * 0.35);
    ctx.lineTo(-s * 0.45, -s * 0.75);
    ctx.lineTo(s * 0.45, -s * 0.75);
    ctx.lineTo(s * 0.45, -s * 0.35);
  } else {
    ctx.beginPath();
    ctx.moveTo(-s * 0.8, -s * 0.6);
    ctx.lineTo(s * 0.6, -s * 0.6);
    ctx.lineTo(s * 0.4, s * 0.8);
    ctx.lineTo(-s * 0.6, s * 0.8);
    ctx.closePath();
    ctx.fill();
    ctx.lineWidth = size * 0.14;
    ctx.beginPath();
    ctx.arc(s * 0.7, 0, s * 0.35, -Math.PI / 2, Math.PI / 2);
  }

  // Briefcase handle or cup handle.
  ctx.stroke();
  ctx.restore();
};

const drawArrow = (
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  angle: number,
  size: number
) => {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(angle);
  ctx.beginPath();
  ctx.moveTo(0, -size * 1.3);
  ctx.lineTo(size * 0.9, size);
  ctx.lineTo(0, size * 0.45);
  ctx.lineTo(-size * 0.9, size);
  ctx.closePath();
  ctx.fillStyle = COLORS.arrow;
  ctx.fill();
  ctx.lineWidth = size * 0.28;
  ctx.strokeStyle = COLORS.arrowEdge;
  ctx.stroke();
  ctx.restore();
};

interface ExploreMinimapProps {
  store: ExploreStore;
  world: CollisionWorld;
  blips: readonly Interactable[];
  /** Diameter in CSS pixels. */
  size: number;
}

export const ExploreMinimap = ({
  store,
  world,
  blips,
  size,
}: ExploreMinimapProps) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");

    if (!(canvas && ctx)) {
      return;
    }

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const pixels = Math.round(size * dpr);
    canvas.width = pixels;
    canvas.height = pixels;
    canvas.style.width = `${size}px`;
    canvas.style.height = `${size}px`;
    const radius = pixels / 2;
    const inner = radius - RIM_PX * dpr;
    const p = projection(world, inner / VIEW_RADIUS);
    const base = paintStatic(world, p, store.avenue);
    // Avenue offices sit on the footpath; the rest at their entrance.
    const route = store.avenue;

    const officeSpots = new Map(
      route
        ? route.avenue.offices.map(
            (office) =>
              [office.id, footpathPoint(route, office.s, office.side)] as const
          )
        : []
    );

    const spots = blips.map((blip) => ({
      ...(officeSpots.get(blip.id) ?? blip.entrance),
      id: blip.id,
      kind: blip.kind,
    }));

    let frame = 0;

    const draw = (now: number) => {
      const { x, z, yaw, heading } = store.pose;
      // Rotate the world so camera forward (-sin yaw, -cos yaw) points up.
      const rotation = yaw;
      ctx.clearRect(0, 0, pixels, pixels);
      ctx.save();
      ctx.beginPath();
      ctx.arc(radius, radius, inner, 0, Math.PI * 2);
      ctx.clip();
      ctx.fillStyle = COLORS.ground;
      ctx.fillRect(0, 0, pixels, pixels);
      ctx.translate(radius, radius);
      ctx.rotate(rotation);
      ctx.drawImage(base, -p.x(x), -p.y(z));
      ctx.restore();

      // Blips, in screen space so the glyphs stay upright.
      const cos = Math.cos(rotation);
      const sin = Math.sin(rotation);
      const active = gameStore.getState().interaction?.id;

      const pulse =
        0.5 + 0.5 * Math.sin((now / 1000) * Math.PI * 2 * ACTIVE_PULSE_HZ);

      const limit = inner - BLIP_EDGE_INSET * dpr;
      const rim: RimBlip[] = [];

      for (const spot of spots) {
        const dx = (spot.x - x) * p.scale;
        const dy = (spot.z - z) * p.scale;
        const sx = dx * cos - dy * sin;
        const sy = dx * sin + dy * cos;
        const distance = Math.hypot(sx, sy);

        if (distance > limit) {
          rim.push({
            angle: Math.atan2(sy, sx),
            distance,
            id: spot.id,
            kind: spot.kind,
          });
          continue;
        }

        drawBlip(
          ctx,
          spot.kind,
          radius + sx,
          radius + sy,
          BLIP_SIZE * dpr,
          spot.id === active ? pulse : 0
        );
      }

      // North badge on the rim: world north is -z, i.e. screen (0, -1)
      // before the map rotation.
      const nx = radius + Math.sin(rotation) * (inner - NORTH_BADGE * dpr);
      const ny = radius - Math.cos(rotation) * (inner - NORTH_BADGE * dpr);
      const northAngle = Math.atan2(-Math.cos(rotation), Math.sin(rotation));

      const nearestRim = rim
        .toSorted((a, b) => a.distance - b.distance)
        .slice(0, MAX_RIM_BLIPS);

      const rimSize = BLIP_SIZE * RIM_BLIP_SCALE * dpr;
      spreadRim(nearestRim, (rimSize * RIM_BLIP_GAP) / limit, northAngle);

      for (const blip of nearestRim) {
        drawBlip(
          ctx,
          blip.kind,
          radius + Math.cos(blip.angle) * limit,
          radius + Math.sin(blip.angle) * limit,
          rimSize,
          blip.id === active ? pulse : 0
        );
      }

      ctx.beginPath();
      ctx.arc(nx, ny, NORTH_BADGE * dpr, 0, Math.PI * 2);
      ctx.fillStyle = COLORS.arrowEdge;
      ctx.fill();
      ctx.fillStyle = COLORS.north;
      ctx.font = `800 ${NORTH_BADGE * 1.3 * dpr}px system-ui, sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("N", nx, ny + 0.5 * dpr);

      // Player arrow: body facing relative to the camera.
      drawArrow(ctx, radius, radius, yaw - heading, ARROW_SIZE * dpr);

      // Rim
      ctx.beginPath();
      ctx.arc(radius, radius, radius - (RIM_PX * dpr) / 2, 0, Math.PI * 2);
      ctx.lineWidth = RIM_PX * dpr;
      ctx.strokeStyle = COLORS.rim;
      ctx.stroke();
      frame = requestAnimationFrame(draw);
    };

    frame = requestAnimationFrame(draw);

    return () => cancelAnimationFrame(frame);
  }, [store, world, blips, size]);

  return (
    <canvas
      aria-label="Radar: centred on you and turning with the camera. Yellow briefcases are offices, blue cups are food spots, N marks north."
      className="block rounded-full"
      ref={canvasRef}
      role="img"
    />
  );
};
