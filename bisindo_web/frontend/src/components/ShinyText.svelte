<script>
  /**
   * React Bits `ShinyText` — Subtle monochrome metallic light sweep across text.
   */
  let {
    text = '',
    speed = 4.2,
    disabled = false,
    className = '',
  } = $props();
</script>

<span
  class="shiny-text {className}"
  class:disabled
  style="--shine-speed: {speed}s;"
>
  {text}
</span>

<style>
  .shiny-text {
    display: inline-block;
    background: linear-gradient(
      115deg,
      var(--ink-secondary) 22%,
      var(--ink) 48%,
      var(--ink-secondary) 74%
    );
    background-size: 220% 100%;
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
    animation: shiny-sweep var(--shine-speed, 4.2s) linear infinite;
  }

  .shiny-text.disabled {
    animation: none;
    background: none;
    color: var(--ink-secondary);
  }

  @keyframes shiny-sweep {
    0% { background-position: 120% 0; }
    100% { background-position: -120% 0; }
  }

  @media (prefers-reduced-motion: reduce) {
    .shiny-text {
      animation: none;
      background: none;
      color: var(--ink);
    }
  }
</style>
