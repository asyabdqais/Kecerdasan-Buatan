<script>
  import { onMount } from 'svelte';

  /**
   * React Bits `ClickSpark` — Minimalist 8-ray micro-spark burst on click.
   */
  let {
    sparkColor = '#F4F4F5',
    sparkSize = 9,
    sparkRadius = 18,
    sparkCount = 8,
    duration = 380,
    className = '',
    children,
  } = $props();

  let wrapEl = $state(null);
  let canvasEl = $state(null);
  let sparks = [];
  let rafId = 0;

  onMount(() => {
    const canvas = canvasEl;
    const wrap = wrapEl;
    if (!canvas || !wrap) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    function syncSize() {
      const rect = wrap.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round(rect.width * dpr));
      canvas.height = Math.max(1, Math.round(rect.height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function draw(now) {
      rafId = 0;
      const rect = wrap.getBoundingClientRect();
      ctx.clearRect(0, 0, rect.width, rect.height);

      sparks = sparks.filter((s) => {
        const elapsed = now - s.t0;
        if (elapsed >= duration) return false;
        const p = elapsed / duration;
        const eased = p * (2 - p);
        const dist = eased * sparkRadius;
        const len = sparkSize * (1 - eased);
        const x1 = s.x + dist * Math.cos(s.angle);
        const y1 = s.y + dist * Math.sin(s.angle);
        const x2 = s.x + (dist + len) * Math.cos(s.angle);
        const y2 = s.y + (dist + len) * Math.sin(s.angle);

        ctx.strokeStyle = sparkColor;
        ctx.globalAlpha = 1 - p;
        ctx.lineWidth = 1.6;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
        return true;
      });
      ctx.globalAlpha = 1;

      if (sparks.length > 0) {
        rafId = requestAnimationFrame(draw);
      }
    }

    function onPointerDown(e) {
      if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
      syncSize();
      const rect = wrap.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      const now = performance.now();
      for (let i = 0; i < sparkCount; i++) {
        sparks.push({ x, y, angle: (2 * Math.PI * i) / sparkCount, t0: now });
      }
      if (!rafId) rafId = requestAnimationFrame(draw);
    }

    const ro = new ResizeObserver(syncSize);
    ro.observe(wrap);
    wrap.addEventListener('pointerdown', onPointerDown, { passive: true });
    syncSize();

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      wrap.removeEventListener('pointerdown', onPointerDown);
    };
  });
</script>

<div bind:this={wrapEl} class="clickspark-wrap {className}">
  <canvas bind:this={canvasEl} class="clickspark-canvas" aria-hidden="true"></canvas>
  {@render children?.()}
</div>

<style>
  .clickspark-wrap {
    position: relative;
    display: inline-flex;
  }

  .clickspark-canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
    z-index: 20;
  }
</style>
