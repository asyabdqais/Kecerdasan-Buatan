<script>
  import { onMount } from 'svelte';
  import { Spring } from 'svelte/motion';

  /**
   * React Bits `Magnet` — Subtle magnetic spring attraction on primary CTA controls.
   */
  let {
    padding = 42,
    strength = 5.5,
    disabled = false,
    className = '',
    children,
  } = $props();

  let wrapEl = $state(null);
  const mx = new Spring(0, { stiffness: 0.16, damping: 0.45 });
  const my = new Spring(0, { stiffness: 0.16, damping: 0.45 });

  onMount(() => {
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    if (reduce) return;

    const onMove = (e) => {
      if (disabled || !wrapEl) {
        mx.target = 0;
        my.target = 0;
        return;
      }
      const rect = wrapEl.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const dx = e.clientX - cx;
      const dy = e.clientY - cy;
      if (
        Math.abs(dx) < rect.width / 2 + padding &&
        Math.abs(dy) < rect.height / 2 + padding
      ) {
        mx.target = dx / strength;
        my.target = dy / strength;
      } else {
        mx.target = 0;
        my.target = 0;
      }
    };

    const onLeave = () => {
      mx.target = 0;
      my.target = 0;
    };

    window.addEventListener('pointermove', onMove, { passive: true });
    document.addEventListener('pointerleave', onLeave);
    return () => {
      window.removeEventListener('pointermove', onMove);
      document.removeEventListener('pointerleave', onLeave);
    };
  });
</script>

<span bind:this={wrapEl} class="magnet-wrap {className}">
  <span
    class="magnet-inner"
    style="transform: translate3d({mx.current.toFixed(2)}px, {my.current.toFixed(2)}px, 0);"
  >
    {@render children?.()}
  </span>
</span>

<style>
  .magnet-wrap {
    display: inline-flex;
    position: relative;
  }
  .magnet-inner {
    display: inline-flex;
    will-change: transform;
  }
</style>
