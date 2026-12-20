// GPU time per frame from EXT_disjoint_timer_query_webgl2 (Chromium on most
// desktops; Firefox and Safari hide it, and the governor then infers GPU load
// from how idle the frame loop is). Results arrive a frame or more late, so
// queries queue up and are polled at the start of each frame.
//
// Only one TIME_ELAPSED query can be open at a time. If something else
// (a profiler, a debug overlay) already has one open, this frame is simply
// not timed rather than breaking theirs.

// Under heavy GPU load ANGLE can take well over ten frames to report a
// result, so keep plenty in flight before giving up on the oldest.
const MAX_PENDING = 32;
const NS_PER_MS = 1e6;

interface TimerQueryExtension {
  TIME_ELAPSED_EXT: number;
  GPU_DISJOINT_EXT: number;
}

export class GpuTimer {
  private readonly gl: WebGL2RenderingContext;
  private readonly ext: TimerQueryExtension;
  private readonly pending: WebGLQuery[] = [];
  private open: WebGLQuery | null = null;

  private constructor(gl: WebGL2RenderingContext, ext: TimerQueryExtension) {
    this.gl = gl;
    this.ext = ext;
  }

  static create(
    gl: WebGLRenderingContext | WebGL2RenderingContext
  ): GpuTimer | null {
    if (!(gl instanceof WebGL2RenderingContext)) {
      return null;
    }

    const ext: TimerQueryExtension | null = gl.getExtension(
      "EXT_disjoint_timer_query_webgl2"
    );

    return ext ? new GpuTimer(gl, ext) : null;
  }

  /** Starts timing; false when another query is already open. */
  begin(): boolean {
    const { gl, ext } = this;

    if (this.open || gl.getQuery(ext.TIME_ELAPSED_EXT, gl.CURRENT_QUERY)) {
      return false;
    }

    const query = gl.createQuery();

    if (!query) {
      return false;
    }

    gl.beginQuery(ext.TIME_ELAPSED_EXT, query);
    this.open = query;

    return true;
  }

  end(): void {
    const query = this.open;

    if (!query) {
      return;
    }

    this.gl.endQuery(this.ext.TIME_ELAPSED_EXT);
    this.open = null;
    this.pending.push(query);

    while (this.pending.length > MAX_PENDING) {
      const dropped = this.pending.shift();

      if (dropped) {
        this.gl.deleteQuery(dropped);
      }
    }
  }

  /** Hands every finished result (in ms) to `sink`, oldest first. */
  poll(sink: (ms: number) => void): void {
    const { gl, ext } = this;
    const disjoint = Boolean(gl.getParameter(ext.GPU_DISJOINT_EXT));

    while (this.pending.length) {
      const [query] = this.pending;

      if (!gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE)) {
        return;
      }

      this.pending.shift();
      const ns: number = gl.getQueryParameter(query, gl.QUERY_RESULT);
      gl.deleteQuery(query);

      if (!disjoint) {
        sink(ns / NS_PER_MS);
      }
    }
  }

  dispose(): void {
    const { gl } = this;

    if (this.open) {
      gl.endQuery(this.ext.TIME_ELAPSED_EXT);
      gl.deleteQuery(this.open);
      this.open = null;
    }

    for (const query of this.pending) {
      gl.deleteQuery(query);
    }

    this.pending.length = 0;
  }
}
