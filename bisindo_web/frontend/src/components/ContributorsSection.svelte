<script>
  import { onMount } from 'svelte';
  import { Spring } from 'svelte/motion';
  import { CONTRIBUTORS } from '../data/contributors.js';
  import LanyardCard from './LanyardCard.svelte';
  import Icon from './Icon.svelte';

  let { showHeader = true, compact = false } = $props();

  let sectionEl = $state(null);
  let visible = $state(false);
  let hasInteracted = $state(false);
  let visibleCount = $state(3); // 3 desktop (>=1024), 2 tablet (>=640), 1 mobile
  let startIndex = $state(0);
  let reduceMotion = $state(false);
  let slideImpulse = $state({ dir: 0, seq: 0 });
  let swipeStartX = 0;
  let swipeStartY = 0;

  function handleTouchStart(e) {
    if (e.touches.length !== 1) return;
    swipeStartX = e.touches[0].clientX;
    swipeStartY = e.touches[0].clientY;
  }

  function handleTouchEnd(e) {
    if (e.changedTouches.length !== 1) return;
    const dx = e.changedTouches[0].clientX - swipeStartX;
    const dy = e.changedTouches[0].clientY - swipeStartY;
    if (Math.abs(dx) > 42 && Math.abs(dx) > Math.abs(dy) * 1.2) {
      if (dx < 0) nextSlide();
      else prevSlide();
    }
  }

  // Crisp spring glide along the top rail (stiffness: 220, damping: 26 feel)
  const slideSpring = new Spring(0, { stiffness: 0.14, damping: 0.56 });

  const total = CONTRIBUTORS.length;
  const maxIndex = $derived(Math.max(0, total - visibleCount));
  const stopCount = $derived(maxIndex + 1);

  const rangeLabel = $derived.by(() => {
    const first = startIndex + 1;
    const last = Math.min(total, startIndex + visibleCount);
    return first === last
      ? `Menampilkan ${first} dari ${total}`
      : `Menampilkan ${first}–${last} dari ${total}`;
  });

  function goToSlide(nextIdx) {
    const clamped = Math.max(0, Math.min(maxIndex, nextIdx));
    if (clamped === startIndex) return;
    const dir = clamped > startIndex ? 1 : -1;
    startIndex = clamped;
    if (reduceMotion) {
      slideSpring.set(clamped, { instant: true });
    } else {
      slideSpring.target = clamped;
      slideImpulse = { dir, seq: slideImpulse.seq + 1 };
    }
  }

  function prevSlide() {
    goToSlide(startIndex - 1);
  }

  function nextSlide() {
    goToSlide(startIndex + 1);
  }

  function handleFirstInteract() {
    if (!hasInteracted) hasInteracted = true;
  }

  onMount(() => {
    const syncBreakpoint = () => {
      const w = window.innerWidth;
      const nextVis = w >= 1024 ? 3 : w >= 640 ? 2 : 1;
      visibleCount = nextVis;
      const nextMax = Math.max(0, total - nextVis);
      if (startIndex > nextMax) {
        startIndex = nextMax;
        slideSpring.set(nextMax, { instant: true });
      }
    };

    syncBreakpoint();
    window.addEventListener('resize', syncBreakpoint);

    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    reduceMotion = Boolean(mq?.matches);
    const syncMotion = () => { reduceMotion = Boolean(mq?.matches); };
    mq?.addEventListener('change', syncMotion);

    const el = sectionEl;
    if (!el || reduceMotion) {
      visible = true;
      return () => {
        window.removeEventListener('resize', syncBreakpoint);
        mq?.removeEventListener('change', syncMotion);
      };
    }

    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          visible = true;
          io.disconnect();
        }
      },
      { threshold: 0.12 }
    );
    io.observe(el);

    return () => {
      window.removeEventListener('resize', syncBreakpoint);
      mq?.removeEventListener('change', syncMotion);
      io.disconnect();
    };
  });
</script>

<section bind:this={sectionEl} class="contrib-section" class:compact aria-label="Tim & Kontributor">
  {#if showHeader}
    <div class="contrib-head">
      <h2 class="contrib-title">Di balik Isyarat BISINDO AI</h2>
      <p class="contrib-sub">Tim pengembang Isyarat BISINDO AI.</p>
    </div>
  {/if}

  <!-- 3-Card Photo Showcase Stage with Flanking Left/Right Carousel Arrows -->
  <div class="carousel-shell">
    <!-- Left Flanking Carousel Arrow -->
    <button
      type="button"
      class="side-arrow side-arrow-left"
      disabled={startIndex <= 0}
      onclick={prevSlide}
      aria-label="Geser kartu sebelumnya"
      title="Sebelumnya"
    >
      <Icon name="chevron-left" size={18} />
    </button>

    <!-- Right Flanking Carousel Arrow -->
    <button
      type="button"
      class="side-arrow side-arrow-right"
      disabled={startIndex >= maxIndex}
      onclick={nextSlide}
      aria-label="Geser kartu berikutnya"
      title="Berikutnya"
    >
      <Icon name="chevron-right" size={18} />
    </button>

    <div class="lanyard-stage">
      <!-- Subtle Caveat Callout Hint Pointing to First Badge -->
      <div class="pull-hint" class:dismissed={hasInteracted} class:shown={visible} aria-hidden="true">
        <span class="hand-note pull-hint-text">Tarik lanyard atau klik untuk balik!</span>
        <svg class="pull-hint-svg" width="76" height="36" viewBox="0 0 76 36" fill="none">
          <path
            d="M8 10 C 32 4, 54 12, 66 30"
            stroke="var(--callout-stroke)"
            stroke-width="1.4"
            stroke-linecap="round"
          />
          <path
            d="M58 29 L67 31 L65 22"
            stroke="var(--callout-stroke)"
            stroke-width="1.4"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
      </div>

      <!-- Continuous Metallic Top Rail Spanning Above the 3 Visible Cards -->
      <div class="top-rail" aria-hidden="true">
        <span class="rail-cap"></span>
        <span class="rail-bar"></span>
        <span class="rail-cap"></span>
      </div>

      <!-- Horizontal-Only Clipped Track with Generous Vertical Drag Clearance + Touch Swipe -->
      <div
        class="rail-viewport"
        role="region"
        aria-roledescription="carousel"
        aria-label="Kartu Kontributor"
        style="--vis-count: {visibleCount};"
        ontouchstart={handleTouchStart}
        ontouchend={handleTouchEnd}
      >
        <div
          class="rail-track"
          style="transform: translate3d(calc(-1 * (100% / {visibleCount}) * {slideSpring.current.toFixed(4)}), 0, 0);"
        >
          {#each CONTRIBUTORS as contributor, idx (contributor.id)}
            <div class="rail-item">
              <LanyardCard
                {contributor}
                index={idx}
                {visible}
                {slideImpulse}
                onFirstInteract={handleFirstInteract}
              />
            </div>
          {/each}
        </div>
      </div>

      <!-- Bottom Progress Counter, Dots & Mobile Ergonomic Nav Buttons -->
      <div class="rail-meta">
        <span class="rail-counter tabular">{rangeLabel}</span>
        <div class="rail-nav-row">
          <button
            type="button"
            class="mobile-rail-arrow"
            disabled={startIndex <= 0}
            onclick={prevSlide}
            aria-label="Kartu sebelumnya"
          >
            <Icon name="chevron-left" size={18} />
          </button>
          <div class="rail-dots" role="tablist" aria-label="Posisi rel kontributor">
            {#each Array(stopCount) as _, i}
              <button
                type="button"
                class="rail-dot"
                class:active={startIndex === i}
                onclick={() => goToSlide(i)}
                aria-label="Tampilkan posisi {i + 1}"
                aria-selected={startIndex === i}
                role="tab"
              ></button>
            {/each}
          </div>
          <button
            type="button"
            class="mobile-rail-arrow"
            disabled={startIndex >= maxIndex}
            onclick={nextSlide}
            aria-label="Kartu berikutnya"
          >
            <Icon name="chevron-right" size={18} />
          </button>
        </div>
      </div>
    </div>
  </div>
</section>

<style>
  .contrib-section {
    max-width: var(--container-max);
    margin: 0 auto;
    padding: 40px 24px 64px 24px;
  }

  .contrib-section.compact {
    padding: 8px 24px 36px 24px;
  }

  .contrib-head {
    text-align: center;
    max-width: 620px;
    margin: 0 auto 30px auto;
  }

  .contrib-title {
    font-family: var(--font-display);
    font-size: clamp(28px, 3.4vw, 42px);
    font-weight: 800;
    line-height: 1.08;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .contrib-sub {
    margin-top: 10px;
    font-size: 15px;
    line-height: 1.58;
    color: var(--ink-secondary);
  }

  /* Flanking Side Arrows Carousel Shell */
  .carousel-shell {
    position: relative;
    padding: 0 64px;
  }

  .side-arrow {
    position: absolute;
    top: 266px;
    transform: translateY(-50%);
    z-index: 30;
    width: 44px;
    height: 44px;
    border-radius: var(--radius-pill);
    border: 1px solid rgba(255, 255, 255, 0.12);
    background: rgba(18, 18, 21, 0.9);
    color: #E4E4E7;
    display: inline-grid;
    place-items: center;
    cursor: pointer;
    box-shadow: 0 14px 32px -10px rgba(0, 0, 0, 0.85);
    transition:
      border-color 160ms var(--ease),
      background 160ms var(--ease),
      color 160ms var(--ease),
      transform 180ms cubic-bezier(0.22, 1.2, 0.36, 1),
      opacity 160ms ease;
  }

  :global([data-theme="light"]) .side-arrow {
    background: rgba(255, 255, 255, 0.92);
    border-color: var(--line-strong);
    color: var(--ink);
    box-shadow: var(--shadow-card);
  }

  .side-arrow-left {
    left: 4px;
  }

  .side-arrow-right {
    right: 4px;
  }

  .side-arrow:hover:not(:disabled) {
    border-color: rgba(255, 255, 255, 0.28);
    background: var(--bg-nested);
    color: var(--ink);
    transform: translateY(-50%) scale(1.06);
  }

  .side-arrow:active:not(:disabled) {
    transform: translateY(-50%) scale(0.95);
  }

  .side-arrow:disabled {
    opacity: 0.25;
    cursor: not-allowed;
  }

  /* Hanging Sliding Rail Stage */
  .lanyard-stage {
    position: relative;
    padding-top: 12px;
  }

  .pull-hint {
    position: absolute;
    top: -36px;
    left: 40px;
    display: flex;
    align-items: flex-start;
    gap: 4px;
    pointer-events: none;
    z-index: 6;
    opacity: 0;
    transform: translateY(6px);
    transition: opacity 420ms ease, transform 420ms ease;
  }

  .pull-hint.shown {
    opacity: 0.92;
    transform: translateY(0);
  }

  .pull-hint.dismissed {
    opacity: 0 !important;
    transform: translateY(-6px) !important;
  }

  .pull-hint-text {
    font-size: 19px;
    color: var(--ink-muted);
    white-space: nowrap;
  }

  .pull-hint-svg {
    margin-top: 2px;
  }

  /* Continuous Metallic Top Rail */
  .top-rail {
    position: relative;
    display: flex;
    align-items: center;
    height: 8px;
    width: 100%;
    z-index: 2;
  }

  .rail-bar {
    flex: 1;
    height: 6px;
    border-radius: var(--radius-pill);
    background: linear-gradient(
      180deg,
      rgba(255, 255, 255, 0.16) 0%,
      rgba(39, 39, 42, 0.9) 45%,
      rgba(9, 9, 11, 0.95) 100%
    );
    border: 1px solid var(--line);
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.65);
  }

  :global([data-theme="light"]) .rail-bar {
    background: linear-gradient(180deg, #E4E4E7 0%, #D4D4D8 60%, #A1A1AA 100%);
  }

  .rail-cap {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: #27272A;
    border: 1px solid rgba(255, 255, 255, 0.2);
    flex-shrink: 0;
  }

  /* Horizontal clip only + generous vertical drag space (never clips stretched lanyards) */
  .rail-viewport {
    position: relative;
    overflow-x: clip;
    overflow-y: visible;
    padding: 0 0 180px 0;
    margin-bottom: -144px;
    z-index: 3;
  }

  .rail-track {
    display: flex;
    align-items: flex-start;
    will-change: transform;
  }

  .rail-item {
    flex: 0 0 calc(100% / var(--vis-count, 3));
    min-width: 0;
    padding: 0 14px;
    display: flex;
    justify-content: center;
  }

  /* Minimal Bottom Counter & Dots */
  .rail-meta {
    position: relative;
    z-index: 10;
    margin-top: 8px;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
  }

  .rail-counter {
    font-size: 12px;
    color: var(--ink-muted);
  }

  .rail-nav-row {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 14px;
  }

  .mobile-rail-arrow {
    display: none;
    width: 44px;
    height: 44px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line-strong);
    background: var(--bg-surface);
    color: var(--ink);
    place-items: center;
    cursor: pointer;
    transition: opacity 150ms ease, background 150ms ease;
  }

  .mobile-rail-arrow:disabled {
    opacity: 0.28;
    cursor: not-allowed;
  }

  .rail-dots {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .rail-dot {
    width: 6px;
    height: 6px;
    padding: 0;
    border: none;
    border-radius: var(--radius-pill);
    background: rgba(255, 255, 255, 0.16);
    cursor: pointer;
    transition: width 240ms var(--ease), background 200ms var(--ease);
  }

  :global([data-theme="light"]) .rail-dot {
    background: rgba(9, 9, 11, 0.18);
  }

  .rail-dot.active {
    width: 24px;
    background: var(--ink);
  }

  @media (max-width: 1023px) {
    .carousel-shell {
      padding: 0 52px;
    }
    .pull-hint {
      position: relative;
      top: 0;
      left: 0;
      justify-content: center;
      margin-bottom: 12px;
    }
    .pull-hint-svg {
      display: none;
    }
  }

  @media (max-width: 639px) {
    .contrib-section {
      padding: 32px 14px 48px 14px;
    }
    .carousel-shell {
      padding: 0;
    }
    .side-arrow {
      display: none;
    }
    .mobile-rail-arrow {
      display: inline-grid;
    }
    .rail-viewport {
      padding-bottom: 48px;
      margin-bottom: -18px;
    }
    .rail-item {
      padding: 0 4px;
    }
  }
</style>
