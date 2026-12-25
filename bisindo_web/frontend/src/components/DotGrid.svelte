<script>
  import { onMount } from 'svelte';

  /**
   * React Bits `DotGrid` — Interactive cursor-reactive dot matrix.
   * Supports `interactive={false}` for lightweight static rendering on webcam/ML pages,
   * and pauses RAF automatically when scrolled out of view.
   */
  let {
    dotSize = 2.2,
    gap = 26,
    baseColor = 'rgba(255, 255, 255, 0.14)',
    activeColor = 'rgba(244, 244, 245, 0.65)',
    proximity = 120,
    interactive = true,
    className = '',
  } = $props();

  let containerEl = $state(null);
  let canvasEl = $state(null);
  let redrawFn = null;

  $effect(() => {
    void baseColor;
    void activeColor;
    void interactive;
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
    const pointer = { x: -9999, y: -9999, active: false };
    const smooth = { x: -9999, y: -9999 };

    function resize() {
      width = Math.max(1, container.clientWidth);
      height = Math.max(1, container.clientHeight);
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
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
      const canReact = interactive && !reduceMotion && pointer.active;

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
              const ease = t * t;
              radius = dotSize * (0.5 + ease * 1.15);
              fill = activeColor;
              if (dist > 1) {
                dx = (vx / dist) * ease * 5;
                dy = (vy / dist) * ease * 5;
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

    function tick() {
      rafId = 0;
      if (!visible || !interactive || reduceMotion) return;
      smooth.x += (pointer.x - smooth.x) * 0.18;
      smooth.y += (pointer.y - smooth.y) * 0.18;
      draw();
      if (pointer.active && (Math.abs(pointer.x - smooth.x) > 0.4 || Math.abs(pointer.y - smooth.y) > 0.4)) {
        rafId = requestAnimationFrame(tick);
      }
    }

    function wake() {
      if (!rafId && visible && interactive && !reduceMotion) {
        rafId = requestAnimationFrame(tick);
      }
    }

    let cachedRect = null;

    function onPointerEnter() {
      if (interactive && visible) cachedRect = container.getBoundingClientRect();
    }

    function onPointerMove(e) {
      if (!interactive || !visible || e.pointerType === 'touch') return;
      if (!cachedRect) cachedRect = container.getBoundingClientRect();
      const lx = e.clientX - cachedRect.left;
      const ly = e.clientY - cachedRect.top;
      if (!pointer.active) {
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
        draw();
      }
    }

    const onVis = () => {
      if (document.hidden && rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    };

    redrawFn = draw;

    const ro = new ResizeObserver(() => { cachedRect = null; resize(); });
    ro.observe(container);
    const io = new IntersectionObserver((entries) => {
      visible = entries.some((e) => e.isIntersecting);
      if (!visible && rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      } else if (visible) {
        draw();
      }
    });
    io.observe(container);

    container.addEventListener('pointerenter', onPointerEnter, { passive: true });
    container.addEventListener('pointermove', onPointerMove, { passive: true });
    container.addEventListener('pointerleave', onPointerLeave, { passive: true });
    document.addEventListener('visibilitychange', onVis);
    resize();

    return () => {
      redrawFn = null;
      cancelAnimationFrame(rafId);
      ro.disconnect();
      io.disconnect();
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
  }
  .dotgrid-canvas {
    position: absolute;
    inset: 0;
    display: block;
  }
</style>
