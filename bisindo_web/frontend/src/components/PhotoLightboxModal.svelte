<script>
  import { fade, scale } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import { guidePhotos } from '../lib/guidePhotos.svelte.js';
  import LetterPhotoGuide from './LetterPhotoGuide.svelte';
  import Icon from './Icon.svelte';

  const letter = $derived(guidePhotos.lightboxLetter || 'A');
  const guide = $derived(
    (app.bootstrap?.guides || []).find((g) => g.label === letter) || null
  );

  function close() {
    guidePhotos.closeLightbox();
  }

  function handleKeydown(e) {
    if (guidePhotos.lightboxOpen && e.key === 'Escape') {
      e.preventDefault();
      close();
    }
  }
</script>

<svelte:window onkeydown={handleKeydown} />

{#if guidePhotos.lightboxOpen && guide}
  <div
    class="lb-overlay"
    role="dialog"
    aria-modal="true"
    aria-label="Panduan Foto Huruf {letter}"
    transition:fade={{ duration: 140 }}
  >
    <div class="lb-backdrop" role="presentation" onclick={close}></div>
    <div class="lb-card" in:scale={{ start: 0.96, duration: 160 }}>
      <div class="lb-head">
        <div style="display:flex;align-items:center;gap:8px;">
          <strong class="lb-title">Huruf {guide.label}</strong>
          <span class="tag tag-accent">{guide.hands} Tangan</span>
        </div>
        <button type="button" class="btn btn-sm" onclick={close}>
          <Icon name="x" size={14} />
          <span>Tutup</span>
        </button>
      </div>

      <LetterPhotoGuide {guide} aspect="4/3" />

      <p class="lb-tip">{guide.tip}</p>
    </div>
  </div>
{/if}

<style>
  .lb-overlay {
    position: fixed;
    inset: 0;
    z-index: 145;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
  }

  .lb-backdrop {
    position: absolute;
    inset: 0;
    background: rgba(0, 0, 0, 0.72);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
  }

  .lb-card {
    position: relative;
    z-index: 2;
    width: 100%;
    max-width: 520px;
    border-radius: 18px;
    background: var(--bg-surface);
    border: 1px solid var(--line-strong);
    box-shadow: 0 28px 70px rgba(0, 0, 0, 0.85);
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .lb-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .lb-title {
    font-family: var(--font-display);
    font-size: 18px;
    font-weight: 800;
    color: var(--ink);
  }

  .lb-tip {
    font-size: 13px;
    line-height: 1.5;
    color: var(--ink-secondary);
  }
</style>
