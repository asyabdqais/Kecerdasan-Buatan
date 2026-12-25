<script>
  /**
   * Zero-lag Magnet wrapper:
   * - Local pointer listeners only (no global window mousemove, no Spring RAF loops).
   * - Direct DOM transform with smooth CSS spring easing.
   */
  let {
    strength = 5.5,
    disabled = false,
    className = '',
    children,
  } = $props();

  let wrapEl = $state(null);
  let innerEl = $state(null);
  let cachedRect = null;

  function onEnter(e) {
    if (disabled || !wrapEl || e.pointerType === 'touch') return;
    cachedRect = wrapEl.getBoundingClientRect();
  }

  function onMove(e) {
    if (disabled || !wrapEl || !innerEl || e.pointerType === 'touch') return;
    if (!cachedRect) cachedRect = wrapEl.getBoundingClientRect();
    const dx = (e.clientX - (cachedRect.left + cachedRect.width / 2)) / strength;
    const dy = (e.clientY - (cachedRect.top + cachedRect.height / 2)) / strength;
    innerEl.style.transform = `translate3d(${dx.toFixed(2)}px, ${dy.toFixed(2)}px, 0)`;
  }

  function onLeave() {
    cachedRect = null;
    if (innerEl) innerEl.style.transform = 'translate3d(0px, 0px, 0)';
  }
</script>

<span
  bind:this={wrapEl}
  role="presentation"
  class="magnet-wrap {className}"
  onpointerenter={onEnter}
  onpointermove={onMove}
  onpointerleave={onLeave}
>
  <span bind:this={innerEl} class="magnet-inner">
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
    transition: transform 240ms cubic-bezier(0.22, 1.2, 0.36, 1);
  }

  @media (prefers-reduced-motion: reduce) {
    .magnet-inner {
      transform: none !important;
      transition: none;
    }
  }
</style>
