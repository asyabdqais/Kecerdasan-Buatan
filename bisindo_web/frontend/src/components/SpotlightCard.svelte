<script>
  import { onMount } from 'svelte';

  let {
    spotlightColor = 'rgba(255, 255, 255, 0.06)',
    borderGlowColor = 'rgba(255, 255, 255, 0.22)',
    spotlightSize = 230,
    proximity = 80,
    smoothing = 0.28,
    className = '',
    as = 'article',
    onclick = undefined,
    children,
  } = $props();

  let rootEl = $state(null);
  let lightEl = $state(null);
  let edgeEl = $state(null);

  onMount(() => {
    const root = rootEl;
    const light = lightEl;
    const edge = edgeEl;
    if (!root || !light || !edge) return;

    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    const state = { x: 0, y: 0, presence: 0 };
    const pointer = { x: 0, y: 0, active: false };
    let raf = 0;
    let last = 0;
    let alive = true;

    const paint = () => {
      const fill = `radial-gradient(circle ${spotlightSize}px at ${state.x.toFixed(1)}px ${state.y.toFixed(1)}px, ${spotlightColor} 0%, transparent 72%)`;
      const rim = `radial-gradient(circle ${Math.round(spotlightSize * 0.68)}px at ${state.x.toFixed(1)}px ${state.y.toFixed(1)}px, ${borderGlowColor} 0%, transparent 70%)`;
      light.style.background = fill;
      light.style.opacity = String(state.presence);
      edge.style.background = rim;
      edge.style.opacity = String(state.presence);
    };

    const tick = (now) => {
      raf = 0;
      if (!alive) return;
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;

      const rect = root.getBoundingClientRect();
      let tx = state.x;
      let ty = state.y;
      let target = 0;

      if (pointer.active) {
        tx = pointer.x - rect.left;
        ty = pointer.y - rect.top;
        const gap = Math.hypot(
          Math.max(0, -tx, tx - rect.width),
          Math.max(0, -ty, ty - rect.height)
        );
        if (gap === 0) target = 1;
        else if (proximity > 0) target = Math.max(0, 1 - gap / proximity) ** 2;
      }

      if (state.presence < 0.02 && target > 0) {
        state.x = tx;
        state.y = ty;
      }

      const follow = reduce ? 1 : 1 - Math.exp(-dt / (0.015 + smoothing * 0.22));
      state.x += (tx - state.x) * follow;
      state.y += (ty - state.y) * follow;

      const fade = reduce ? 1 : 1 - Math.exp(-dt / (target > state.presence ? 0.1 : 0.3));
      state.presence += (target - state.presence) * fade;
      if (Math.abs(target - state.presence) < 0.002) state.presence = target;

      paint();

      const moving = Math.abs(tx - state.x) > 0.15 || Math.abs(ty - state.y) > 0.15;
      if (moving || state.presence !== target) {
        raf = requestAnimationFrame(tick);
      }
    };

    const wake = () => {
      if (raf || !alive) return;
      last = performance.now();
      raf = requestAnimationFrame(tick);
    };

    const onMove = (e) => {
      pointer.x = e.clientX;
      pointer.y = e.clientY;
      pointer.active = true;
      wake();
    };

    const onLeave = (e) => {
      if (e.relatedTarget) return;
      pointer.active = false;
      wake();
    };

    window.addEventListener('pointermove', onMove, { passive: true });
    document.addEventListener('pointerout', onLeave);

    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      window.removeEventListener('pointermove', onMove);
      document.removeEventListener('pointerout', onLeave);
    };
  });
</script>

{#if as === 'button'}
  <button bind:this={rootEl} type="button" class="spotlight-card {className}" {onclick}>
    <span bind:this={lightEl} class="spotlight-fill" aria-hidden="true"></span>
    <span bind:this={edgeEl} class="spotlight-edge" aria-hidden="true"></span>
    <div class="spotlight-content">
      {@render children?.()}
    </div>
  </button>
{:else}
  <article bind:this={rootEl} class="spotlight-card {className}">
    <span bind:this={lightEl} class="spotlight-fill" aria-hidden="true"></span>
    <span bind:this={edgeEl} class="spotlight-edge" aria-hidden="true"></span>
    <div class="spotlight-content">
      {@render children?.()}
    </div>
  </article>
{/if}

<style>
  .spotlight-card {
    position: relative;
    isolation: isolate;
    overflow: hidden;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-card);
    box-shadow: var(--shadow-card);
  }

  .spotlight-fill {
    position: absolute;
    inset: 0;
    z-index: 0;
    border-radius: inherit;
    pointer-events: none;
    opacity: 0;
  }

  .spotlight-edge {
    position: absolute;
    inset: -1px;
    z-index: 2;
    border-radius: inherit;
    padding: 1px;
    pointer-events: none;
    opacity: 0;
    -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
    -webkit-mask-composite: xor;
    mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0);
  }

  .spotlight-content {
    position: relative;
    z-index: 1;
    height: 100%;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
</style>
