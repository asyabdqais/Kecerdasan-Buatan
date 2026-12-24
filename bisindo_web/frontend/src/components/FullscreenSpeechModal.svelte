<script>
  import { fade, scale } from 'svelte/transition';
  import Icon from './Icon.svelte';

  let {
    open = $bindable(false),
    text = '',
    onSpeak = () => {},
    onSpace = () => {},
    onBackspace = () => {},
    onClear = () => {},
  } = $props();

  function handleKeydown(e) {
    if (!open) return;
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA') return;

    if (e.key === 'Escape') {
      e.preventDefault();
      open = false;
    } else if (e.key === 'Enter') {
      e.preventDefault();
      onSpeak();
    } else if (e.key === ' ') {
      e.preventDefault();
      onSpace();
    } else if (e.key === 'Backspace') {
      e.preventDefault();
      onBackspace();
    }
  }
</script>

<svelte:window onkeydown={handleKeydown} />

{#if open}
  <div
    class="fs-backdrop"
    role="dialog"
    aria-modal="true"
    aria-label="Layar Lawan Bicara"
    transition:fade={{ duration: 160 }}
  >
    <div class="fs-top">
      <div class="fs-brand">
        <span class="fs-dot"></span>
        <span class="fs-title">Layar Lawan Bicara · Isyarat BISINDO</span>
      </div>
      <button type="button" class="btn btn-sm" onclick={() => (open = false)}>
        <Icon name="x" size={14} />
        <span>Tutup (Esc)</span>
      </button>
    </div>

    <div class="fs-stage" in:scale={{ start: 0.97, duration: 180 }}>
      {#if text.trim()}
        <p class="fs-display">{text}</p>
      {:else}
        <p class="fs-empty">Rangkai huruf BISINDO untuk ditampilkan dengan kontras tinggi di sini...</p>
      {/if}
    </div>

    <div class="fs-dock">
      <button type="button" class="fs-btn primary" onclick={onSpeak} disabled={!text.trim()}>
        <Icon name="volume" size={18} />
        <span>Ucapkan</span>
        <kbd class="mono">Enter</kbd>
      </button>
      <button type="button" class="fs-btn" onclick={onSpace}>
        <span>Spasi</span>
        <kbd class="mono">Space</kbd>
      </button>
      <button type="button" class="fs-btn" onclick={onBackspace} disabled={!text.length}>
        <span>Hapus</span>
        <kbd class="mono">⌫</kbd>
      </button>
      <button type="button" class="fs-btn" onclick={onClear} disabled={!text.length}>
        <span>Bersihkan</span>
      </button>
      <button type="button" class="fs-btn ghost" onclick={() => (open = false)}>
        <span>Tutup</span>
        <kbd class="mono">Esc</kbd>
      </button>
    </div>
  </div>
{/if}

<style>
  .fs-backdrop {
    position: fixed;
    inset: 0;
    z-index: 140;
    background: var(--bg-canvas);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    padding: 24px 32px 32px 32px;
  }

  .fs-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--line-subtle);
  }

  .fs-brand {
    display: inline-flex;
    align-items: center;
    gap: 9px;
  }

  .fs-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--ok);
    box-shadow: 0 0 10px var(--ok);
  }

  .fs-title {
    font-family: var(--font-display);
    font-size: 13.5px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--ink-secondary);
  }

  .fs-stage {
    flex: 1;
    display: grid;
    place-items: center;
    padding: 24px 16px;
    overflow-y: auto;
  }

  .fs-display {
    font-family: var(--font-display);
    font-size: clamp(46px, 7.2vw, 88px);
    font-weight: 800;
    line-height: 1.08;
    letter-spacing: -0.035em;
    color: var(--ink);
    text-align: center;
    max-width: 1120px;
    word-break: break-word;
  }

  .fs-empty {
    font-family: var(--font-display);
    font-size: clamp(22px, 3vw, 34px);
    font-weight: 600;
    color: var(--ink-muted);
    text-align: center;
    max-width: 640px;
  }

  .fs-dock {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    gap: 10px;
    padding-top: 20px;
    border-top: 1px solid var(--line-subtle);
  }

  .fs-btn {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    height: 50px;
    padding: 0 22px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line-strong);
    background: var(--bg-surface);
    color: var(--ink);
    font-size: 15px;
    font-weight: 600;
    cursor: pointer;
    transition: transform 150ms var(--ease), border-color 150ms ease, background 150ms ease;
  }

  .fs-btn:hover:not(:disabled) {
    border-color: var(--line-ink);
    background: var(--bg-hover);
    transform: translateY(-1px);
  }

  .fs-btn:active:not(:disabled) { transform: scale(0.97); }
  .fs-btn:disabled { opacity: 0.35; cursor: not-allowed; }

  .fs-btn.primary {
    border-color: transparent;
    background: var(--action-bg);
    color: var(--action-ink);
  }

  .fs-btn.primary:hover:not(:disabled) {
    background: var(--action-bg-hover);
  }

  .fs-btn.ghost {
    background: transparent;
    color: var(--ink-secondary);
  }

  .fs-btn kbd {
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 6px;
    background: rgba(128, 128, 128, 0.16);
    color: inherit;
    opacity: 0.78;
  }

  @media (max-width: 640px) {
    .fs-backdrop { padding: 16px; }
    .fs-btn { height: 44px; padding: 0 16px; font-size: 13.5px; }
  }
</style>
