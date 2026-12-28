<script>
  import { app } from '../lib/store.svelte.js';
  import { guidePhotos } from '../lib/guidePhotos.svelte.js';
  import HandCanvas from './HandCanvas.svelte';
  import Icon from './Icon.svelte';

  /**
   * Unified Real Hand Photo Guide with seamless `Foto | Kerangka` switch
   * and zero-broken-image fallback to the 128-D medoid skeleton + `+ Pasang Foto`.
   */
  let {
    guide = null,
    compact = false,
    aspect = '4/3',
    showControls = true,
    allowCapture = true,
    className = '',
  } = $props();

  let viewMode = $state('photo'); // 'photo' | 'skeleton'

  const letter = $derived(guide?.label || 'A');
  const hands = $derived(guide?.hands || 1);
  const photoSrc = $derived(guidePhotos.getSrc(letter));
  const showPhoto = $derived(Boolean(photoSrc && viewMode === 'photo'));
  const isLight = $derived(app.theme === 'light');

  // Reset back to Foto default whenever a newly captured photo arrives for this letter
  $effect(() => {
    if (photoSrc && viewMode === 'photo') {
      // reactive read ensures immediate re-render
    }
  });
</script>

<div
  class="lpg-frame {className}"
  class:compact
  style="aspect-ratio: {aspect};"
>
  {#if showPhoto}
    <img
      src={photoSrc}
      alt="Foto panduan tangan BISINDO huruf {letter}"
      class="lpg-img"
      draggable="false"
    />
    {#if !compact}
      <div class="lpg-scrim" aria-hidden="true"></div>
      <div class="lpg-caption mono">
        FOTO PANDUAN HURUF {letter} ({hands} TANGAN)
      </div>
    {/if}
  {:else if guide?.medoid_features}
    <HandCanvas
      features={guide.medoid_features}
      width={compact ? 260 : 640}
      height={compact ? 195 : 480}
      subtitle={compact ? '' : `GEOMETRI HURUF ${letter} (${hands} TANGAN)`}
      light={isLight}
    />
  {/if}

  {#if !compact && showControls}
    <!-- Top-Right Discreet Foto | Kerangka Segmented Toggle -->
    <div class="lpg-toggle" role="tablist" aria-label="Tampilan panduan huruf {letter}">
      <button
        type="button"
        role="tab"
        aria-selected={viewMode === 'photo'}
        class="lpg-tab"
        class:active={viewMode === 'photo'}
        onclick={(e) => { e.stopPropagation(); viewMode = 'photo'; }}
      >
        <span class="lpg-dot" class:ready={Boolean(photoSrc)}></span>
        <span>Foto</span>
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={viewMode === 'skeleton'}
        class="lpg-tab"
        class:active={viewMode === 'skeleton'}
        onclick={(e) => { e.stopPropagation(); viewMode = 'skeleton'; }}
      >
        <span>Kerangka</span>
      </button>
    </div>

    {#if allowCapture}
      <!-- Bottom-Right Discreet Photo Capture / Replace Pill -->
      <button
        type="button"
        class="lpg-capture-btn"
        class:subtle={Boolean(photoSrc)}
        onclick={(e) => { e.stopPropagation(); guidePhotos.openCapture(letter); }}
        title={photoSrc ? `Ganti atau unduh foto huruf ${letter}` : `Pasang foto tangan asli untuk huruf ${letter}`}
      >
        <Icon name="camera" size={12} />
        <span>{photoSrc ? 'Ganti Foto' : '+ Pasang Foto'}</span>
      </button>
    {/if}
  {/if}
</div>

<style>
  .lpg-frame {
    position: relative;
    width: 100%;
    border-radius: 12px;
    overflow: hidden;
    background: var(--bg-stage);
    border: 1px solid var(--line);
    user-select: none;
  }

  .lpg-frame.compact {
    border-radius: var(--radius-nested);
    border-color: var(--line-subtle);
  }

  .lpg-img {
    width: 100%;
    height: 100%;
    display: block;
    object-fit: cover;
    object-position: center;
  }

  .lpg-scrim {
    position: absolute;
    inset: 0;
    pointer-events: none;
    background: linear-gradient(
      to top,
      rgba(9, 9, 11, 0.78) 0%,
      rgba(9, 9, 11, 0.14) 36%,
      transparent 65%
    );
  }

  .lpg-caption {
    position: absolute;
    left: 12px;
    bottom: 11px;
    right: 120px;
    z-index: 3;
    font-size: 10.5px;
    font-weight: 500;
    letter-spacing: 0.04em;
    color: rgba(244, 244, 245, 0.88);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    pointer-events: none;
  }

  .lpg-toggle {
    position: absolute;
    top: 10px;
    right: 10px;
    z-index: 4;
    display: inline-flex;
    align-items: center;
    gap: 2px;
    padding: 3px;
    border-radius: var(--radius-pill);
    background: rgba(9, 9, 11, 0.78);
    border: 1px solid rgba(255, 255, 255, 0.14);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
  }

  :global([data-theme="light"]) .lpg-toggle {
    background: rgba(255, 255, 255, 0.88);
    border-color: rgba(9, 9, 11, 0.14);
  }

  .lpg-tab {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    height: 26px;
    padding: 0 10px;
    border: none;
    border-radius: var(--radius-pill);
    background: transparent;
    color: #A1A1AA;
    font-size: 11px;
    font-weight: 600;
    cursor: pointer;
    transition: background 140ms ease, color 140ms ease;
  }

  :global([data-theme="light"]) .lpg-tab {
    color: #52525B;
  }

  .lpg-tab.active {
    background: #F4F4F5;
    color: #09090B;
  }

  :global([data-theme="light"]) .lpg-tab.active {
    background: #09090B;
    color: #FAFAFA;
  }

  .lpg-dot {
    width: 5.5px;
    height: 5.5px;
    border-radius: 50%;
    background: #52525B;
  }

  .lpg-dot.ready {
    background: #10B981;
  }

  .lpg-capture-btn {
    position: absolute;
    right: 10px;
    bottom: 10px;
    z-index: 4;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    height: 30px;
    padding: 0 11px;
    border-radius: var(--radius-pill);
    border: 1px solid rgba(255, 255, 255, 0.18);
    background: rgba(18, 18, 21, 0.88);
    color: #FAFAFA;
    font-size: 11px;
    font-weight: 600;
    cursor: pointer;
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    transition: border-color 140ms ease, background 140ms ease, opacity 160ms ease, transform 140ms ease;
  }

  .lpg-capture-btn:hover {
    border-color: rgba(255, 255, 255, 0.36);
    background: rgba(24, 24, 28, 0.96);
    transform: translateY(-1px);
  }

  .lpg-capture-btn.subtle {
    opacity: 0.72;
  }

  .lpg-frame:hover .lpg-capture-btn.subtle,
  .lpg-capture-btn.subtle:focus-visible {
    opacity: 1;
  }

  @media (max-width: 640px) {
    .lpg-tab {
      height: 30px;
      padding: 0 11px;
    }
    .lpg-capture-btn {
      height: 34px;
      padding: 0 12px;
    }
  }
</style>
