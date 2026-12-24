<script>
  import { onMount } from 'svelte';

  /**
   * React Bits `Particles` — Subtle drifting data nodes with soft pointer parallax
   * and automatic IntersectionObserver pause when scrolled out of view.
   */
  let {
    count = 46,
    color = 'rgba(244, 244, 245, 0.34)',
    linkColor = 'rgba(255, 255, 255, 0.06)',
    speed = 0.25,
    connectDistance = 110,
    className = '',
  } = $props();

  let containerEl = $state(null);
  let canvasEl = $state(null);
  let redrawFn = null;

  $effect(() => {
    void color;
    void linkColor;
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
    let nodes = [];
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
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      if (nodes.length === 0) seed();
      draw();
    }

    function draw() {
      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      // Subtle connecting filaments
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

      // Draw crisp monochrome nodes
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
      if (!visible) return;
      if (!reduceMotion) {
        for (const n of nodes) {
          n.x += n.vx;
          n.y += n.vy;
          if (pointer.active) {
            const dx = pointer.x - n.x;
            const dy = pointer.y - n.y;
            const dSq = dx * dx + dy * dy;
            if (dSq < 18000 && dSq > 9) {
              n.x -= dx * 0.002;
              n.y -= dy * 0.002;
            }
          }
          if (n.x < -10) n.x = width + 10;
          if (n.x > width + 10) n.x = -10;
          if (n.y < -10) n.y = height + 10;
          if (n.y > height + 10) n.y = -10;
        }
      }
      draw();
      if (!reduceMotion) {
        rafId = requestAnimationFrame(tick);
      }
    }

    function start() {
      if (!rafId && visible && !reduceMotion) {
        rafId = requestAnimationFrame(tick);
      }
    }

    function stop() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    }

    function onMove(e) {
      const rect = container.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      pointer.active = x >= 0 && x <= rect.width && y >= 0 && y <= rect.height;
      pointer.x = x;
      pointer.y = y;
    }

    redrawFn = draw;
    const ro = new ResizeObserver(resize);
    ro.observe(container);
    const io = new IntersectionObserver((entries) => {
      visible = entries.some((e) => e.isIntersecting);
      if (visible) start();
      else stop();
    });
    io.observe(container);

    window.addEventListener('pointermove', onMove, { passive: true });
    resize();
    start();

    return () => {
      redrawFn = null;
      stop();
      ro.disconnect();
      io.disconnect();
      window.removeEventListener('pointermove', onMove);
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
  }
  .particles-canvas {
    position: absolute;
    inset: 0;
    display: block;
  }
</style>
