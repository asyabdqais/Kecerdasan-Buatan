<script>
  /**
   * Zero-lag SpotlightCard:
   * - Local pointer listeners only (no global window mousemove, no RAF loops).
   * - Caches bounding rect on pointerenter; updates CSS vars directly on the DOM node.
   * - Zero Svelte reactive state updates per mouse pixel.
   */
  let {
    spotlightColor = 'rgba(255, 255, 255, 0.06)',
    borderGlowColor = 'rgba(255, 255, 255, 0.22)',
    spotlightSize = 230,
    className = '',
    as = 'article',
    onclick = undefined,
    children,
  } = $props();

  let rootEl = $state(null);
  let cachedRect = null;

  function onEnter(e) {
    if (!rootEl || e.pointerType === 'touch') return;
    cachedRect = rootEl.getBoundingClientRect();
    rootEl.style.setProperty('--sx', `${(e.clientX - cachedRect.left).toFixed(1)}px`);
    rootEl.style.setProperty('--sy', `${(e.clientY - cachedRect.top).toFixed(1)}px`);
    rootEl.style.setProperty('--spot-op', '1');
  }

  function onMove(e) {
    if (!rootEl || e.pointerType === 'touch') return;
    if (!cachedRect) cachedRect = rootEl.getBoundingClientRect();
    rootEl.style.setProperty('--sx', `${(e.clientX - cachedRect.left).toFixed(1)}px`);
    rootEl.style.setProperty('--sy', `${(e.clientY - cachedRect.top).toFixed(1)}px`);
  }

  function onLeave() {
    cachedRect = null;
    if (rootEl) rootEl.style.setProperty('--spot-op', '0');
  }

  const varStyle = $derived(
    `--spot-color:${spotlightColor};--edge-color:${borderGlowColor};--spot-size:${spotlightSize}px;--edge-size:${Math.round(spotlightSize * 0.68)}px;`
  );
</script>

{#if as === 'button'}
  <button
    bind:this={rootEl}
    type="button"
    class="spotlight-card {className}"
    style={varStyle}
    onpointerenter={onEnter}
    onpointermove={onMove}
    onpointerleave={onLeave}
    {onclick}
  >
    <span class="spotlight-fill" aria-hidden="true"></span>
    <span class="spotlight-edge" aria-hidden="true"></span>
    <div class="spotlight-content">
      {@render children?.()}
    </div>
  </button>
{:else}
  <article
    bind:this={rootEl}
    class="spotlight-card {className}"
    style={varStyle}
    onpointerenter={onEnter}
    onpointermove={onMove}
    onpointerleave={onLeave}
  >
    <span class="spotlight-fill" aria-hidden="true"></span>
    <span class="spotlight-edge" aria-hidden="true"></span>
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
    --sx: 50%;
    --sy: 50%;
    --spot-op: 0;
  }

  .spotlight-fill {
    position: absolute;
    inset: 0;
    z-index: 0;
    border-radius: inherit;
    pointer-events: none;
    opacity: var(--spot-op, 0);
    background: radial-gradient(circle var(--spot-size, 230px) at var(--sx) var(--sy), var(--spot-color), transparent 72%);
    transition: opacity 220ms ease;
  }

  .spotlight-edge {
    position: absolute;
    inset: -1px;
    z-index: 2;
    border-radius: inherit;
    padding: 1px;
    pointer-events: none;
    opacity: var(--spot-op, 0);
    background: radial-gradient(circle var(--edge-size, 156px) at var(--sx) var(--sy), var(--edge-color), transparent 70%);
    -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
    -webkit-mask-composite: xor;
    mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0);
    transition: opacity 220ms ease;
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
