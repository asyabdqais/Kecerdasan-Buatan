<script>
  import { Spring } from 'svelte/motion';

  /**
   * React Bits `TiltedCard` — Smooth 3D spring pointer-tracking tilt card
   * with restrained obsidian sheen and scale lift on hover.
   */
  let {
    rotateAmplitude = 10,
    scaleOnHover = 1.035,
    padding = '14px',
    as = 'button',
    onclick = undefined,
    className = '',
    children,
  } = $props();

  let el = $state(null);
  const rx = new Spring(0, { stiffness: 0.14, damping: 0.42 });
  const ry = new Spring(0, { stiffness: 0.14, damping: 0.42 });
  const sc = new Spring(1, { stiffness: 0.18, damping: 0.48 });
  let glareX = $state(50);
  let glareY = $state(50);
  let hovered = $state(false);

  function onMove(e) {
    if (!el) return;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    const rect = el.getBoundingClientRect();
    const px = (e.clientX - rect.left) / Math.max(1, rect.width);
    const py = (e.clientY - rect.top) / Math.max(1, rect.height);
    rx.target = (0.5 - py) * rotateAmplitude * 2;
    ry.target = (px - 0.5) * rotateAmplitude * 2;
    sc.target = scaleOnHover;
    glareX = Math.round(px * 100);
    glareY = Math.round(py * 100);
    hovered = true;
  }

  function onLeave() {
    rx.target = 0;
    ry.target = 0;
    sc.target = 1;
    hovered = false;
  }

  const transformStyle = $derived(
    `transform: perspective(800px) rotateX(${rx.current.toFixed(2)}deg) rotateY(${ry.current.toFixed(2)}deg) scale(${sc.current.toFixed(3)});`
  );
</script>

{#if as === 'button'}
  <button
    bind:this={el}
    type="button"
    class="tilted-card {className}"
    style="{transformStyle} padding:{padding};"
    onpointermove={onMove}
    onpointerleave={onLeave}
    {onclick}
  >
    <span
      class="tilted-sheen"
      class:visible={hovered}
      style="background: radial-gradient(circle at {glareX}% {glareY}%, rgba(255,255,255,0.09) 0%, transparent 65%);"
      aria-hidden="true"
    ></span>
    <div class="tilted-inner">
      {@render children?.()}
    </div>
  </button>
{:else}
  <div
    bind:this={el}
    role="presentation"
    class="tilted-card {className}"
    style="{transformStyle} padding:{padding};"
    onpointermove={onMove}
    onpointerleave={onLeave}
  >
    <span
      class="tilted-sheen"
      class:visible={hovered}
      style="background: radial-gradient(circle at {glareX}% {glareY}%, rgba(255,255,255,0.09) 0%, transparent 65%);"
      aria-hidden="true"
    ></span>
    <div class="tilted-inner">
      {@render children?.()}
    </div>
  </div>
{/if}

<style>
  .tilted-card {
    position: relative;
    width: 100%;
    overflow: hidden;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-card-sm);
    box-shadow: var(--shadow-card);
    color: var(--ink);
    text-align: left;
    cursor: pointer;
    will-change: transform;
    transition: border-color var(--t-fast) var(--ease), box-shadow var(--t-base) var(--ease);
  }

  .tilted-card:hover {
    border-color: var(--line-strong);
    box-shadow: var(--shadow-card-hover);
  }

  .tilted-sheen {
    position: absolute;
    inset: 0;
    pointer-events: none;
    opacity: 0;
    transition: opacity 220ms ease;
    z-index: 1;
  }

  .tilted-sheen.visible {
    opacity: 1;
  }

  .tilted-inner {
    position: relative;
    z-index: 2;
    display: flex;
    flex-direction: column;
    height: 100%;
  }
</style>
