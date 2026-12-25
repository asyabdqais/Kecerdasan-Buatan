<script>
  import { onMount } from 'svelte';
  import { app } from '../lib/store.svelte.js';

  /**
   * React Bits-style `Waves` — Architectural contour lines with smooth cursor ripple ease-out.
   * - Zero Svelte $state per mouse move; DPR capped at 1.5.
   * - Auto-pauses when offscreen, tab hidden, coarse touchscreens, or active webcam.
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
  let syncCameraPauseFn = null;

  $effect(() => {
    void lineColor;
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
    let phase = 0;
    let cachedRect = null;
    const pointer = { x: 0.5, y: 0.5, active: false };
    let pointerStrength = 0;

    function resize() {
      width = Math.max(1, container.clientWidth);
      height = Math.max(1, container.clientHeight);
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      cachedRect = null;
      draw(phase);
    }

    function draw(t) {
      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      ctx.strokeStyle = lineColor;
      ctx.lineWidth = 1;

      const stepX = 18;
      const canRipple = pointerStrength > 0.004 && !reduceMotion && !isCoarse;
      for (let i = 0; i < lineCount; i++) {
        const baseY = (height / (lineCount + 1)) * (i + 1);
        const freq = 0.0045 + i * 0.00055;
        ctx.beginPath();
        for (let x = 0; x <= width + stepX; x += stepX) {
          let y = baseY + Math.sin(x * freq + t + i * 0.7) * amplitude;
          y += Math.cos(x * freq * 0.5 - t * 0.7 + i) * (amplitude * 0.45);
          if (canRipple) {
            const dx = x - pointer.x * width;
            const dy = baseY - pointer.y * height;
            const d = Math.hypot(dx, dy);
            if (d < 160) {
              y += Math.sin((1 - d / 160) * Math.PI) * 12 * pointerStrength * (dy >= 0 ? 1 : -1);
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
      if (!visible || cameraPaused || reduceMotion) return;
      phase = now * speed;
      const target = pointer.active && !isCoarse ? 1 : 0;
      pointerStrength += (target - pointerStrength) * 0.12;
      if (Math.abs(target - pointerStrength) < 0.004) pointerStrength = target;
      draw(phase);
      rafId = requestAnimationFrame(tick);
    }

    function start() {
      if (!rafId && visible && !reduceMotion && !cameraPaused) {
        rafId = requestAnimationFrame(tick);
      }
    }

    function stop() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    }

    function onEnter() {
      if (visible && !isCoarse && !cameraPaused) cachedRect = container.getBoundingClientRect();
    }

    function onMove(e) {
      if (!visible || isCoarse || cameraPaused || e.pointerType === 'touch') return;
      if (!cachedRect) cachedRect = container.getBoundingClientRect();
      pointer.active = true;
      pointer.x = (e.clientX - cachedRect.left) / Math.max(1, cachedRect.width);
      pointer.y = (e.clientY - cachedRect.top) / Math.max(1, cachedRect.height);
    }

    function onLeave() {
      cachedRect = null;
      pointer.active = false;
    }

    const onMediaChange = () => {
      reduceMotion = Boolean(mqMotion?.matches);
      isCoarse = Boolean(mqCoarse?.matches);
      if (reduceMotion) {
        pointer.active = false;
        pointerStrength = 0;
        stop();
        draw(phase);
      } else if (visible && !cameraPaused) {
        start();
      }
    };

    const onVis = () => {
      if (document.hidden) {
        pointer.active = false;
        stop();
      } else if (visible && !cameraPaused) {
        start();
      }
    };

    syncCameraPauseFn = (paused) => {
      cameraPaused = Boolean(paused);
      if (cameraPaused) {
        pointer.active = false;
        stop();
      } else if (visible && !reduceMotion) {
        start();
      }
    };

    redrawFn = () => draw(phase);
    const ro = new ResizeObserver(resize);
    ro.observe(container);
    const io = new IntersectionObserver((entries) => {
      visible = entries.some((e) => e.isIntersecting);
      if (visible && !cameraPaused) start();
      else {
        pointer.active = false;
        stop();
      }
    });
    io.observe(container);

    mqMotion?.addEventListener('change', onMediaChange);
    mqCoarse?.addEventListener('change', onMediaChange);
    container.addEventListener('pointerenter', onEnter, { passive: true });
    container.addEventListener('pointermove', onMove, { passive: true });
    container.addEventListener('pointerleave', onLeave, { passive: true });
    document.addEventListener('visibilitychange', onVis);
    resize();
    if (!cameraPaused) start();

    return () => {
      redrawFn = null;
      syncCameraPauseFn = null;
      stop();
      ro.disconnect();
      io.disconnect();
      mqMotion?.removeEventListener('change', onMediaChange);
      mqCoarse?.removeEventListener('change', onMediaChange);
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
    pointer-events: auto;
  }
  .waves-canvas {
    position: absolute;
    inset: 0;
    display: block;
    pointer-events: auto;
  }
</style>
