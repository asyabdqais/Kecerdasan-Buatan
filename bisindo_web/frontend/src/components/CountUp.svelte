<script>
  import { onMount } from 'svelte';

  let {
    to = 0,
    decimals = 1,
    duration = 1050,
    delay = 320,
    suffix = '',
    prefix = '',
    className = '',
  } = $props();

  let displayValue = $state(0);
  let mounted = $state(false);
  let rafId = 0;
  let timerId = 0;

  function animateTo(target, fromVal, waitMs) {
    cancelAnimationFrame(rafId);
    clearTimeout(timerId);

    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    if (reduceMotion) {
      displayValue = target;
      return;
    }

    const startAnim = () => {
      const startTime = performance.now();
      const tick = (now) => {
        const t = Math.min(1, (now - startTime) / Math.max(120, duration));
        // Smooth expo/cubic ease-out
        const eased = 1 - Math.pow(1 - t, 3);
        displayValue = fromVal + (target - fromVal) * eased;
        if (t < 1) {
          rafId = requestAnimationFrame(tick);
        } else {
          displayValue = target;
        }
      };
      rafId = requestAnimationFrame(tick);
    };

    if (waitMs > 0) {
      timerId = window.setTimeout(startAnim, waitMs);
    } else {
      startAnim();
    }
  }

  onMount(() => {
    mounted = true;
    return () => {
      cancelAnimationFrame(rafId);
      clearTimeout(timerId);
    };
  });

  let hasRun = false;
  $effect(() => {
    const target = Number(to) || 0;
    if (!mounted) return;
    if (!hasRun) {
      hasRun = true;
      animateTo(target, 0, delay);
    } else {
      animateTo(target, displayValue, 0);
    }
  });

  const formatted = $derived(
    decimals > 0 ? displayValue.toFixed(decimals) : String(Math.round(displayValue))
  );
</script>

<span class="tabular {className}">{prefix}{formatted}{suffix}</span>
