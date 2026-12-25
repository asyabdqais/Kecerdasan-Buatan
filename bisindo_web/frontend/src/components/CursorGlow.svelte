<script>
  import { onMount } from 'svelte';
  import { app } from '../lib/store.svelte.js';

  /**
   * Ultra-lightweight Ambient Cursor Glow.
   * - Single DOM node, pure CSS radial-gradient (zero blur filter, zero mix-blend-mode).
   * - Zero Svelte $state updates on mouse move; single rafScheduled guard (0 idle RAF).
   * - Automatically disabled on touchscreens, prefers-reduced-motion, and active webcam sessions.
   */

  let glowEl = $state(null);

  // Fade out immediately whenever webcam inference is active
  $effect(() => {
    const camBusy = app.cameraActive;
    if (camBusy && glowEl) {
      glowEl.style.opacity = '0';
    }
  });

  onMount(() => {
    const el = glowEl;
    if (!el) return;

    const mqFine = window.matchMedia?.('(pointer: fine)');
    const mqMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)');

    let active = Boolean((mqFine ? mqFine.matches : true) && !(mqMotion ? mqMotion.matches : false));
    let latestX = -500;
    let latestY = -500;
    let rafScheduled = false;
    let rafId = 0;
    let shown = false;

    const hideGlow = () => {
      if (shown) {
        shown = false;
        el.style.opacity = '0';
      }
    };

    const syncEligibility = () => {
      active = Boolean((mqFine ? mqFine.matches : true) && !(mqMotion ? mqMotion.matches : false));
      if (!active) {
        hideGlow();
        if (rafId) {
          cancelAnimationFrame(rafId);
          rafId = 0;
          rafScheduled = false;
        }
      }
    };

    const flush = () => {
      rafScheduled = false;
      rafId = 0;
      if (!active || app.cameraActive) {
        hideGlow();
        return;
      }
      el.style.transform = `translate3d(${(latestX - 210).toFixed(1)}px, ${(latestY - 210).toFixed(1)}px, 0)`;
      if (!shown) {
        shown = true;
        el.style.opacity = '1';
      }
    };

    const onPointerMove = (e) => {
      if (!active || app.cameraActive || e.pointerType === 'touch') return;
      latestX = e.clientX;
      latestY = e.clientY;
      if (!rafScheduled) {
        rafScheduled = true;
        rafId = requestAnimationFrame(flush);
      }
    };

    const onLeave = () => hideGlow();

    const onVisibility = () => {
      if (document.hidden) hideGlow();
    };

    mqFine?.addEventListener('change', syncEligibility);
    mqMotion?.addEventListener('change', syncEligibility);
    window.addEventListener('pointermove', onPointerMove, { passive: true });
    document.documentElement.addEventListener('pointerleave', onLeave);
    window.addEventListener('blur', onLeave);
    document.addEventListener('visibilitychange', onVisibility);

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      mqFine?.removeEventListener('change', syncEligibility);
      mqMotion?.removeEventListener('change', syncEligibility);
      window.removeEventListener('pointermove', onPointerMove);
      document.documentElement.removeEventListener('pointerleave', onLeave);
      window.removeEventListener('blur', onLeave);
      document.removeEventListener('visibilitychange', onVisibility);
    };
  });
</script>

<div bind:this={glowEl} class="ambient-cursor-glow" aria-hidden="true"></div>

<style>
  .ambient-cursor-glow {
    position: fixed;
    top: 0;
    left: 0;
    width: 420px;
    height: 420px;
    border-radius: 9999px;
    pointer-events: none;
    z-index: 30;
    opacity: 0;
    transform: translate3d(-500px, -500px, 0);
    transition: opacity 300ms ease;
    will-change: transform;
    background: radial-gradient(
      circle,
      rgba(255, 255, 255, 0.045) 0%,
      rgba(16, 185, 129, 0.015) 38%,
      transparent 70%
    );
  }

  :global([data-theme="light"]) .ambient-cursor-glow {
    background: radial-gradient(
      circle,
      rgba(9, 9, 11, 0.035) 0%,
      transparent 65%
    );
  }

  @media (pointer: coarse), (prefers-reduced-motion: reduce) {
    .ambient-cursor-glow {
      display: none;
    }
  }
</style>
