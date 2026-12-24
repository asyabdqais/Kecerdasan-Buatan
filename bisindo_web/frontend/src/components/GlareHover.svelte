<script>
  /**
   * React Bits `GlareHover` — Diagonal silk metallic sheen sweeping cleanly
   * across obsidian cards on hover (distinct from radial SpotlightCard).
   */
  let {
    glareColor = 'rgba(255, 255, 255, 0.12)',
    duration = 650,
    padding = '20px',
    className = '',
    children,
  } = $props();
</script>

<div
  class="glare-card {className}"
  style="padding:{padding}; --glare-color:{glareColor}; --glare-ms:{duration}ms;"
>
  <span class="glare-beam" aria-hidden="true"></span>
  <div class="glare-body">
    {@render children?.()}
  </div>
</div>

<style>
  .glare-card {
    position: relative;
    overflow: hidden;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-card);
    box-shadow: var(--shadow-card);
    height: 100%;
    transition: border-color var(--t-fast) var(--ease), transform var(--t-base) var(--ease);
  }

  .glare-card:hover {
    border-color: var(--line-strong);
    transform: translateY(-2px);
  }

  .glare-beam {
    position: absolute;
    inset: 0;
    pointer-events: none;
    z-index: 1;
    background: linear-gradient(
      -45deg,
      transparent 35%,
      var(--glare-color) 50%,
      transparent 65%
    );
    background-size: 260% 260%;
    background-position: -120% -120%;
    background-repeat: no-repeat;
    transition: background-position var(--glare-ms) cubic-bezier(0.16, 1, 0.3, 1);
  }

  .glare-card:hover .glare-beam {
    background-position: 140% 140%;
  }

  .glare-body {
    position: relative;
    z-index: 2;
    height: 100%;
    display: flex;
    flex-direction: column;
  }

  @media (prefers-reduced-motion: reduce) {
    .glare-beam {
      display: none;
    }
  }
</style>
