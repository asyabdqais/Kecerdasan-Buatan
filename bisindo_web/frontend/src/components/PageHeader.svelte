<script>
  import { app } from '../lib/store.svelte.js';
  import Squares from './Squares.svelte';
  import DotGrid from './DotGrid.svelte';
  import Particles from './Particles.svelte';
  import Waves from './Waves.svelte';
  import SplitText from './SplitText.svelte';
  import DecryptedText from './DecryptedText.svelte';

  let {
    title = '',
    subtitle = '',
    background = 'dotgrid', // 'squares' | 'dotgrid' | 'dotgrid-static' | 'particles' | 'waves' | 'static-grid'
    titleEffect = 'split',  // 'split' | 'decrypted' | 'plain'
    actions = undefined,
  } = $props();

  const isDark = $derived(app.theme === 'dark');
</script>

<section class="ph-wrap">
  {#if background === 'squares'}
    <div class="ph-bg" aria-hidden="true">
      <div class="ph-squares-tilt">
        <Squares
          direction="diagonal"
          speed={0.22}
          squareSize={52}
          borderColor={isDark ? 'rgba(255, 255, 255, 0.04)' : 'rgba(9, 9, 11, 0.05)'}
          hoverFillColor={isDark ? 'rgba(255, 255, 255, 0.035)' : 'rgba(9, 9, 11, 0.035)'}
          hoverStrokeColor={isDark ? 'rgba(255, 255, 255, 0.12)' : 'rgba(9, 9, 11, 0.14)'}
        />
      </div>
      <div class="ph-vignette"></div>
    </div>
  {:else if background === 'dotgrid' || background === 'dotgrid-static'}
    <div class="ph-bg" aria-hidden="true">
      <DotGrid
        dotSize={2.4}
        gap={24}
        interactive={background === 'dotgrid'}
        baseColor={isDark ? 'rgba(255, 255, 255, 0.13)' : 'rgba(9, 9, 11, 0.14)'}
        activeColor={isDark ? 'rgba(244, 244, 245, 0.72)' : 'rgba(9, 9, 11, 0.65)'}
      />
      <div class="ph-vignette"></div>
    </div>
  {:else if background === 'particles'}
    <div class="ph-bg" aria-hidden="true">
      <Particles
        count={42}
        color={isDark ? 'rgba(244, 244, 245, 0.34)' : 'rgba(9, 9, 11, 0.28)'}
        linkColor={isDark ? 'rgba(255, 255, 255, 0.065)' : 'rgba(9, 9, 11, 0.07)'}
        speed={0.24}
      />
      <div class="ph-vignette"></div>
    </div>
  {:else if background === 'waves'}
    <div class="ph-bg" aria-hidden="true">
      <Waves
        lineColor={isDark ? 'rgba(255, 255, 255, 0.07)' : 'rgba(9, 9, 11, 0.08)'}
        lineCount={8}
        amplitude={14}
      />
      <div class="ph-vignette"></div>
    </div>
  {:else}
    <div class="ph-bg ph-static-grid" aria-hidden="true">
      <div class="ph-vignette"></div>
    </div>
  {/if}

  <div class="ph-inner">
    <div class="ph-left">
      <h1 class="ph-title">
        {#if titleEffect === 'split'}
          <SplitText text={title} splitBy="chars" delay={18} />
        {:else if titleEffect === 'decrypted'}
          <DecryptedText text={title} speed={26} />
        {:else}
          {title}
        {/if}
      </h1>

      {#if subtitle}
        <p class="ph-sub">{subtitle}</p>
      {/if}
    </div>

    {#if actions}
      <div class="ph-actions">
        {@render actions()}
      </div>
    {/if}
  </div>
</section>

<style>
  .ph-wrap {
    position: relative;
    isolation: isolate;
    overflow: hidden;
    background: var(--bg-canvas);
    border-bottom: 1px solid var(--line-subtle);
    margin-bottom: 24px;
  }

  .ph-bg {
    position: absolute;
    inset: 0;
    overflow: hidden;
    z-index: 0;
    pointer-events: auto;
  }

  .ph-squares-tilt {
    width: 100%;
    height: 100%;
    transform: scale(1.12) rotate(-4deg);
    transform-origin: center center;
    pointer-events: auto;
  }

  .ph-static-grid {
    background-image:
      linear-gradient(to right, var(--grid-line) 1px, transparent 1px),
      linear-gradient(to bottom, var(--grid-line) 1px, transparent 1px);
    background-size: 52px 52px;
  }

  .ph-vignette {
    position: absolute;
    inset: 0;
    pointer-events: none;
    background:
      linear-gradient(to bottom, transparent 10%, var(--bg-canvas) 96%),
      radial-gradient(ellipse 75% 90% at 30% 40%, transparent 15%, var(--bg-canvas) 85%);
  }

  .ph-inner {
    position: relative;
    z-index: 2;
    pointer-events: none;
    max-width: var(--container-max);
    margin: 0 auto;
    padding: 30px 24px 24px 24px;
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 20px;
  }

  .ph-left {
    max-width: 680px;
  }

  .ph-title {
    font-family: var(--font-display);
    font-size: clamp(28px, 3.2vw, 38px);
    font-weight: 800;
    line-height: 1.08;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .ph-sub {
    margin-top: 8px;
    font-size: 14.5px;
    line-height: 1.58;
    color: var(--ink-secondary);
    max-width: 620px;
    font-variant-numeric: tabular-nums;
  }

  .ph-actions {
    pointer-events: auto;
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
    max-width: 100%;
    min-width: 0;
  }

  @media (max-width: 720px) {
    .ph-inner {
      padding: 20px 16px 18px 16px;
      flex-direction: column;
      align-items: flex-start;
      gap: 14px;
    }
    .ph-actions {
      width: 100%;
    }
  }
</style>
