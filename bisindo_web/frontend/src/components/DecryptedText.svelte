<script>
  import { onMount } from 'svelte';

  /**
   * React Bits `DecryptedText` — Subtle sequential character-scramble decode animation.
   */
  let {
    text = '',
    speed = 32,
    characters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#%',
    animateOnHover = false,
    className = '',
  } = $props();

  let spanEl = $state(null);
  let display = $state('');
  let timer = 0;

  function runDecode(target) {
    clearInterval(timer);
    const reduceMotion =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduceMotion || !target) {
      display = target;
      return;
    }

    let revealed = 0;
    timer = window.setInterval(() => {
      revealed += 1;
      const chars = Array.from(target);
      display = chars
        .map((ch, idx) => {
          if (ch === ' ' || ch === '·' || idx < revealed) return ch;
          return characters[Math.floor(Math.random() * characters.length)];
        })
        .join('');
      if (revealed >= chars.length) {
        clearInterval(timer);
        display = target;
      }
    }, speed);
  }

  onMount(() => {
    const el = spanEl;
    const onEnter = () => {
      if (animateOnHover) runDecode(text);
    };
    el?.addEventListener('pointerenter', onEnter);
    return () => {
      el?.removeEventListener('pointerenter', onEnter);
      clearInterval(timer);
    };
  });

  $effect(() => {
    runDecode(text);
  });
</script>

<span bind:this={spanEl} class="decrypted-text {className}">
  {display || text}
</span>

<style>
  .decrypted-text {
    display: inline-block;
  }
</style>
