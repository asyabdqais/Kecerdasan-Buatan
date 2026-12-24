<script>
  import { onMount } from 'svelte';

  /**
   * React Bits `SplitText` — Staggered masked spring character/word rise reveal.
   */
  let {
    text = '',
    delay = 22,
    startDelay = 40,
    splitBy = 'chars', // 'chars' | 'words'
    className = '',
  } = $props();

  let revealed = $state(false);

  const tokens = $derived.by(() => {
    if (splitBy === 'words') {
      const words = text.split(' ');
      return words.map((w, i) => (i < words.length - 1 ? `${w}\u00A0` : w));
    }
    return Array.from(text).map((c) => (c === ' ' ? '\u00A0' : c));
  });

  onMount(() => {
    const id = requestAnimationFrame(() => {
      revealed = true;
    });
    return () => cancelAnimationFrame(id);
  });
</script>

<span class="split-root {className}" class:revealed>
  {#each tokens as tok, i (i)}
    <span class="split-mask">
      <span class="split-piece" style="transition-delay: {startDelay + i * delay}ms;">{tok}</span>
    </span>
  {/each}
</span>

<style>
  .split-root {
    display: inline-flex;
    flex-wrap: wrap;
  }

  .split-mask {
    display: inline-block;
    overflow: hidden;
    padding-bottom: 0.08em;
    margin-bottom: -0.08em;
  }

  .split-piece {
    display: inline-block;
    opacity: 0;
    transform: translate3d(0, 110%, 0);
    will-change: transform, opacity;
    transition:
      opacity 440ms cubic-bezier(0.16, 1, 0.3, 1),
      transform 560ms cubic-bezier(0.22, 1.12, 0.36, 1);
  }

  .split-root.revealed .split-piece {
    opacity: 1;
    transform: translate3d(0, 0, 0);
  }

  @media (prefers-reduced-motion: reduce) {
    .split-piece {
      opacity: 1;
      transform: none;
      transition: none;
    }
  }
</style>
