<script>
  import { onMount } from 'svelte';

  /**
   * Contextual Custom Cursor for Isyarat · BISINDO Vision AI.
   * - Desktop fine-pointer only; automatically disables on touch & prefers-reduced-motion.
   * - GPU-only transforms (translate3d / scale / opacity), zero layout thrashing.
   * - Sleeps RAF loop at 0% idle CPU when pointer settles and wakes on next pointermove.
   */

  let enabled = $state(false);
  let visible = $state(false);
  let pressed = $state(false);
  let mode = $state('default'); // 'default' | 'pointer' | 'text' | 'grab' | 'target' | 'precision' | 'native'
  let targetAccent = $state('neutral'); // 'neutral' | 'balloon' | 'ood'
  let pulses = $state([]);

  let dotEl = $state(null);
  let ringEl = $state(null);

  let rafId = 0;
  let lastFrame = 0;
  let pulseSeq = 0;

  let pointerX = -200;
  let pointerY = -200;
  let ringX = -200;
  let ringY = -200;
  let ringTargetX = -200;
  let ringTargetY = -200;
  let hasInitialPos = false;

  // Cached magnetic center (computed only when hovered element changes — zero per-frame layout reads)
  let magnetEl = null;
  let magnetCenterX = 0;
  let magnetCenterY = 0;
  let lastHoverTarget = null;
  let targetHoverHost = null;

  const MAGNET_SELECTOR = '.magnet-wrap, .solid-pill-cta, .command-submit, .pill-cta, .btn-ink';
  const TEXT_SELECTOR =
    'input:not([type="checkbox"]):not([type="radio"]):not([type="range"]):not([type="file"]):not([type="button"]):not([type="submit"]), textarea, [contenteditable="true"], [contenteditable=""]';

  function syncHtmlCursorClass(active) {
    if (typeof document === 'undefined') return;
    document.documentElement.classList.toggle('has-custom-cursor', active);
  }

  function applyTransforms() {
    if (dotEl) {
      dotEl.style.transform = `translate3d(${pointerX.toFixed(2)}px, ${pointerY.toFixed(2)}px, 0)`;
    }
    if (ringEl) {
      ringEl.style.transform = `translate3d(${ringX.toFixed(2)}px, ${ringY.toFixed(2)}px, 0)`;
    }
  }

  function computeRingTarget() {
    if (magnetEl && mode === 'pointer') {
      ringTargetX = pointerX + (magnetCenterX - pointerX) * 0.28;
      ringTargetY = pointerY + (magnetCenterY - pointerY) * 0.28;
    } else {
      ringTargetX = pointerX;
      ringTargetY = pointerY;
    }
  }

  function tick(now) {
    rafId = 0;
    if (!enabled) return;

    const dt = Math.min(0.05, Math.max(0.001, (now - lastFrame) / 1000));
    lastFrame = now;

    if (mode === 'target') syncTargetAccent();
    computeRingTarget();
    // Frame-rate independent lerp (~0.16 at 60fps)
    const alpha = 1 - Math.pow(1 - 0.16, dt * 60);
    ringX += (ringTargetX - ringX) * alpha;
    ringY += (ringTargetY - ringY) * alpha;

    applyTransforms();

    const dist = Math.hypot(ringTargetX - ringX, ringTargetY - ringY);
    if (dist >= 0.05) {
      rafId = requestAnimationFrame(tick);
    } else {
      ringX = ringTargetX;
      ringY = ringTargetY;
      applyTransforms();
    }
  }

  function wakeLoop() {
    if (!enabled || rafId) return;
    lastFrame = performance.now();
    rafId = requestAnimationFrame(tick);
  }

  function stopLoop() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
  }

  function resolveContext(rawTarget) {
    const el = rawTarget instanceof Element ? rawTarget : null;
    if (!el) {
      magnetEl = null;
      targetHoverHost = null;
      mode = 'default';
      targetAccent = 'neutral';
      return;
    }

    // Keep native OS cursor cleanly visible over native dropdowns / file inputs
    if (el.closest('select, option, input[type="file"]')) {
      magnetEl = null;
      targetHoverHost = null;
      mode = 'native';
      targetAccent = 'neutral';
      return;
    }

    // 1. Text inputs -> thin I-beam caret
    if (el.closest(TEXT_SELECTOR)) {
      magnetEl = null;
      targetHoverHost = null;
      mode = 'text';
      targetAccent = 'neutral';
      return;
    }

    // 2. Social/anchor links always resolve to pointer even inside a grab card
    const anchor = el.closest('a[href]');
    if (anchor) {
      targetHoverHost = null;
      mode = 'pointer';
      targetAccent = 'neutral';
      cacheMagnet(anchor);
      return;
    }

    // 3. Explicit data-cursor attributes (grab, target, precision, pointer)
    const customHost = el.closest('[data-cursor]');
    if (customHost) {
      const kind = customHost.getAttribute('data-cursor');
      if (kind === 'grab') {
        magnetEl = null;
        targetHoverHost = null;
        mode = 'grab';
        targetAccent = 'neutral';
        return;
      }
      if (kind === 'target') {
        magnetEl = null;
        targetHoverHost = customHost;
        mode = 'target';
        syncTargetAccent();
        return;
      }
      if (kind === 'precision') {
        magnetEl = null;
        targetHoverHost = null;
        mode = 'precision';
        targetAccent = 'neutral';
        return;
      }
      if (kind === 'pointer') {
        targetHoverHost = null;
        mode = 'pointer';
        targetAccent = 'neutral';
        cacheMagnet(customHost);
        return;
      }
    }

    // 4. Semantic interactive elements (buttons, tabs, role=button)
    const interactive = el.closest('button:not(:disabled), [role="button"], [role="tab"], [role="switch"], label[for]');
    if (interactive) {
      targetHoverHost = null;
      mode = 'pointer';
      targetAccent = 'neutral';
      cacheMagnet(interactive);
      return;
    }

    magnetEl = null;
    targetHoverHost = null;
    mode = 'default';
    targetAccent = 'neutral';
  }

  function cacheMagnet(el) {
    const host = el.closest(MAGNET_SELECTOR);
    if (host) {
      if (magnetEl !== host) {
        magnetEl = host;
        const rect = host.getBoundingClientRect();
        magnetCenterX = rect.left + rect.width / 2;
        magnetCenterY = rect.top + rect.height / 2;
      }
    } else {
      magnetEl = null;
    }
  }

  function syncTargetAccent() {
    if (!targetHoverHost) {
      targetAccent = 'neutral';
      return;
    }
    const hoverState = targetHoverHost.getAttribute('data-balloon-hover') || 'neutral';
    targetAccent = hoverState === 'ood' ? 'ood' : hoverState === 'balloon' ? 'balloon' : 'neutral';
  }

  function emitPulse(x, y) {
    const id = ++pulseSeq;
    const tone = mode === 'target' ? targetAccent : 'neutral';
    pulses = [...pulses.slice(-3), { id, x, y, tone }];
    window.setTimeout(() => {
      pulses = pulses.filter((p) => p.id !== id);
    }, 280);
  }

  onMount(() => {
    const mqFine = window.matchMedia?.('(pointer: fine) and (hover: hover)');
    const mqCoarse = window.matchMedia?.('(pointer: coarse), (hover: none)');
    const mqMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)');

    const evaluateEnabled = () => {
      const fine = mqFine ? mqFine.matches : true;
      const coarse = mqCoarse ? mqCoarse.matches : false;
      const reduced = mqMotion ? mqMotion.matches : false;
      const next = fine && !coarse && !reduced;
      enabled = next;
      syncHtmlCursorClass(next);
      if (!next) {
        visible = false;
        stopLoop();
      }
    };

    evaluateEnabled();
    mqFine?.addEventListener('change', evaluateEnabled);
    mqCoarse?.addEventListener('change', evaluateEnabled);
    mqMotion?.addEventListener('change', evaluateEnabled);

    const onPointerMove = (e) => {
      // Automatically disengage on touch interactions on hybrid devices
      if (e.pointerType === 'touch') {
        visible = false;
        syncHtmlCursorClass(false);
        return;
      }
      if (!enabled) return;
      syncHtmlCursorClass(true);

      pointerX = e.clientX;
      pointerY = e.clientY;

      if (!hasInitialPos) {
        ringX = pointerX;
        ringY = pointerY;
        ringTargetX = pointerX;
        ringTargetY = pointerY;
        hasInitialPos = true;
      }

      if (!visible) visible = true;

      // Keep grab mode locked while actively pulling a lanyard card
      if (!(pressed && mode === 'grab')) {
        if (e.target !== lastHoverTarget) {
          lastHoverTarget = e.target;
          resolveContext(e.target);
        } else if (mode === 'target') {
          syncTargetAccent();
        }
      }

      // Update precision dot synchronously with zero frame lag
      if (dotEl) {
        dotEl.style.transform = `translate3d(${pointerX.toFixed(2)}px, ${pointerY.toFixed(2)}px, 0)`;
      }
      wakeLoop();
    };

    const onPointerDown = (e) => {
      if (!enabled || e.pointerType === 'touch') return;
      pointerX = e.clientX;
      pointerY = e.clientY;
      pressed = true;
      if (e.target !== lastHoverTarget) {
        lastHoverTarget = e.target;
        resolveContext(e.target);
      }
      if (mode !== 'native' && mode !== 'text') {
        emitPulse(pointerX, pointerY);
      }
      wakeLoop();
    };

    const onPointerUp = (e) => {
      if (!enabled) return;
      pressed = false;
      if (e.target) {
        lastHoverTarget = e.target;
        resolveContext(e.target);
      }
      wakeLoop();
    };

    const onMouseLeave = () => {
      visible = false;
      pressed = false;
      magnetEl = null;
      lastHoverTarget = null;
    };

    const onMouseEnter = () => {
      if (enabled && hasInitialPos) visible = true;
    };

    const onScroll = () => {
      // Invalidate cached magnet bounding box on scroll
      magnetEl = null;
      lastHoverTarget = null;
    };

    const onVisibility = () => {
      if (document.hidden) {
        visible = false;
        pressed = false;
        stopLoop();
      }
    };

    window.addEventListener('pointermove', onPointerMove, { passive: true });
    window.addEventListener('pointerdown', onPointerDown, { passive: true });
    window.addEventListener('pointerup', onPointerUp, { passive: true });
    window.addEventListener('pointercancel', onPointerUp, { passive: true });
    window.addEventListener('blur', onMouseLeave);
    window.addEventListener('scroll', onScroll, { passive: true });
    document.documentElement.addEventListener('mouseleave', onMouseLeave);
    document.documentElement.addEventListener('mouseenter', onMouseEnter);
    document.addEventListener('visibilitychange', onVisibility);

    return () => {
      stopLoop();
      syncHtmlCursorClass(false);
      mqFine?.removeEventListener('change', evaluateEnabled);
      mqCoarse?.removeEventListener('change', evaluateEnabled);
      mqMotion?.removeEventListener('change', evaluateEnabled);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointerup', onPointerUp);
      window.removeEventListener('pointercancel', onPointerUp);
      window.removeEventListener('blur', onMouseLeave);
      window.removeEventListener('scroll', onScroll);
      document.documentElement.removeEventListener('mouseleave', onMouseLeave);
      document.documentElement.removeEventListener('mouseenter', onMouseEnter);
      document.removeEventListener('visibilitychange', onVisibility);
    };
  });
</script>

{#if enabled}
  <div
    class="cc-layer"
    class:visible={visible && mode !== 'native'}
    data-mode={mode}
    data-accent={targetAccent}
    aria-hidden="true"
  >
    <!-- Expanding Click Ring Pulses -->
    {#each pulses as p (p.id)}
      <span
        class="cc-pulse"
        class:emerald={p.tone === 'balloon'}
        class:coral={p.tone === 'ood'}
        style="transform: translate3d({p.x.toFixed(1)}px, {p.y.toFixed(1)}px, 0);"
      ></span>
    {/each}

    <!-- Outer Spring Ring / Pill / Crosshair -->
    <div bind:this={ringEl} class="cc-pos cc-ring-pos">
      <div
        class="cc-ring-visual"
        class:is-pressed={pressed}
        class:is-pointer={mode === 'pointer'}
        class:is-text={mode === 'text'}
        class:is-grab={mode === 'grab'}
        class:is-target={mode === 'target'}
        class:is-precision={mode === 'precision'}
        class:accent-balloon={mode === 'target' && targetAccent === 'balloon'}
        class:accent-ood={mode === 'target' && targetAccent === 'ood'}
      >
        {#if mode === 'grab'}
          <span class="cc-grab-pill">{pressed ? 'LEPAS' : 'TARIK'}</span>
        {:else if mode === 'target'}
          <span class="cc-target-reticle">
            <i class="cc-br tl"></i>
            <i class="cc-br tr"></i>
            <i class="cc-br br"></i>
            <i class="cc-br bl"></i>
          </span>
        {:else}
          <span class="cc-ring-circle"></span>
        {/if}
      </div>
    </div>

    <!-- Inner Zero-Latency Precision Dot / I-Beam -->
    <div bind:this={dotEl} class="cc-pos cc-dot-pos">
      <span
        class="cc-dot"
        class:is-text={mode === 'text'}
        class:is-hidden={mode === 'grab'}
        class:is-pressed={pressed}
        class:accent-balloon={mode === 'target' && targetAccent === 'balloon'}
        class:accent-ood={mode === 'target' && targetAccent === 'ood'}
      ></span>
    </div>
  </div>
{/if}

<style>
  .cc-layer {
    position: fixed;
    inset: 0;
    pointer-events: none;
    z-index: 9999;
    opacity: 0;
    transition: opacity 180ms ease;
    contain: layout style;
  }

  .cc-layer.visible {
    opacity: 1;
  }

  .cc-pos {
    position: fixed;
    top: 0;
    left: 0;
    will-change: transform;
    pointer-events: none;
  }

  /* ==================== INNER PRECISION DOT / I-BEAM ==================== */
  .cc-dot {
    display: block;
    width: 6px;
    height: 6px;
    margin-left: -3px;
    margin-top: -3px;
    border-radius: 9999px;
    background: #FAFAFA;
    transition:
      transform 150ms cubic-bezier(0.16, 1, 0.3, 1),
      opacity 150ms ease,
      background-color 150ms ease,
      border-radius 150ms ease;
  }

  :global([data-theme="light"]) .cc-dot {
    background: #09090B;
  }

  .cc-dot.is-pressed {
    transform: scale(0.75);
  }

  .cc-dot.is-text {
    width: 2px;
    height: 20px;
    margin-left: -1px;
    margin-top: -10px;
    border-radius: 2px;
    background: #FAFAFA;
  }

  :global([data-theme="light"]) .cc-dot.is-text {
    background: #09090B;
  }

  .cc-dot.is-hidden {
    opacity: 0;
    transform: scale(0.35);
  }

  .cc-dot.accent-balloon {
    background: #10B981;
  }

  .cc-dot.accent-ood {
    background: #EF4444;
  }

  /* ==================== OUTER SPRING RING ==================== */
  .cc-ring-visual {
    display: grid;
    place-items: center;
    transform: translate(-50%, -50%) scale(1);
    transition:
      transform 190ms cubic-bezier(0.16, 1, 0.3, 1),
      opacity 160ms ease;
  }

  .cc-ring-circle {
    display: block;
    width: 32px;
    height: 32px;
    border-radius: 9999px;
    border: 1px solid rgba(255, 255, 255, 0.35);
    background: transparent;
    transition:
      transform 200ms cubic-bezier(0.16, 1, 0.3, 1),
      background-color 180ms ease,
      border-color 180ms ease,
      opacity 160ms ease;
  }

  :global([data-theme="light"]) .cc-ring-circle {
    border-color: rgba(9, 9, 11, 0.3);
  }

  /* Interactive Buttons / Links: soft 44px expand (32 * 1.375) + subtle tint */
  .cc-ring-visual.is-pointer .cc-ring-circle {
    transform: scale(1.375);
    background: rgba(255, 255, 255, 0.06);
    border-color: rgba(255, 255, 255, 0.52);
  }

  :global([data-theme="light"]) .cc-ring-visual.is-pointer .cc-ring-circle {
    background: rgba(9, 9, 11, 0.05);
    border-color: rgba(9, 9, 11, 0.45);
  }

  /* Precision ML Canvases (Webcam & PCA 2D): crisp 20px faint ring (32 * 0.625) */
  .cc-ring-visual.is-precision .cc-ring-circle {
    transform: scale(0.625);
    opacity: 0.48;
    border-color: rgba(255, 255, 255, 0.3);
  }

  :global([data-theme="light"]) .cc-ring-visual.is-precision .cc-ring-circle {
    border-color: rgba(9, 9, 11, 0.28);
  }

  /* Text Input: hide ring cleanly */
  .cc-ring-visual.is-text {
    opacity: 0;
    transform: translate(-50%, -50%) scale(0.55);
  }

  /* Click Compression */
  .cc-ring-visual.is-pressed:not(.is-grab):not(.is-text) {
    transform: translate(-50%, -50%) scale(0.78);
  }

  /* ==================== GRAB PILL (LANYARD CARDS) ==================== */
  .cc-grab-pill {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    height: 26px;
    padding: 0 11px;
    border-radius: 9999px;
    background: rgba(18, 18, 21, 0.92);
    border: 1px solid rgba(255, 255, 255, 0.22);
    color: #FAFAFA;
    font-family: var(--font-sans);
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    white-space: nowrap;
    box-shadow: 0 10px 24px -8px rgba(0, 0, 0, 0.78);
    transition: transform 160ms cubic-bezier(0.16, 1, 0.3, 1), border-color 150ms ease;
  }

  :global([data-theme="light"]) .cc-grab-pill {
    background: rgba(255, 255, 255, 0.94);
    border-color: rgba(9, 9, 11, 0.2);
    color: #09090B;
    box-shadow: 0 10px 24px -10px rgba(9, 9, 11, 0.22);
  }

  .cc-ring-visual.is-grab.is-pressed .cc-grab-pill {
    transform: scale(0.92);
    border-color: rgba(245, 158, 11, 0.65);
  }

  /* ==================== TARGET CROSSHAIR (BALLOON ARENA) ==================== */
  .cc-target-reticle {
    position: relative;
    display: block;
    width: 34px;
    height: 34px;
    color: rgba(255, 255, 255, 0.72);
    animation: cc-reticle-spin 7.5s linear infinite;
    transition: color 140ms ease, transform 160ms cubic-bezier(0.16, 1, 0.3, 1);
  }

  :global([data-theme="light"]) .cc-target-reticle {
    color: rgba(9, 9, 11, 0.68);
  }

  .cc-ring-visual.accent-balloon .cc-target-reticle {
    color: #10B981;
    transform: scale(0.88);
  }

  .cc-ring-visual.accent-ood .cc-target-reticle {
    color: #EF4444;
    transform: scale(0.92);
  }

  .cc-br {
    position: absolute;
    width: 8px;
    height: 8px;
    border-color: currentColor;
    border-style: solid;
    border-width: 0;
  }

  .cc-br.tl { top: 0; left: 0; border-top-width: 1.75px; border-left-width: 1.75px; border-top-left-radius: 2px; }
  .cc-br.tr { top: 0; right: 0; border-top-width: 1.75px; border-right-width: 1.75px; border-top-right-radius: 2px; }
  .cc-br.br { bottom: 0; right: 0; border-bottom-width: 1.75px; border-right-width: 1.75px; border-bottom-right-radius: 2px; }
  .cc-br.bl { bottom: 0; left: 0; border-bottom-width: 1.75px; border-left-width: 1.75px; border-bottom-left-radius: 2px; }

  @keyframes cc-reticle-spin {
    from { rotate: 0deg; }
    to { rotate: 360deg; }
  }

  /* ==================== CLICK EXPANDING RING PULSE ==================== */
  .cc-pulse {
    position: fixed;
    top: 0;
    left: 0;
    width: 32px;
    height: 32px;
    margin-left: -16px;
    margin-top: -16px;
    border-radius: 9999px;
    border: 1px solid rgba(255, 255, 255, 0.48);
    pointer-events: none;
    will-change: transform, opacity;
    animation: cc-click-pulse 260ms cubic-bezier(0.16, 1, 0.3, 1) forwards;
  }

  :global([data-theme="light"]) .cc-pulse {
    border-color: rgba(9, 9, 11, 0.42);
  }

  .cc-pulse.emerald {
    border-color: rgba(16, 185, 129, 0.72);
  }

  .cc-pulse.coral {
    border-color: rgba(239, 68, 68, 0.72);
  }

  @keyframes cc-click-pulse {
    0% {
      opacity: 0.45;
      scale: 1;
    }
    100% {
      opacity: 0;
      scale: 1.9;
    }
  }
</style>
