<script>
  /**
   * React Bits `StarBorder` — Restrained orbiting hairline light shimmer around a pill CTA.
   */
  let {
    color = '#10B981',
    speed = '5s',
    className = '',
    onclick = undefined,
    children,
  } = $props();
</script>

<button
  type="button"
  class="star-border-btn {className}"
  style="--star-color:{color}; --star-speed:{speed};"
  {onclick}
>
  <span class="star-glow star-bottom" aria-hidden="true"></span>
  <span class="star-glow star-top" aria-hidden="true"></span>
  <span class="star-inner">
    {@render children?.()}
  </span>
</button>

<style>
  .star-border-btn {
    position: relative;
    display: inline-flex;
    padding: 1.5px;
    border: none;
    border-radius: var(--radius-pill);
    background: var(--line);
    overflow: hidden;
    cursor: pointer;
    transition: transform 180ms cubic-bezier(0.22, 1.2, 0.36, 1);
  }

  .star-border-btn:hover {
    transform: translateY(-2px) scale(1.02);
  }

  .star-border-btn:active {
    transform: scale(0.97);
  }

  .star-glow {
    position: absolute;
    width: 240%;
    height: 55%;
    border-radius: 50%;
    opacity: 0.78;
    pointer-events: none;
  }

  .star-bottom {
    right: -200%;
    bottom: -14px;
    background: radial-gradient(circle, var(--star-color), transparent 16%);
    animation: star-move-bottom var(--star-speed) linear infinite alternate;
  }

  .star-top {
    left: -200%;
    top: -14px;
    background: radial-gradient(circle, #F4F4F5, transparent 16%);
    animation: star-move-top var(--star-speed) linear infinite alternate;
  }

  .star-inner {
    position: relative;
    z-index: 1;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    height: 40px;
    padding: 0 20px;
    border-radius: var(--radius-pill);
    background: var(--bg-surface);
    color: var(--ink);
    font-size: 13.5px;
    font-weight: 600;
    border: 1px solid var(--line);
  }

  @keyframes star-move-bottom {
    0% { transform: translate(0%, 0%); opacity: 0.85; }
    100% { transform: translate(-80%, 0%); opacity: 0.25; }
  }

  @keyframes star-move-top {
    0% { transform: translate(0%, 0%); opacity: 0.85; }
    100% { transform: translate(80%, 0%); opacity: 0.25; }
  }

  @media (prefers-reduced-motion: reduce) {
    .star-glow { animation: none; }
  }
</style>
