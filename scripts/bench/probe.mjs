/* oxlint-disable unicorn/consistent-function-scoping, promise/avoid-new -- each export is serialised into the page by Playwright, so helpers live inside it and rAF waits need a raw Promise */
// In-page half of the benchmark. Each export is passed to page.evaluate or
// page.addInitScript, so it must be self-contained (no imports, no closures
// over module scope): Playwright serialises the function source.

/**
 * Init script, runs before any page script: pins the graphics preset (stored
 * as a user choice, so auto-detect leaves it alone), mutes audio so the run
 * never decodes sound, freezes the graphics governor, and starts recording
 * long tasks from the first byte.
 */
export const initPage = ({ quality, distance }) => {
  try {
    localStorage.setItem(
      "indiranagar.graphics.v1",
      JSON.stringify({ distance, quality, source: "user" })
    );
    localStorage.setItem(
      "indiranagar.audio.v1",
      JSON.stringify({ muted: true, volume: 0.8 })
    );
  } catch {
    // Storage blocked: the run still works on the default preset.
  }

  window.__governorFrozen = true;
  const longTasks = [];
  window.__benchLongTasks = longTasks;

  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        longTasks.push({ duration: entry.duration, start: entry.startTime });
      }
    }).observe({ buffered: true, type: "longtask" });
  } catch {
    // No Long Tasks API: counts stay empty.
  }
};

/** WebGL renderer string, from a throwaway context. */
export const readGpu = () => {
  const gl = document.createElement("canvas").getContext("webgl2");
  const info = gl?.getExtension("WEBGL_debug_renderer_info");

  return {
    renderer: info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : "none",
    vendor: info ? gl.getParameter(info.UNMASKED_VENDOR_WEBGL) : "none",
  };
};

/**
 * Wraps renderer.render so every frame's draw calls, triangles and CPU time
 * spent submitting them add up across passes (the post composer renders
 * several times per frame and three resets renderer.info on each call), and
 * starts a rAF loop that closes a frame on every callback.
 */
export const installCollector = () => {
  const { gl } = window.__perf;

  if (window.__bench) {
    return;
  }

  const acc = { calls: 0, cpu: 0, triangles: 0 };
  const original = gl.render.bind(gl);

  gl.render = (scene, camera) => {
    const t0 = performance.now();
    original(scene, camera);
    acc.cpu += performance.now() - t0;
    acc.calls += gl.info.render.calls;
    acc.triangles += gl.info.render.triangles;
  };

  const bench = {
    frames: [],
    last: 0,
    recording: false,
  };

  const tick = (now) => {
    if (bench.recording && bench.last > 0) {
      bench.frames.push({
        calls: acc.calls,
        cpu: acc.cpu,
        dt: now - bench.last,
        triangles: acc.triangles,
      });
    }

    bench.last = now;
    acc.calls = 0;
    acc.cpu = 0;
    acc.triangles = 0;
    requestAnimationFrame(tick);
  };

  requestAnimationFrame(tick);
  window.__bench = bench;
};

export const startRecording = () => {
  window.__bench.frames = [];
  window.__bench.last = 0;
  window.__bench.recording = true;
  window.__benchWindowStart = performance.now();
};

/** Stops recording and summarises the window. */
export const stopRecording = () => {
  /** Estimated GPU texture bytes (RGBA8 with mips unless compressed). */
  const textureStats = (scene) => {
    const seen = new Set();
    let bytes = 0;

    const add = (texture) => {
      if (!texture?.isTexture || seen.has(texture)) {
        return;
      }

      seen.add(texture);
      const image = texture.image ?? texture.source?.data;
      const width = image?.width ?? 0;
      const height = image?.height ?? 0;

      const mips =
        texture.generateMipmaps || texture.mipmaps?.length ? 4 / 3 : 1;

      const bpp = texture.isDataTexture && texture.type !== 1009 ? 8 : 4;
      bytes += width * height * bpp * mips;
    };

    scene.traverse((object) => {
      const materials = Array.isArray(object.material)
        ? object.material
        : [object.material];

      for (const material of materials) {
        if (!material) {
          continue;
        }

        for (const value of Object.values(material)) {
          add(value);
        }

        for (const uniform of Object.values(material.uniforms ?? {})) {
          add(uniform?.value);
        }
      }
    });
    add(scene.environment);
    add(scene.background);

    return { bytes, count: seen.size };
  };

  const pct = (sorted, p) =>
    sorted.length === 0
      ? 0
      : sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))];

  const bench = window.__bench;
  bench.recording = false;
  const { frames } = bench;
  const start = window.__benchWindowStart;
  const dts = frames.map((f) => f.dt).toSorted((a, b) => a - b);
  const cpus = frames.map((f) => f.cpu).toSorted((a, b) => a - b);

  const mean = (values) =>
    values.reduce((sum, v) => sum + v, 0) / Math.max(1, values.length);

  const { gl, scene } = window.__perf;
  const tex = textureStats(scene);
  const longTasks = window.__benchLongTasks.filter((t) => t.start >= start);
  const pixelRatio = gl.getPixelRatio();
  const size = gl.domElement;

  return {
    calls: {
      max: Math.max(0, ...frames.map((f) => f.calls)),
      mean: mean(frames.map((f) => f.calls)),
    },
    canvas: { height: size.height, pixelRatio, width: size.width },
    frameMs: {
      max: dts.at(-1) ?? 0,
      mean: mean(dts),
      p50: pct(dts, 0.5),
      p95: pct(dts, 0.95),
      p99: pct(dts, 0.99),
    },
    frames: frames.length,
    geometries: gl.info.memory.geometries,
    jankFrames: dts.filter((dt) => dt > 50).length,
    longTasks: {
      count: longTasks.length,
      totalMs: longTasks.reduce((sum, t) => sum + t.duration, 0),
    },
    programs: gl.info.programs?.length ?? 0,
    renderCpuMs: { mean: mean(cpus), p95: pct(cpus, 0.95) },
    textures: {
      count: tex.count,
      estimatedMB: tex.bytes / 1024 / 1024,
      gpuCount: gl.info.memory.textures,
    },
    triangles: {
      max: Math.max(0, ...frames.map((f) => f.triangles)),
      mean: mean(frames.map((f) => f.triangles)),
    },
    windowMs: performance.now() - start,
  };
};

/** Load milestones, ms from navigation start. */
export const readMarks = () => {
  const mark = (name) =>
    performance.getEntriesByName(name, "mark")[0]?.startTime ?? null;

  const loadLongTasks = window.__benchLongTasks;

  return {
    eagerReady: mark("blr:eager-ready"),
    firstFrameAfterReady: window.__benchFirstFrame ?? null,
    layersReady: mark("blr:layers-ready"),
    loadLongTasks: {
      count: loadLongTasks.length,
      maxMs: Math.max(0, ...loadLongTasks.map((t) => t.duration)),
      totalMs: loadLongTasks.reduce((sum, t) => sum + t.duration, 0),
    },
  };
};

/**
 * Resolves on the first rendered frame after the district (primary layer)
 * is in: the first frame a player can interact with the map.
 */
export const waitFirstInteractiveFrame = () =>
  new Promise((resolve) => {
    const check = () => {
      if (performance.getEntriesByName("blr:eager-ready", "mark").length > 0) {
        requestAnimationFrame((now) => {
          window.__benchFirstFrame = now;
          resolve(now);
        });

        return;
      }

      setTimeout(check, 25);
    };

    check();
  });

/**
 * Drives the player along `path` ([x, z] points) at `speed` m/s for
 * `seconds`, facing the direction of travel, through the __explore hook.
 * Deterministic: no physics input, the same poses every run.
 */
export const walkPath = ({ path, speed, seconds }) =>
  new Promise((resolve) => {
    const lengths = [0];

    for (let i = 1; i < path.length; i += 1) {
      const [ax, az] = path[i - 1];
      const [bx, bz] = path[i];
      lengths.push(lengths[i - 1] + Math.hypot(bx - ax, bz - az));
    }

    const total = lengths.at(-1);
    const begin = performance.now();

    const step = (now) => {
      const elapsed = (now - begin) / 1000;
      // Ping-pong so a short avenue still fills the window.
      const raw = (elapsed * speed) % (2 * total);
      const back = raw > total;
      const s = back ? 2 * total - raw : raw;
      let i = 1;

      while (i < lengths.length - 1 && lengths[i] < s) {
        i += 1;
      }

      const [ax, az] = path[i - 1];
      const [bx, bz] = path[i];
      const seg = lengths[i] - lengths[i - 1] || 1;
      const t = (s - lengths[i - 1]) / seg;
      const dx = (bx - ax) * (back ? -1 : 1);
      const dz = (bz - az) * (back ? -1 : 1);
      // three.js yaw: 0 looks toward -z.
      const yaw = Math.atan2(-dx, -dz);
      window.__explore.setPose(ax + (bx - ax) * t, az + (bz - az) * t, yaw, 0);

      if (elapsed < seconds) {
        requestAnimationFrame(step);
      } else {
        resolve(window.__explore.state());
      }
    };

    requestAnimationFrame(step);
  });

/** Slow orbit of the map overview, so the frame is not a still image. */
export const orbitMap = ({ seconds }) =>
  new Promise((resolve) => {
    const camera = window.__mapCamera;
    const home = camera?.view();
    const begin = performance.now();

    const step = (now) => {
      const elapsed = (now - begin) / 1000;

      if (camera && home && "azimuth" in home) {
        camera.jumpTo({
          ...home,
          azimuth: home.azimuth + Math.sin(elapsed * 0.3) * 0.25,
        });
      }

      if (elapsed < seconds) {
        requestAnimationFrame(step);
      } else {
        resolve(true);
      }
    };

    requestAnimationFrame(step);
  });

/**
 * Resolves once no long task has started for `quietMs` (or after `maxMs`):
 * landmark GLBs keep streaming in after the base layers, and their parses
 * would otherwise land inside the measured window.
 */
export const waitQuiet = ({ quietMs, maxMs }) =>
  new Promise((resolve) => {
    const begin = performance.now();

    const check = () => {
      const now = performance.now();
      const tasks = window.__benchLongTasks;

      const last =
        tasks.length > 0 ? tasks.at(-1).start + tasks.at(-1).duration : 0;

      if (now - last >= quietMs || now - begin >= maxMs) {
        resolve(now - begin);

        return;
      }

      setTimeout(check, 250);
    };

    check();
  });
