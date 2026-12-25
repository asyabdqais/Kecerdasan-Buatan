<script>
  import { onMount } from 'svelte';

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

  // Trigger an immediate synchronous redraw whenever theme colors change
  // so View Transition snapshots capture the exact new Light/Dark grid colors on frame 1
  $effect(() => {
    void borderColor;
    void hoverFillColor;
    void hoverStrokeColor;
    drawFrameFn?.(performance.now());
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

    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    let reduceMotion = Boolean(mq?.matches);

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

    // Smoothed lit cells map: key -> opacity [0..1]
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
      // Measure CSS layout dimensions (pre-transform) so tilted parent fills cleanly
      width = Math.max(1, container.clientWidth || rect.width);
      height = Math.max(1, container.clientHeight || rect.height);
      isMobileViewport = window.innerWidth < 768;
      // Cap DPR at 1.5 on desktop and 1 on mobile for buttery 60fps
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
      if (lx < -squareSize || lx > width + squareSize || ly < -squareSize || ly > height + squareSize) {
        return null;
      }
      return { x: lx, y: ly };
    }

    function onPointerMove(e) {
      if (!visible || e.pointerType === 'touch') return;
      const pt = clientToLocal(e.clientX, e.clientY);
      if (!pt) return;
      const size = Math.max(12, squareSize);
      const gx = Math.floor((pt.x + offsetX) / size);
      const gy = Math.floor((pt.y + offsetY) / size);
      litCells.set(cellKey(gx, gy), 1);
      // Soft neighbor trail
      for (const [nx, ny] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const k = cellKey(gx + nx, gy + ny);
        if ((litCells.get(k) || 0) < 0.32) litCells.set(k, 0.32);
      }
      if (reduceMotion) startLoop();
    }

    function drawFrame(now) {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
      lastTime = now;

      if (visible) {
        const size = Math.max(12, squareSize);
        if (!reduceMotion && speed > 0) {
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

        for (const [key, alpha] of litCells.entries()) {
          const nextAlpha = alpha - dt * 1.55;
          if (nextAlpha <= 0.01) {
            litCells.delete(key);
            continue;
          }
          litCells.set(key, nextAlpha);
          const [gx, gy] = key.split(',').map(Number);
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
    }

    function render(now) {
      rafId = 0;
      if (!visible) return;
      // Throttle background grid to ~30fps on mobile phones to save battery & keep scroll buttery
      const minFrameMs = isMobileViewport ? 33 : 0;
      if (!minFrameMs || now - lastRenderAt >= minFrameMs) {
        lastRenderAt = now;
        drawFrame(now);
      }
      // In reduced-motion mode, keep static grid visible without spinning RAF once hover fades out
      if (!reduceMotion || litCells.size > 0) {
        rafId = requestAnimationFrame(render);
      }
    }

    function startLoop() {
      if (rafId || !visible) return;
      lastTime = performance.now();
      rafId = requestAnimationFrame(render);
    }

    function stopLoop() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    }

    const onMotionChange = () => {
      reduceMotion = Boolean(mq?.matches);
      if (!reduceMotion && visible) startLoop();
      else if (visible) drawFrame(performance.now());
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
      if (nextVisible) startLoop();
      else stopLoop();
    });
    io.observe(container);

    const onVisChange = () => {
      if (document.hidden) stopLoop();
      else if (visible) startLoop();
    };

    const onScroll = () => { cachedRect = null; };

    mq?.addEventListener('change', onMotionChange);
    window.addEventListener('pointermove', onPointerMove, { passive: true });
    window.addEventListener('scroll', onScroll, { passive: true });
    document.addEventListener('visibilitychange', onVisChange);
    resize();
    startLoop();

    return () => {
      drawFrameFn = null;
      stopLoop();
      ro.disconnect();
      io.disconnect();
      mq?.removeEventListener('change', onMotionChange);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('scroll', onScroll);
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
