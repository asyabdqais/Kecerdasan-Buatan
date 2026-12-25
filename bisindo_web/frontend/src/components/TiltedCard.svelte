<script>
  /**
   * Zero-lag TiltedCard:
   * - Direct DOM transform & CSS custom properties (--gx, --gy), zero Svelte state per pixel.
   * - Caches bounding rect on pointerenter; no Spring RAF loops.
   */
  let {
    rotateAmplitude = 9,
    scaleOnHover = 1.03,
    padding = '14px',
    as = 'button',
    onclick = undefined,
    className = '',
    children,
  } = $props();

  let el = $state(null);
  let cachedRect = null;

  function onEnter(e) {
    if (!el || e.pointerType === 'touch') return;
    cachedRect = el.getBoundingClientRect();
    el.style.setProperty('--sheen-op', '1');
  }

  function onMove(e) {
    if (!el || e.pointerType === 'touch') return;
    if (!cachedRect) cachedRect = el.getBoundingClientRect();
    const px = Math.max(0, Math.min(1, (e.clientX - cachedRect.left) / Math.max(1, cachedRect.width)));
    const py = Math.max(0, Math.min(1, (e.clientY - cachedRect.top) / Math.max(1, cachedRect.height)));
    const rx = ((0.5 - py) * rotateAmplitude * 1.8).toFixed(2);
    const ry = ((px - 0.5) * rotateAmplitude * 1.8).toFixed(2);
    el.style.transform = `perspective(800px) rotateX(${rx}deg) rotateY(${ry}deg) scale(${scaleOnHover})`;
    el.style.setProperty('--gx', `${Math.round(px * 100)}%`);
    el.style.setProperty('--gy', `${Math.round(py * 100)}%`);
  }

  function onLeave() {
    cachedRect = null;
    if (!el) return;
    el.style.setProperty('--sheen-op', '0');
    el.style.transform = '';
  }
</script>

{#if as === 'button'}
  <button
    bind:this={el}
    type="button"
    class="tilted-card {className}"
    style="padding:{padding};"
    onpointerenter={onEnter}
    onpointermove={onMove}
    onpointerleave={onLeave}
    {onclick}
  >
    <span class="tilted-sheen" aria-hidden="true"></span>
    <div class="tilted-inner">
      {@render children?.()}
    </div>
  </button>
{:else}
  <div
    bind:this={el}
    role="presentation"
    class="tilted-card {className}"
    style="padding:{padding};"
    onpointerenter={onEnter}
    onpointermove={onMove}
    onpointerleave={onLeave}
  >
    <span class="tilted-sheen" aria-hidden="true"></span>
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
    --gx: 50%;
    --gy: 50%;
    --sheen-op: 0;
    transition:
      transform 220ms cubic-bezier(0.16, 1, 0.3, 1),
      border-color var(--t-fast) var(--ease),
      box-shadow var(--t-base) var(--ease);
  }

  .tilted-card:hover {
    border-color: var(--line-strong);
    box-shadow: var(--shadow-card-hover);
  }

  .tilted-sheen {
    position: absolute;
    inset: 0;
    pointer-events: none;
    opacity: var(--sheen-op, 0);
    background: radial-gradient(circle at var(--gx) var(--gy), rgba(255, 255, 255, 0.08) 0%, transparent 65%);
    transition: opacity 200ms ease;
    z-index: 1;
  }

  .tilted-inner {
    position: relative;
    z-index: 2;
    display: flex;
    flex-direction: column;
    height: 100%;
  }

  @media (prefers-reduced-motion: reduce) {
    .tilted-card {
      transform: none !important;
      transition: border-color var(--t-fast) var(--ease);
    }
    .tilted-sheen { display: none; }
  }
</style>
