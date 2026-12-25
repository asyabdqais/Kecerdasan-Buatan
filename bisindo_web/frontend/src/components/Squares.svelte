<script>
  import { onMount } from 'svelte';
  import { app } from '../lib/store.svelte.js';

  /**
   * Interactive React Bits-style `Squares` canvas background.
   * - Zero Svelte $state per mouse move; plain JS variables + cached inverse transform matrix.
   * - Silky ~320ms fade-out trail with sub-step interpolation for continuous fast sweeps.
   * - Accurate alignment inside rotated/scaled parents (e.g., scale(1.18) rotate(-6deg)).
   * - Auto-pauses when offscreen (IntersectionObserver), tab hidden, or webcam active.
   * - Disables hover trail cleanly on coarse touchscreens & honors prefers-reduced-motion.
   */
  let {
    direction = 'diagonal',
    speed = 0.5,
    squareSize = 54,
    borderColor = 'rgba(255, 255, 255, 0.11)',
    hoverFillColor = 'rgba(255, 255, 255, 0.09)',
    hoverStrokeColor = 'rgba(255, 255, 255, 0.24)',
    className = '',
  } = $props();

  let containerEl = $state(null);
  let canvasEl = $state(null);
  let drawFrameFn = null;
  let syncCameraPauseFn = null;

  // Immediate synchronous redraw on Light/Dark theme switch
  $effect(() => {
    void borderColor;
    void hoverFillColor;
    void hoverStrokeColor;
    drawFrameFn?.(performance.now());
  });

  // Pause RAF automatically while live webcam inference is active
  $effect(() => {
    syncCameraPauseFn?.(app.cameraActive);
  });

  const DIRS = {
    diagonal: [Math.SQRT1_2, -Math.SQRT1_2],
    up: [0, -1],
    down: [0, 1],
    left: [-1, 0],
    right: [1, 0],
    none: [0, 0],
  };

  onMount(() => {
    const container = containerEl;
    const canvas = canvasEl;
    if (!container || !canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const mqMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    const mqCoarse = window.matchMedia?.('(pointer: coarse)');
    let reduceMotion = Boolean(mqMotion?.matches);
    let isCoarse = Boolean(mqCoarse?.matches);
    let cameraPaused = Boolean(app.cameraActive);

    let rafId = 0;
    let lastTime = performance.now();
    let lastRenderAt = 0;
    let offsetX = 0;
    let offsetY = 0;
    let width = 1;
    let height = 1;
    let dpr = 1;
    let isMobileViewport = window.innerWidth < 768;
    let visible = true;
    let cachedRect = null;
    let cachedInvMatrix = null;
    let lastLocalPt = null;

    // Non-reactive hovered cell trail map: "gx,gy" -> alpha [0..1]
    const litCells = new Map();
    const cellKey = (gx, gy) => `${gx},${gy}`;

    function refreshGeometryCache() {
      cachedRect = container.getBoundingClientRect();
      const style = window.getComputedStyle(container.parentElement || container);
      const transform = style.transform;
      cachedInvMatrix = transform && transform !== 'none' ? new DOMMatrix(transform).inverse() : null;
    }

    function resize() {
      const rect = container.getBoundingClientRect();
      width = Math.max(1, container.clientWidth || rect.width);
      height = Math.max(1, container.clientHeight || rect.height);
      isMobileViewport = window.innerWidth < 768;
      dpr = isMobileViewport ? 1 : Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      refreshGeometryCache();
    }

    function clientToLocal(clientX, clientY) {
      if (!cachedRect) refreshGeometryCache();
      const rect = cachedRect;
      // Fast reject if outside axis-aligned bounds of rotated canvas
      if (
        clientX < rect.left - 8 ||
        clientX > rect.right + 8 ||
        clientY < rect.top - 8 ||
        clientY > rect.bottom + 8
      ) {
        return null;
      }

      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      let dx = clientX - cx;
      let dy = clientY - cy;

      if (cachedInvMatrix) {
        const pt = new DOMPoint(dx, dy).matrixTransform(cachedInvMatrix);
        dx = pt.x;
        dy = pt.y;
      }

      const lx = dx + width / 2;
      const ly = dy + height / 2;
      if (lx < 0 || lx > width || ly < 0 || ly > height) {
        return null;
      }
      return { x: lx, y: ly };
    }

    function touchCell(lx, ly, strength = 1) {
      const size = Math.max(12, squareSize);
      const gx = Math.floor((lx + offsetX) / size);
      const gy = Math.floor((ly + offsetY) / size);
      const primary = cellKey(gx, gy);
      if ((litCells.get(primary) || 0) < strength) {
        litCells.set(primary, strength);
      }
      // Subtle adjacent halo so the lit trail feels crisp and architectural
      const halo = strength * 0.28;
      for (const [nx, ny] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const k = cellKey(gx + nx, gy + ny);
        if ((litCells.get(k) || 0) < halo) litCells.set(k, halo);
      }
    }

    function onPointerMove(e) {
      if (!visible || cameraPaused || isCoarse || reduceMotion || e.pointerType === 'touch') return;
      const pt = clientToLocal(e.clientX, e.clientY);
      if (!pt) {
        lastLocalPt = null;
        return;
      }

      // Interpolate between consecutive pointer points so fast drags form an unbroken trail
      if (lastLocalPt) {
        const dist = Math.hypot(pt.x - lastLocalPt.x, pt.y - lastLocalPt.y);
        const steps = Math.min(8, Math.max(1, Math.ceil(dist / (squareSize * 0.45))));
        for (let s = 1; s <= steps; s++) {
          const t = s / steps;
          touchCell(
            lastLocalPt.x + (pt.x - lastLocalPt.x) * t,
            lastLocalPt.y + (pt.y - lastLocalPt.y) * t,
            0.75 + 0.25 * t
          );
        }
      } else {
        touchCell(pt.x, pt.y, 1);
      }
      lastLocalPt = pt;
      startLoop();
    }

    function onPointerExit() {
      lastLocalPt = null;
    }

    function drawFrame(now) {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
      lastTime = now;
      if (!visible) return;

      const size = Math.max(12, squareSize);
      if (!reduceMotion && !cameraPaused && speed > 0) {
        const [vx, vy] = DIRS[direction] || DIRS.diagonal;
        offsetX += vx * speed * 42 * dt;
        offsetY += vy * speed * 42 * dt;
      }

      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const startCol = Math.floor(offsetX / size) - 1;
      const endCol = Math.ceil((offsetX + width) / size) + 1;
      const startRow = Math.floor(offsetY / size) - 1;
      const endRow = Math.ceil((offsetY + height) / size) + 1;

      // Silky ~320ms alpha decay on hovered tile trail
      const decay = dt * 3.1;
      for (const [key, alpha] of litCells.entries()) {
        const nextAlpha = alpha - decay;
        if (nextAlpha <= 0.01) {
          litCells.delete(key);
          continue;
        }
        litCells.set(key, nextAlpha);
        const comma = key.indexOf(',');
        const gx = Number(key.slice(0, comma));
        const gy = Number(key.slice(comma + 1));
        const sx = gx * size - offsetX;
        const sy = gy * size - offsetY;
        if (sx + size < 0 || sx > width || sy + size < 0 || sy > height) continue;

        ctx.save();
        ctx.globalAlpha = nextAlpha;
        ctx.fillStyle = hoverFillColor;
        ctx.fillRect(sx + 0.5, sy + 0.5, size - 1, size - 1);
        ctx.strokeStyle = hoverStrokeColor;
        ctx.lineWidth = 1;
        ctx.strokeRect(sx + 0.5, sy + 0.5, size - 1, size - 1);
        ctx.restore();
      }

      ctx.strokeStyle = borderColor;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let c = startCol; c <= endCol; c++) {
        const x = Math.round(c * size - offsetX) + 0.5;
        ctx.moveTo(x, 0);
        ctx.lineTo(x, height);
      }
      for (let r = startRow; r <= endRow; r++) {
        const y = Math.round(r * size - offsetY) + 0.5;
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
      }
      ctx.stroke();
      ctx.restore();
    }

    function render(now) {
      rafId = 0;
      if (!visible || cameraPaused) return;
      const minFrameMs = isMobileViewport ? 33 : 0;
      if (!minFrameMs || now - lastRenderAt >= minFrameMs) {
        lastRenderAt = now;
        drawFrame(now);
      }
      if (!reduceMotion || litCells.size > 0) {
        rafId = requestAnimationFrame(render);
      }
    }

    function startLoop() {
      if (rafId || !visible || cameraPaused) return;
      lastTime = performance.now();
      rafId = requestAnimationFrame(render);
    }

    function stopLoop() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    }

    const onMediaChange = () => {
      reduceMotion = Boolean(mqMotion?.matches);
      isCoarse = Boolean(mqCoarse?.matches);
      if (reduceMotion || isCoarse) {
        litCells.clear();
        lastLocalPt = null;
      }
      if (!reduceMotion && visible && !cameraPaused) startLoop();
      else if (visible) drawFrame(performance.now());
    };

    syncCameraPauseFn = (paused) => {
      cameraPaused = Boolean(paused);
      if (cameraPaused) {
        lastLocalPt = null;
        stopLoop();
      } else if (visible && !reduceMotion) {
        startLoop();
      }
    };

    drawFrameFn = drawFrame;

    const ro = new ResizeObserver(() => {
      resize();
      if (visible) drawFrame(performance.now());
    });
    ro.observe(container);

    const io = new IntersectionObserver((entries) => {
      const nextVisible = entries.some((e) => e.isIntersecting);
      visible = nextVisible;
      if (nextVisible && !cameraPaused) startLoop();
      else {
        lastLocalPt = null;
        stopLoop();
      }
    });
    io.observe(container);

    const onVisChange = () => {
      if (document.hidden) {
        lastLocalPt = null;
        stopLoop();
      } else if (visible && !cameraPaused) {
        startLoop();
      }
    };

    const onScroll = () => {
      cachedRect = null;
      lastLocalPt = null;
    };

    mqMotion?.addEventListener('change', onMediaChange);
    mqCoarse?.addEventListener('change', onMediaChange);
    window.addEventListener('pointermove', onPointerMove, { passive: true });
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('blur', onPointerExit);
    document.documentElement.addEventListener('pointerleave', onPointerExit);
    document.addEventListener('visibilitychange', onVisChange);
    resize();
    if (!cameraPaused) startLoop();

    return () => {
      drawFrameFn = null;
      syncCameraPauseFn = null;
      stopLoop();
      ro.disconnect();
      io.disconnect();
      mqMotion?.removeEventListener('change', onMediaChange);
      mqCoarse?.removeEventListener('change', onMediaChange);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('blur', onPointerExit);
      document.documentElement.removeEventListener('pointerleave', onPointerExit);
      document.removeEventListener('visibilitychange', onVisChange);
    };
  });
</script>

<div bind:this={containerEl} class="squares-root {className}">
  <canvas bind:this={canvasEl} class="squares-canvas"></canvas>
</div>

<style>
  .squares-root {
    position: relative;
    width: 100%;
    height: 100%;
    overflow: hidden;
    pointer-events: auto;
  }

  .squares-canvas {
    position: absolute;
    inset: 0;
    display: block;
    pointer-events: auto;
  }
</style>
