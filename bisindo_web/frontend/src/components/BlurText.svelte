<script>
  import { onMount } from 'svelte';

  let {
    text = '',
    delay = 60,
    startDelay = 120,
    direction = 'bottom',
    animateBy = 'words',
    className = '',
  } = $props();

  let revealed = $state(false);

  const pieces = $derived.by(() => {
    if (animateBy === 'letters') {
      return Array.from(text).map((ch) => (ch === ' ' ? '\u00A0' : ch));
    }
    const words = text.split(' ');
    return words.map((w, i) => (i < words.length - 1 ? `${w}\u00A0` : w));
  });

  onMount(() => {
    const id = requestAnimationFrame(() => {
      revealed = true;
    });
    return () => cancelAnimationFrame(id);
  });
</script>

<span class="blur-text-line {className}" data-dir={direction} class:revealed>
  {#each pieces as piece, idx (idx)}
    <span class="blur-mask">
      <span
        class="blur-piece"
        style="transition-delay: {startDelay + idx * delay}ms;"
      >
        {piece}
      </span>
    </span>
  {/each}
</span>

<style>
  .blur-text-line {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
  }

  .blur-mask {
    display: inline-block;
    overflow: hidden;
    padding-bottom: 0.08em;
    margin-bottom: -0.08em;
  }

  .blur-piece {
    display: inline-block;
    opacity: 0;
    filter: blur(8px);
    transform: translateY(20px);
    will-change: transform, opacity, filter;
    transition:
      opacity 780ms cubic-bezier(0.22, 1, 0.36, 1),
      filter 820ms cubic-bezier(0.22, 1, 0.36, 1),
      transform 860ms cubic-bezier(0.22, 1, 0.36, 1);
  }

  .blur-text-line[data-dir='top'] .blur-piece {
    transform: translateY(-20px);
  }

  .blur-text-line.revealed .blur-piece {
    opacity: 1;
    filter: blur(0px);
    transform: translateY(0);
  }

  @media (prefers-reduced-motion: reduce) {
    .blur-piece {
      opacity: 1;
      filter: none;
      transform: none;
      transition: none;
    }
  }
</style>
