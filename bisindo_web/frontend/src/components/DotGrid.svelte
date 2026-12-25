<script>
  import { onMount } from 'svelte';
  import { app } from '../lib/store.svelte.js';

  /**
   * React Bits-style `DotGrid` — Cursor-reactive dot matrix with smooth ease-back to rest.
   * - Zero Svelte $state per mouse move; DPR capped at 1.5.
   * - Sleeps RAF at 0% idle CPU when pointer leaves and dots finish easing back.
   * - Auto-pauses when offscreen, tab hidden, coarse touchscreens, or active webcam.
   */
  let {
    dotSize = 2.2,
    gap = 26,
    baseColor = 'rgba(255, 255, 255, 0.14)',
    activeColor = 'rgba(244, 244, 245, 0.65)',
    proximity = 124,
    interactive = true,
    className = '',
  } = $props();

  let containerEl = $state(null);
  let canvasEl = $state(null);
  let redrawFn = null;
  let syncCameraPauseFn = null;

  $effect(() => {
    void baseColor;
    void activeColor;
    void interactive;
    redrawFn?.();
  });

  $effect(() => {
    syncCameraPauseFn?.(app.cameraActive);
  });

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

    let width = 1;
    let height = 1;
    let dpr = 1;
    let visible = true;
    let rafId = 0;
    let lastTime = performance.now();
    let cachedRect = null;

    const pointer = { x: -9999, y: -9999, active: false };
    const smooth = { x: -9999, y: -9999 };
    let influence = 0; // Smoothly eases 0 <-> 1 so dots glide back to rest on leave

    function resize() {
      width = Math.max(1, container.clientWidth);
      height = Math.max(1, container.clientHeight);
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      cachedRect = null;
      draw();
    }

    function draw() {
      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const cols = Math.ceil(width / gap) + 1;
      const rows = Math.ceil(height / gap) + 1;
      const offsetX = (width - (cols - 1) * gap) / 2;
      const offsetY = (height - (rows - 1) * gap) / 2;
      const proxSq = proximity * proximity;
      const canReact = interactive && !reduceMotion && !isCoarse && !cameraPaused && influence > 0.004;

      for (let r = 0; r < rows; r++) {
        const y = offsetY + r * gap;
        for (let c = 0; c < cols; c++) {
          const x = offsetX + c * gap;
          let radius = dotSize * 0.5;
          let fill = baseColor;
          let dx = 0;
          let dy = 0;

          if (canReact) {
            const vx = x - smooth.x;
            const vy = y - smooth.y;
            const dSq = vx * vx + vy * vy;
            if (dSq < proxSq) {
              const dist = Math.sqrt(dSq);
              const t = 1 - dist / proximity;
              const ease = t * t * influence;
              radius = dotSize * (0.5 + ease * 1.2);
              if (ease > 0.08) fill = activeColor;
              if (dist > 1) {
                dx = (vx / dist) * ease * 6;
                dy = (vy / dist) * ease * 6;
              }
            }
          }

          ctx.beginPath();
          ctx.arc(x + dx, y + dy, radius, 0, Math.PI * 2);
          ctx.fillStyle = fill;
          ctx.fill();
        }
      }
      ctx.restore();
    }

    function tick(now) {
      rafId = 0;
      if (!visible || !interactive || reduceMotion || isCoarse || cameraPaused) return;

      const dt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
      lastTime = now;

      const lerp = 1 - Math.pow(1 - 0.2, dt * 60);
      smooth.x += (pointer.x - smooth.x) * lerp;
      smooth.y += (pointer.y - smooth.y) * lerp;

      const targetInf = pointer.active ? 1 : 0;
      const infSpeed = pointer.active ? 7.5 : 4.2;
      influence += (targetInf - influence) * Math.min(1, dt * infSpeed);
      if (Math.abs(targetInf - influence) < 0.004) influence = targetInf;

      draw();

      const moving = pointer.active && (Math.abs(pointer.x - smooth.x) > 0.35 || Math.abs(pointer.y - smooth.y) > 0.35);
      if (moving || influence !== targetInf) {
        rafId = requestAnimationFrame(tick);
      }
    }

    function wake() {
      if (!rafId && visible && interactive && !reduceMotion && !isCoarse && !cameraPaused) {
        lastTime = performance.now();
        rafId = requestAnimationFrame(tick);
      }
    }

    function stop() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    }

    function onPointerEnter() {
      if (interactive && visible && !cameraPaused && !isCoarse) {
        cachedRect = container.getBoundingClientRect();
      }
    }

    function onPointerMove(e) {
      if (!interactive || !visible || cameraPaused || isCoarse || reduceMotion || e.pointerType === 'touch') return;
      if (!cachedRect) cachedRect = container.getBoundingClientRect();
      const lx = e.clientX - cachedRect.left;
      const ly = e.clientY - cachedRect.top;
      if (!pointer.active && influence < 0.05) {
        smooth.x = lx;
        smooth.y = ly;
      }
      pointer.x = lx;
      pointer.y = ly;
      pointer.active = true;
      wake();
    }

    function onPointerLeave() {
      cachedRect = null;
      if (pointer.active) {
        pointer.active = false;
        wake(); // Smoothly ease dots back to rest before pausing RAF
      }
    }

    const onMediaChange = () => {
      reduceMotion = Boolean(mqMotion?.matches);
      isCoarse = Boolean(mqCoarse?.matches);
      if (reduceMotion || isCoarse) {
        pointer.active = false;
        influence = 0;
        stop();
        draw();
      }
    };

    const onVis = () => {
      if (document.hidden) {
        pointer.active = false;
        influence = 0;
        stop();
      }
    };

    syncCameraPauseFn = (paused) => {
      cameraPaused = Boolean(paused);
      if (cameraPaused) {
        pointer.active = false;
        influence = 0;
        stop();
        draw();
      }
    };

    redrawFn = draw;

    const ro = new ResizeObserver(resize);
    ro.observe(container);
    const io = new IntersectionObserver((entries) => {
      visible = entries.some((e) => e.isIntersecting);
      if (!visible) {
        pointer.active = false;
        influence = 0;
        stop();
      } else {
        draw();
      }
    });
    io.observe(container);

    mqMotion?.addEventListener('change', onMediaChange);
    mqCoarse?.addEventListener('change', onMediaChange);
    container.addEventListener('pointerenter', onPointerEnter, { passive: true });
    container.addEventListener('pointermove', onPointerMove, { passive: true });
    container.addEventListener('pointerleave', onPointerLeave, { passive: true });
    document.addEventListener('visibilitychange', onVis);
    resize();

    return () => {
      redrawFn = null;
      syncCameraPauseFn = null;
      stop();
      ro.disconnect();
      io.disconnect();
      mqMotion?.removeEventListener('change', onMediaChange);
      mqCoarse?.removeEventListener('change', onMediaChange);
      container.removeEventListener('pointerenter', onPointerEnter);
      container.removeEventListener('pointermove', onPointerMove);
      container.removeEventListener('pointerleave', onPointerLeave);
      document.removeEventListener('visibilitychange', onVis);
    };
  });
</script>

<div bind:this={containerEl} class="dotgrid-root {className}">
  <canvas bind:this={canvasEl} class="dotgrid-canvas"></canvas>
</div>

<style>
  .dotgrid-root {
    position: relative;
    width: 100%;
    height: 100%;
    overflow: hidden;
    pointer-events: auto;
  }
  .dotgrid-canvas {
    position: absolute;
    inset: 0;
    display: block;
    pointer-events: auto;
  }
</style>
