<script>
  import { onMount } from 'svelte';
  import { app } from '../lib/store.svelte.js';

  /**
   * React Bits-style `Particles` — Subtle drifting data nodes with soft cursor repulsion.
   * - Zero Svelte $state per mouse move; DPR capped at 1.5.
   * - Auto-pauses via IntersectionObserver, document.hidden, and active webcam sessions.
   * - Disables cursor repulsion on coarse touchscreens & honors prefers-reduced-motion.
   */
  let {
    count = 42,
    color = 'rgba(244, 244, 245, 0.34)',
    linkColor = 'rgba(255, 255, 255, 0.06)',
    speed = 0.25,
    connectDistance = 110,
    className = '',
  } = $props();

  let containerEl = $state(null);
  let canvasEl = $state(null);
  let redrawFn = null;
  let syncCameraPauseFn = null;

  $effect(() => {
    void color;
    void linkColor;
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
    let nodes = [];
    let cachedRect = null;
    const pointer = { x: 0, y: 0, active: false };

    function seed() {
      nodes = Array.from({ length: count }, (_, i) => {
        const angle = (i * 137.5 * Math.PI) / 180;
        return {
          x: Math.random() * width,
          y: Math.random() * height,
          vx: Math.cos(angle) * speed * (0.4 + Math.random() * 0.6),
          vy: Math.sin(angle) * speed * (0.4 + Math.random() * 0.6),
          r: 1.1 + Math.random() * 1.4,
          alpha: 0.35 + Math.random() * 0.65,
        };
      });
    }

    function resize() {
      width = Math.max(1, container.clientWidth);
      height = Math.max(1, container.clientHeight);
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      cachedRect = null;
      if (nodes.length === 0) seed();
      draw();
    }

    function draw() {
      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const maxSq = connectDistance * connectDistance;
      ctx.strokeStyle = linkColor;
      ctx.lineWidth = 1;
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const dx = a.x - b.x;
          const dy = a.y - b.y;
          const dSq = dx * dx + dy * dy;
          if (dSq < maxSq) {
            ctx.globalAlpha = 1 - Math.sqrt(dSq) / connectDistance;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
          }
        }
      }

      ctx.fillStyle = color;
      for (const n of nodes) {
        ctx.globalAlpha = n.alpha;
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    function tick() {
      rafId = 0;
      if (!visible || cameraPaused || reduceMotion) return;

      for (const n of nodes) {
        n.x += n.vx;
        n.y += n.vy;
        if (pointer.active && !isCoarse) {
          const dx = n.x - pointer.x;
          const dy = n.y - pointer.y;
          const dSq = dx * dx + dy * dy;
          if (dSq < 19600 && dSq > 4) {
            const d = Math.sqrt(dSq);
            const push = (1 - d / 140) * 1.15;
            n.x += (dx / d) * push;
            n.y += (dy / d) * push;
          }
        }
        if (n.x < -10) n.x = width + 10;
        if (n.x > width + 10) n.x = -10;
        if (n.y < -10) n.y = height + 10;
        if (n.y > height + 10) n.y = -10;
      }

      draw();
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
      pointer.x = e.clientX - cachedRect.left;
      pointer.y = e.clientY - cachedRect.top;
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
        stop();
        draw();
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

    redrawFn = draw;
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

<div bind:this={containerEl} class="particles-root {className}">
  <canvas bind:this={canvasEl} class="particles-canvas"></canvas>
</div>

<style>
  .particles-root {
    position: relative;
    width: 100%;
    height: 100%;
    overflow: hidden;
    pointer-events: auto;
  }
  .particles-canvas {
    position: absolute;
    inset: 0;
    display: block;
    pointer-events: auto;
  }
</style>
