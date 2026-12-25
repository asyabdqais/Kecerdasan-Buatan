<script>
  import { onMount } from 'svelte';

  /**
   * React Bits `Waves` — Restrained dark architectural contour wave lines
   * reacting gently to cursor motion (ideal for mathematical manifold / PCA headers).
   */
  let {
    lineColor = 'rgba(255, 255, 255, 0.065)',
    lineCount = 8,
    amplitude = 14,
    speed = 0.00075,
    className = '',
  } = $props();

  let containerEl = $state(null);
  let canvasEl = $state(null);
  let redrawFn = null;

  $effect(() => {
    void lineColor;
    redrawFn?.();
  });

  onMount(() => {
    const container = containerEl;
    const canvas = canvasEl;
    if (!container || !canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    let width = 1;
    let height = 1;
    let dpr = 1;
    let visible = true;
    let rafId = 0;
    let phase = 0;
    const pointer = { x: 0.5, y: 0.5, active: false };

    function resize() {
      width = Math.max(1, container.clientWidth);
      height = Math.max(1, container.clientHeight);
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      draw(0);
    }

    function draw(t) {
      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      ctx.strokeStyle = lineColor;
      ctx.lineWidth = 1;

      const stepX = 18;
      for (let i = 0; i < lineCount; i++) {
        const baseY = (height / (lineCount + 1)) * (i + 1);
        const freq = 0.0045 + i * 0.00055;
        ctx.beginPath();
        for (let x = 0; x <= width + stepX; x += stepX) {
          let y = baseY + Math.sin(x * freq + t + i * 0.7) * amplitude;
          y += Math.cos(x * freq * 0.5 - t * 0.7 + i) * (amplitude * 0.45);
          if (pointer.active && !reduceMotion) {
            const dx = x - pointer.x * width;
            const dy = baseY - pointer.y * height;
            const d = Math.hypot(dx, dy);
            if (d < 160) {
              y += Math.sin((1 - d / 160) * Math.PI) * 12 * (dy >= 0 ? 1 : -1);
            }
          }
          if (x === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
      ctx.restore();
    }

    function tick(now) {
      rafId = 0;
      if (!visible) return;
      phase = now * speed;
      draw(phase);
      if (!reduceMotion) {
        rafId = requestAnimationFrame(tick);
      }
    }

    function start() {
      if (!rafId && visible && !reduceMotion) rafId = requestAnimationFrame(tick);
    }

    function stop() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    }

    let cachedRect = null;

    function onEnter() {
      if (visible) cachedRect = container.getBoundingClientRect();
    }

    function onMove(e) {
      if (!visible || e.pointerType === 'touch') return;
      if (!cachedRect) cachedRect = container.getBoundingClientRect();
      pointer.active = true;
      pointer.x = (e.clientX - cachedRect.left) / Math.max(1, cachedRect.width);
      pointer.y = (e.clientY - cachedRect.top) / Math.max(1, cachedRect.height);
    }

    function onLeave() {
      cachedRect = null;
      pointer.active = false;
    }

    const onVis = () => {
      if (document.hidden) stop();
      else if (visible) start();
    };

    redrawFn = () => draw(phase);
    const ro = new ResizeObserver(() => { cachedRect = null; resize(); });
    ro.observe(container);
    const io = new IntersectionObserver((entries) => {
      visible = entries.some((e) => e.isIntersecting);
      if (visible) start();
      else stop();
    });
    io.observe(container);

    container.addEventListener('pointerenter', onEnter, { passive: true });
    container.addEventListener('pointermove', onMove, { passive: true });
    container.addEventListener('pointerleave', onLeave, { passive: true });
    document.addEventListener('visibilitychange', onVis);
    resize();
    start();

    return () => {
      redrawFn = null;
      stop();
      ro.disconnect();
      io.disconnect();
      container.removeEventListener('pointerenter', onEnter);
      container.removeEventListener('pointermove', onMove);
      container.removeEventListener('pointerleave', onLeave);
      document.removeEventListener('visibilitychange', onVis);
    };
  });
</script>

<div bind:this={containerEl} class="waves-root {className}">
  <canvas bind:this={canvasEl} class="waves-canvas"></canvas>
</div>

<style>
  .waves-root {
    position: relative;
    width: 100%;
    height: 100%;
    overflow: hidden;
  }
  .waves-canvas {
    position: absolute;
    inset: 0;
    display: block;
  }
</style>
