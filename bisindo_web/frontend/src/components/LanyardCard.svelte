<script>
  import { onMount } from 'svelte';
  import { Spring } from 'svelte/motion';
  import SpotlightCard from './SpotlightCard.svelte';

  let {
    contributor,
    index = 0,
    visible = false,
    slideImpulse = { dir: 0, seq: 0 },
    onFirstInteract = undefined,
  } = $props();

  const STRAP_LEN = 50;
  const ANCHOR_X = 162; // SVG center coordinate (viewBox 324px wide)
  const DRAG_THRESHOLD_PX = 6;

  // Underdamped pendulum spring physics for pull & snap-back
  const dragX = new Spring(0, { stiffness: 0.085, damping: 0.24 });
  const dragY = new Spring(0, { stiffness: 0.085, damping: 0.24 });
  const tiltZ = new Spring(0, { stiffness: 0.095, damping: 0.22 });
  const tiltX = new Spring(0, { stiffness: 0.14, damping: 0.38 });
  const tiltY = new Spring(0, { stiffness: 0.14, damping: 0.38 });
  const liftScale = new Spring(1, { stiffness: 0.2, damping: 0.45 });

  // Crisp 3D flip spring (matching stiffness: 260, damping: 24 feel)
  const flipY = new Spring(0, { stiffness: 0.16, damping: 0.46 });

  let isPointerDown = $state(false);
  let isDragging = $state(false);
  let isFlipped = $state(false);
  let isHovering = $state(false);
  let settledZ = $state(false);
  let reduceMotion = $state(false);
  let imgError = $state(false);
  let cardEl = $state(null);

  let startClientX = 0;
  let startClientY = 0;
  let lastClientX = 0;
  let lastMoveTime = 0;
  let maxMoveDist = 0;
  let releaseTimer = 0;
  let lastImpulseSeq = 0;

  // Resolve `/contributors/*.jpg` cleanly under Vite `base: '/static/'`
  const resolvedAvatarUrl = $derived.by(() => {
    const raw = contributor?.avatarUrl?.trim();
    if (!raw) return '';
    if (/^https?:\/\//i.test(raw) || raw.startsWith('data:')) return raw;
    const base = import.meta.env.BASE_URL || '/';
    return `${base.replace(/\/$/, '')}/${raw.replace(/^\//, '')}`;
  });

  $effect(() => {
    void resolvedAvatarUrl;
    imgError = false;
  });

  // Realistic pendulum inertia impulse when sliding the lanyard rail
  $effect(() => {
    const seq = slideImpulse?.seq || 0;
    const dir = slideImpulse?.dir || 0;
    if (seq > 0 && seq !== lastImpulseSeq) {
      lastImpulseSeq = seq;
      if (!reduceMotion && !isDragging && dir !== 0) {
        const variance = 1 + ((index % 3) - 1) * 0.14;
        tiltZ.set(-dir * 3.2 * variance, { instant: true });
        requestAnimationFrame(() => {
          if (!isDragging) tiltZ.target = 0;
        });
      }
    }
  });

  function toggleFlip() {
    isFlipped = !isFlipped;
    if (reduceMotion) {
      flipY.set(isFlipped ? 180 : 0, { instant: true });
    } else {
      flipY.target = isFlipped ? 180 : 0;
    }
    onFirstInteract?.();
  }

  function rubberBand(value, min, max, elastic = 0.55) {
    if (value < min) {
      const over = min - value;
      return min - (over * elastic) / (1 + over / 160);
    }
    if (value > max) {
      const over = value - max;
      return max + (over * elastic) / (1 + over / 160);
    }
    return value;
  }

  let isTouchPress = false;

  function handlePointerDown(e) {
    if (e.button !== 0 && e.pointerType === 'mouse') return;
    clearTimeout(releaseTimer);
    isPointerDown = true;
    isTouchPress = e.pointerType === 'touch';
    isDragging = false;
    maxMoveDist = 0;
    startClientX = e.clientX;
    startClientY = e.clientY;
    lastClientX = e.clientX;
    lastMoveTime = performance.now();

    // On touchscreens, do NOT capture pointer so native vertical scrolling & horizontal swipe work smoothly
    if (!isTouchPress) {
      cardEl?.setPointerCapture?.(e.pointerId);
    }
  }

  function handlePointerMove(e) {
    if (!isPointerDown || reduceMotion) return;
    const rawX = e.clientX - startClientX;
    const rawY = e.clientY - startClientY;
    const dist = Math.hypot(rawX, rawY);
    if (dist > maxMoveDist) maxMoveDist = dist;

    // On touchscreens, keep tap-to-flip crisp without hijacking vertical scroll
    if (isTouchPress) return;

    const now = performance.now();
    const dt = Math.max(8, now - lastMoveTime);
    const vx = ((e.clientX - lastClientX) / dt) * 16;
    lastClientX = e.clientX;
    lastMoveTime = now;

    if (maxMoveDist < DRAG_THRESHOLD_PX) return;

    if (!isDragging) {
      isDragging = true;
      settledZ = true;
      dragX.stiffness = 0.32;
      dragX.damping = 0.62;
      dragY.stiffness = 0.32;
      dragY.damping = 0.62;
      liftScale.target = 1.03;
      onFirstInteract?.();
    }

    const clampedX = rubberBand(rawX, -140, 140, 0.55);
    const clampedY = rubberBand(rawY, -30, 175, 0.55);

    dragX.target = clampedX;
    dragY.target = clampedY;

    const rotZ = Math.max(-18, Math.min(18, -clampedX * 0.1 + vx * 0.32));
    tiltZ.target = rotZ;
    tiltY.target = Math.max(-10, Math.min(10, clampedX * 0.06));
    tiltX.target = Math.max(-8, Math.min(8, -clampedY * 0.04));
  }

  function handlePointerUp(e) {
    if (!isPointerDown) return;
    isPointerDown = false;
    if (!isTouchPress) {
      cardEl?.releasePointerCapture?.(e.pointerId);
    }

    const tapLimit = isTouchPress ? 10 : DRAG_THRESHOLD_PX;
    // Genuine click/tap -> flip 3D card without lanyard snap
    if (maxMoveDist < tapLimit) {
      toggleFlip();
      return;
    }

    if (isTouchPress) return;

    // Was a drag -> lively pendulum snap-back WITHOUT flipping
    isDragging = false;
    dragX.stiffness = 0.085;
    dragX.damping = 0.22;
    dragY.stiffness = 0.085;
    dragY.damping = 0.24;

    dragX.target = 0;
    dragY.target = 0;
    tiltZ.target = 0;
    tiltX.target = 0;
    tiltY.target = 0;
    liftScale.target = 1;

    releaseTimer = window.setTimeout(() => {
      if (!isDragging) settledZ = false;
    }, 800);
  }

  function handleKeydown(e) {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      toggleFlip();
    }
  }

  function stopSocialEvent(e) {
    e.stopPropagation();
  }

  onMount(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    reduceMotion = Boolean(mq?.matches);
    const sync = () => { reduceMotion = Boolean(mq?.matches); };
    mq?.addEventListener('change', sync);
    return () => {
      clearTimeout(releaseTimer);
      mq?.removeEventListener('change', sync);
    };
  });

  // Live quadratic Bezier lanyard ribbon geometry
  const endX = $derived(ANCHOR_X + dragX.current);
  const endY = $derived(STRAP_LEN + dragY.current);
  const ctrlX = $derived(ANCHOR_X + dragX.current * 0.34);
  const ctrlY = $derived(Math.max(24, (STRAP_LEN + dragY.current) * 0.54));
  const strapPath = $derived(
    `M ${ANCHOR_X} 0 Q ${ctrlX.toFixed(1)} ${ctrlY.toFixed(1)} ${endX.toFixed(1)} ${endY.toFixed(1)}`
  );
  const claspDeg = $derived(
    (-Math.atan2(endX - ctrlX, Math.max(12, endY - ctrlY)) * (180 / Math.PI)).toFixed(2)
  );
  const strapPathId = $derived(`lanyard-path-${contributor.id}`);

  const dragTransform = $derived(
    `transform: translate3d(${dragX.current.toFixed(2)}px, ${dragY.current.toFixed(2)}px, 0) perspective(1100px) rotateZ(${tiltZ.current.toFixed(2)}deg) rotateX(${tiltX.current.toFixed(2)}deg) rotateY(${tiltY.current.toFixed(2)}deg) scale(${liftScale.current.toFixed(3)});`
  );

  const rotorTransform = $derived(
    `transform: rotateY(${flipY.current.toFixed(2)}deg);`
  );
</script>

<div
  class="lanyard-slot"
  class:visible
  class:elevated={isDragging || settledZ}
  style="--drop-delay: {Math.min(index, 2) * 190}ms;"
>
  <!-- Top Metallic Rail Pin -->
  <div class="rail-pin" aria-hidden="true">
    <span class="pin-ring"></span>
  </div>

  <!-- Live Elastic SVG Woven Lanyard Strap + Metal Lobster Clasp -->
  <svg
    class="lanyard-svg"
    viewBox="0 0 324 340"
    preserveAspectRatio="xMidYMin meet"
    aria-hidden="true"
  >
    <defs>
      <path id={strapPathId} d={strapPath} />
      <linearGradient id="metal-clasp-{contributor.id}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#D4D4D8" />
        <stop offset="50%" stop-color="#71717A" />
        <stop offset="100%" stop-color="#E4E4E7" />
      </linearGradient>
    </defs>

    <path d={strapPath} fill="none" stroke="rgba(0,0,0,0.65)" stroke-width="20" stroke-linecap="round" transform="translate(0, 3)" />
    <path d={strapPath} fill="none" stroke="#18181C" stroke-width="18" stroke-linecap="butt" />
    <path d={strapPath} fill="none" stroke="rgba(255,255,255,0.12)" stroke-width="18" opacity="0.22" />
    <path d={strapPath} fill="none" stroke="#141418" stroke-width="15.5" />
    <path d={strapPath} fill="none" stroke="rgba(255,255,255,0.14)" stroke-width="12" stroke-dasharray="2.5 3.5" opacity="0.4" />
    <path d={strapPath} fill="none" stroke="#18181C" stroke-width="10" />
    <path d={strapPath} fill="none" stroke={contributor.accent} stroke-width="1.2" opacity="0.38" />

    <text class="strap-text" dy="2.5">
      <textPath href="#{strapPathId}" startOffset="14%">ISYARAT · AI</textPath>
    </text>

    <g transform="translate({endX.toFixed(1)}, {endY.toFixed(1)}) rotate({claspDeg})">
      <rect x="-10" y="-10" width="20" height="10" rx="2.5" fill="url(#metal-clasp-{contributor.id})" stroke="#09090B" stroke-width="1" />
      <line x1="-6" y1="-5" x2="6" y2="-5" stroke="#27272A" stroke-width="1" />
      <rect x="-4.5" y="0" width="9" height="12" rx="4" fill="none" stroke="url(#metal-clasp-{contributor.id})" stroke-width="2.4" />
      <circle cx="0" cy="2" r="2.2" fill="#A1A1AA" />
    </g>
  </svg>

  <!-- Entrance Drop + Idle Pendulum Micro-Sway Wrapper -->
  <div class="drop-wrapper">
    <div
      class="sway-wrapper"
      class:swaying={!isDragging && !isHovering && !reduceMotion}
      style="--sway-dur:{contributor.swayDuration}s; --sway-delay:{contributor.swayDelay}s;"
    >
      <!-- Draggable + Click-to-Flip 3D Physics Badge -->
      <div
        bind:this={cardEl}
        role="button"
        tabindex="0"
        aria-pressed={isFlipped}
        aria-label="Kartu Kontributor {contributor.name} — {contributor.roleTag}. Klik untuk balik atau tarik lanyard."
        class="badge-drag-host"
        class:grabbing={isDragging}
        style={dragTransform}
        onpointerdown={handlePointerDown}
        onpointermove={handlePointerMove}
        onpointerup={handlePointerUp}
        onpointercancel={handlePointerUp}
        onkeydown={handleKeydown}
        onpointerenter={() => (isHovering = true)}
        onpointerleave={() => (isHovering = false)}
      >
        <div class="flip-scene">
          <div class="flip-rotor" style={rotorTransform}>
            <!-- ==================== FRONT FACE: LARGE PHOTO SHOWCASE ==================== -->
            <div class="card-face face-front" class:hidden-face={isFlipped}>
              <SpotlightCard
                spotlightColor={contributor.accentTint}
                borderGlowColor={contributor.accentBorder}
                spotlightSize={280}
                className="lanyard-badge-face"
              >
                <span class="holo-strip" aria-hidden="true"></span>

                <div class="front-layout">
                  <!-- Top Punch-Hole Slot + Compact ID Micro-Bar -->
                  <div class="punch-slot" aria-hidden="true"></div>

                  <div class="front-micro-bar">
                    <div class="badge-brand">
                      <svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                        <rect x="1.5" y="10" width="2.4" height="4.5" rx="0.6" opacity="0.45" />
                        <rect x="6.6" y="6.5" width="2.4" height="8" rx="0.6" opacity="0.72" />
                        <rect x="11.7" y="2.5" width="2.4" height="12" rx="0.6" />
                      </svg>
                      <span class="badge-brand-txt">Isyarat</span>
                    </div>
                  </div>

                  <!-- Large Framed Square Portrait Container (~62% card height) -->
                  <div class="photo-frame">
                    {#if resolvedAvatarUrl && !imgError}
                      <img
                        src={resolvedAvatarUrl}
                        alt={contributor.name}
                        class="photo-img"
                        draggable="false"
                        onerror={() => (imgError = true)}
                      />
                    {:else}
                      <div
                        class="photo-fallback"
                        style="background: radial-gradient(circle at 50% 38%, {contributor.accentTint} 0%, rgba(24,24,28,0.96) 72%);"
                      >
                        <!-- Subtle Viewfinder Corner Brackets -->
                        <span class="vf vf-tl" aria-hidden="true"></span>
                        <span class="vf vf-tr" aria-hidden="true"></span>
                        <span class="vf vf-bl" aria-hidden="true"></span>
                        <span class="vf vf-br" aria-hidden="true"></span>

                        <span class="fallback-monogram" style="color:{contributor.accent};">
                          {contributor.monogram}
                        </span>
                        <span class="mono fallback-caption">PHOTO SLOT</span>
                      </div>
                    {/if}
                  </div>

                  <!-- Bottom Centered Name + Role + Flip Cue -->
                  <div class="front-info">
                    <h3 class="front-name">{contributor.name}</h3>
                    <span
                      class="role-pill"
                      style="background:{contributor.accentTint}; border-color:{contributor.accentBorder}; color:{contributor.accent};"
                    >
                      {contributor.roleTag}
                    </span>
                    <span class="flip-cue">Klik untuk balik</span>
                  </div>
                </div>
              </SpotlightCard>
            </div>

            <!-- ==================== BACK FACE: DETAILED RESEARCH PASS ==================== -->
            <div class="card-face face-back" class:hidden-face={!isFlipped}>
              <SpotlightCard
                spotlightColor={contributor.accentTint}
                borderGlowColor={contributor.accentBorder}
                spotlightSize={280}
                className="lanyard-badge-face"
              >
                <span class="holo-strip" aria-hidden="true"></span>

                <div class="back-layout">
                  <div>
                    <div class="punch-slot" aria-hidden="true"></div>

                    <!-- Back Top Bar: Role Pill + Flip Back Cue -->
                    <div class="back-top-bar">
                      <span
                        class="role-pill"
                        style="background:{contributor.accentTint}; border-color:{contributor.accentBorder}; color:{contributor.accent};"
                      >
                        {contributor.roleTag}
                      </span>
                      <span class="back-flip-cue">↻ Balik</span>
                    </div>
                  </div>

                  <!-- Centered Minimal Identity Block (Fokus Kontribusi & Tech Stack Removed) -->
                  <div class="back-center">
                    {#if resolvedAvatarUrl && !imgError}
                      <div class="back-avatar-ring" style="border-color:{contributor.accentBorder};">
                        <img
                          src={resolvedAvatarUrl}
                          alt={contributor.name}
                          class="back-avatar-img"
                          draggable="false"
                        />
                      </div>
                    {/if}
                    <h3 class="back-name">{contributor.name}</h3>
                    <p class="back-org">Isyarat · BISINDO Vision AI</p>
                    {#if contributor.githubHandle}
                      <a
                        href={contributor.githubUrl}
                        target="_blank"
                        rel="noreferrer"
                        class="mono back-handle"
                        onpointerdown={stopSocialEvent}
                        onclick={stopSocialEvent}
                      >
                        {contributor.githubHandle}
                      </a>
                    {/if}
                  </div>

                  <!-- Back Footer: Faux Barcode + Protected GitHub / LinkedIn Links -->
                  <div class="badge-foot">
                    <div class="barcode-wrap" aria-hidden="true">
                      <svg width="86" height="22" viewBox="0 0 78 20" fill="currentColor">
                        <rect x="0" y="2" width="2" height="16" />
                        <rect x="4" y="2" width="1" height="16" />
                        <rect x="7" y="2" width="3" height="16" />
                        <rect x="12" y="2" width="1.5" height="16" />
                        <rect x="16" y="2" width="2.5" height="16" />
                        <rect x="21" y="2" width="1" height="16" />
                        <rect x="24" y="2" width="3.5" height="16" />
                        <rect x="30" y="2" width="1.5" height="16" />
                        <rect x="34" y="2" width="2" height="16" />
                        <rect x="38" y="2" width="1" height="16" />
                        <rect x="42" y="2" width="3" height="16" />
                        <rect x="47" y="2" width="1.5" height="16" />
                        <rect x="51" y="2" width="2.5" height="16" />
                        <rect x="56" y="2" width="1" height="16" />
                        <rect x="59" y="2" width="3" height="16" />
                        <rect x="64" y="2" width="1.5" height="16" />
                        <rect x="68" y="2" width="2" height="16" />
                        <rect x="72" y="2" width="1" height="16" />
                        <rect x="75" y="2" width="3" height="16" />
                      </svg>
                      <span class="mono barcode-year">PASS · 2026</span>
                    </div>

                    <div class="social-row">
                      <a
                        href={contributor.githubUrl}
                        target="_blank"
                        rel="noreferrer"
                        class="social-btn"
                        aria-label="GitHub {contributor.name}"
                        title="GitHub"
                        onpointerdown={stopSocialEvent}
                        onclick={stopSocialEvent}
                      >
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                          <path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2z" />
                        </svg>
                      </a>
                      <a
                        href={contributor.linkedinUrl}
                        target="_blank"
                        rel="noreferrer"
                        class="social-btn"
                        aria-label="LinkedIn {contributor.name}"
                        title="LinkedIn"
                        onpointerdown={stopSocialEvent}
                        onclick={stopSocialEvent}
                      >
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                          <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z" />
                        </svg>
                      </a>
                    </div>
                  </div>
                </div>
              </SpotlightCard>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>

<style>
  .lanyard-slot {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding-top: 46px;
    width: 100%;
    z-index: 1;
  }

  .lanyard-slot.elevated {
    z-index: 50;
  }

  /* Metallic Rail Pin Anchor */
  .rail-pin {
    position: absolute;
    top: -6px;
    left: 50%;
    transform: translateX(-50%);
    width: 24px;
    height: 12px;
    border-radius: 6px;
    background: linear-gradient(180deg, #3F3F46 0%, #18181B 100%);
    border: 1px solid rgba(255, 255, 255, 0.16);
    display: grid;
    place-items: center;
    z-index: 3;
    box-shadow: 0 4px 10px rgba(0, 0, 0, 0.65);
  }

  .pin-ring {
    width: 10px;
    height: 4px;
    border-radius: 999px;
    background: #09090B;
    border: 1px solid rgba(255, 255, 255, 0.2);
  }

  /* Live Elastic Lanyard SVG */
  .lanyard-svg {
    position: absolute;
    top: 0;
    left: 50%;
    transform: translateX(-50%);
    width: 324px;
    height: 340px;
    overflow: visible;
    pointer-events: none;
    z-index: 4;
  }

  .strap-text {
    fill: rgba(255, 255, 255, 0.22);
    font-family: var(--font-mono);
    font-size: 6.5px;
    font-weight: 500;
    letter-spacing: 0.18em;
  }

  /* Generous Portrait ID-Pass Proportions */
  .drop-wrapper {
    width: 100%;
    max-width: 310px;
    opacity: 0;
    transform: translate3d(0, -48px, 0) scale(0.97);
    transition:
      opacity 720ms ease-out var(--drop-delay, 0ms),
      transform 980ms cubic-bezier(0.22, 1, 0.36, 1) var(--drop-delay, 0ms);
  }

  @media (min-width: 1280px) {
    .drop-wrapper {
      max-width: 324px;
    }
  }

  .lanyard-slot.visible .drop-wrapper {
    opacity: 1;
    transform: translate3d(0, 0, 0) scale(1);
  }

  /* Idle Asynchronous Pendulum Micro-Sway */
  .sway-wrapper {
    width: 100%;
    transform-origin: 50% 0%;
  }

  .sway-wrapper.swaying {
    animation: idle-pendulum var(--sway-dur, 6s) ease-in-out var(--sway-delay, 0s) infinite;
  }

  @keyframes idle-pendulum {
    0%, 100% { transform: rotate(-0.8deg); }
    50% { transform: rotate(0.8deg); }
  }

  /* Draggable Physics Host */
  .badge-drag-host {
    position: relative;
    z-index: 5;
    width: 100%;
    transform-origin: 50% 6px;
    transform-style: preserve-3d;
    cursor: grab;
    user-select: none;
    -webkit-user-select: none;
    touch-action: none;
    border-radius: 16px;
  }

  .badge-drag-host.grabbing {
    cursor: grabbing;
    will-change: transform;
  }

  /* 3D Click-to-Flip Scene & Rotor */
  .flip-scene {
    perspective: 1200px;
    width: 100%;
    height: 432px;
  }

  @media (pointer: coarse), (max-width: 639px) {
    .badge-drag-host {
      touch-action: pan-y;
    }
    .drop-wrapper {
      max-width: 300px;
    }
    .flip-scene {
      height: 416px;
    }
  }

  .flip-rotor {
    position: relative;
    width: 100%;
    height: 100%;
    transform-style: preserve-3d;
  }

  .card-face {
    position: absolute;
    inset: 0;
    backface-visibility: hidden;
    -webkit-backface-visibility: hidden;
    border-radius: 16px;
  }

  .face-front {
    transform: rotateY(0deg);
  }

  .face-back {
    transform: rotateY(180deg) translateZ(1px);
  }

  .hidden-face {
    pointer-events: none;
  }

  :global(.lanyard-badge-face) {
    position: relative;
    height: 100%;
    padding: 14px 16px 14px 16px;
    border-radius: 16px;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    box-shadow: 0 24px 50px -20px rgba(0, 0, 0, 0.88), inset 0 1px 0 rgba(255, 255, 255, 0.05);
    transition: border-color 180ms var(--ease), box-shadow 220ms var(--ease);
  }

  .badge-drag-host:hover :global(.lanyard-badge-face),
  .badge-drag-host.grabbing :global(.lanyard-badge-face) {
    border-color: var(--line-strong);
    box-shadow: 0 32px 62px -18px rgba(0, 0, 0, 0.94), inset 0 1px 0 rgba(255, 255, 255, 0.09);
  }

  .holo-strip {
    position: absolute;
    top: -14px;
    left: -16px;
    right: -16px;
    height: 3px;
    background: linear-gradient(
      90deg,
      rgba(79, 70, 229, 0.55) 0%,
      rgba(147, 51, 234, 0.55) 33%,
      rgba(245, 158, 11, 0.55) 66%,
      rgba(56, 189, 248, 0.55) 100%
    );
    opacity: 0.22;
    transition: opacity 220ms ease;
    pointer-events: none;
  }

  .badge-drag-host:hover .holo-strip,
  .badge-drag-host.grabbing .holo-strip {
    opacity: 0.72;
  }

  .punch-slot {
    width: 48px;
    height: 9px;
    margin: 0 auto 9px auto;
    border-radius: var(--radius-pill);
    background: var(--bg-canvas);
    border: 1px solid rgba(255, 255, 255, 0.12);
    box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.75);
  }

  /* ==================== FRONT FACE ==================== */
  .front-layout {
    height: 100%;
    display: flex;
    flex-direction: column;
  }

  .front-micro-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
  }

  .badge-brand {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    color: var(--ink-secondary);
  }

  .badge-brand-txt {
    font-family: var(--font-display);
    font-size: 12px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--ink);
  }

  /* Large Framed Square Portrait Container */
  .photo-frame {
    position: relative;
    width: min(100%, 268px);
    aspect-ratio: 1 / 1;
    margin: 0 auto;
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid rgba(255, 255, 255, 0.1);
    background: #18181C;
    flex-shrink: 0;
  }

  .photo-img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: top;
    display: block;
    image-rendering: -webkit-optimize-contrast;
    transition: transform 320ms cubic-bezier(0.16, 1, 0.3, 1);
  }

  .badge-drag-host:hover .photo-img {
    transform: scale(1.03);
  }

  /* Stylish Full-Frame Fallback (before photos are uploaded) */
  .photo-fallback {
    position: relative;
    width: 100%;
    height: 100%;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 10px;
  }

  .fallback-monogram {
    font-family: var(--font-display);
    font-size: 56px;
    font-weight: 800;
    line-height: 1;
    letter-spacing: -0.04em;
    transition: transform 300ms cubic-bezier(0.16, 1, 0.3, 1);
  }

  .badge-drag-host:hover .fallback-monogram {
    transform: scale(1.05);
  }

  .fallback-caption {
    font-size: 10px;
    letter-spacing: 0.14em;
    color: rgba(255, 255, 255, 0.28);
  }

  /* Faint Corner Viewfinder Guides */
  .vf {
    position: absolute;
    width: 14px;
    height: 14px;
    border-color: rgba(255, 255, 255, 0.16);
    border-style: solid;
    pointer-events: none;
  }
  .vf-tl { top: 12px; left: 12px; border-width: 1.5px 0 0 1.5px; border-top-left-radius: 3px; }
  .vf-tr { top: 12px; right: 12px; border-width: 1.5px 1.5px 0 0; border-top-right-radius: 3px; }
  .vf-bl { bottom: 12px; left: 12px; border-width: 0 0 1.5px 1.5px; border-bottom-left-radius: 3px; }
  .vf-br { bottom: 12px; right: 12px; border-width: 0 1.5px 1.5px 0; border-bottom-right-radius: 3px; }

  /* Centered Bottom Info Area */
  .front-info {
    flex: 1;
    padding-top: 10px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    gap: 5px;
    min-height: 0;
  }

  .front-name {
    font-family: var(--font-display);
    font-size: clamp(15px, 1.3vw, 17px);
    font-weight: 700;
    letter-spacing: -0.025em;
    color: var(--ink);
    line-height: 1.15;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .role-pill {
    display: inline-flex;
    align-items: center;
    padding: 3px 11px;
    border-radius: var(--radius-pill);
    border: 1px solid transparent;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: -0.005em;
  }

  .flip-cue {
    margin-top: 2px;
    font-size: 11px;
    letter-spacing: 0.03em;
    color: var(--ink-muted);
    transition: color var(--t-fast) var(--ease);
  }

  .badge-drag-host:hover .flip-cue {
    color: var(--ink-secondary);
  }

  /* ==================== BACK FACE ==================== */
  .back-layout {
    height: 100%;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }

  .back-top-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--line-subtle);
  }

  .back-flip-cue {
    font-size: 11px;
    font-weight: 500;
    color: var(--ink-muted);
  }

  .back-center {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 16px 8px;
    gap: 6px;
  }

  .back-avatar-ring {
    width: 68px;
    height: 68px;
    border-radius: 9999px;
    padding: 2px;
    border: 1.5px solid var(--line-strong);
    background: var(--bg-nested);
    overflow: hidden;
    margin-bottom: 8px;
  }

  .back-avatar-img {
    width: 100%;
    height: 100%;
    border-radius: 9999px;
    object-fit: cover;
    object-position: top;
    display: block;
    image-rendering: -webkit-optimize-contrast;
  }

  .back-name {
    font-family: var(--font-display);
    font-size: 19px;
    font-weight: 800;
    letter-spacing: -0.03em;
    color: var(--ink);
    line-height: 1.2;
  }

  .back-org {
    font-size: 12px;
    color: var(--ink-muted);
  }

  .back-handle {
    margin-top: 8px;
    display: inline-flex;
    align-items: center;
    padding: 5px 12px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line);
    font-size: 11.5px;
    color: var(--ink-secondary);
    text-decoration: none;
    transition: border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
  }

  .back-handle:hover {
    border-color: var(--line-strong);
    color: var(--ink);
  }

  /* Back Footer */
  .badge-foot {
    margin-top: auto;
    padding-top: 14px;
    border-top: 1px solid var(--line-subtle);
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 8px;
  }

  .barcode-wrap {
    display: flex;
    flex-direction: column;
    gap: 3px;
    color: var(--ink-muted);
    opacity: 0.6;
  }

  .barcode-year {
    font-size: 9.5px;
    letter-spacing: 0.1em;
  }

  .social-row {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .social-btn {
    width: 34px;
    height: 34px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    display: inline-grid;
    place-items: center;
    text-decoration: none;
    cursor: pointer;
    transition: border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease), transform 150ms var(--ease);
  }

  .social-btn:hover {
    border-color: var(--line-strong);
    color: var(--ink);
    transform: translateY(-2px);
  }

  @media (prefers-reduced-motion: reduce) {
    .drop-wrapper {
      opacity: 1 !important;
      transform: none !important;
      transition: none !important;
    }
    .sway-wrapper.swaying {
      animation: none !important;
    }
  }
</style>
