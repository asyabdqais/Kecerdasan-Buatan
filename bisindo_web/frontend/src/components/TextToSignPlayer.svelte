<script>
  import { onDestroy } from 'svelte';
  import { app } from '../lib/store.svelte.js';
  import { drawSkeletonFrom128, interpolateFeatures128 } from '../lib/mediapipe.js';
  import Icon from './Icon.svelte';

  const SPEED_OPTIONS = [0.5, 1, 1.5];
  const PRESET_WORDS = ['BAIK', 'ADIK', 'BACA', 'HADIAH', 'HALAL', 'KABEL', 'HALO'];

  let inputText = $state('BAIK');
  let playing = $state(false);
  let loopEnabled = $state(true);
  let speed = $state(1);
  let currentSlot = $state(0);
  let canvasEl = $state(null);

  let rafId = 0;
  let phaseStart = 0;
  let prevFeatures = null;

  const guides = $derived(app.bootstrap?.guides || []);
  const guideMap = $derived(Object.fromEntries(guides.map((g) => [g.label, g])));
  const wordBank = $derived(app.bootstrap?.word_bank || PRESET_WORDS);

  // Parse input string into sequence tokens (supported A-L vs unsupported vs space)
  const tokens = $derived.by(() => {
    const clean = (inputText || '').toUpperCase().slice(0, 36);
    return Array.from(clean).map((ch, idx) => {
      if (ch === ' ') return { idx, ch: '␣', supported: false, isSpace: true };
      const g = guideMap[ch] || null;
      return { idx, ch, supported: Boolean(g), isSpace: false, guide: g };
    });
  });

  const playableIndices = $derived(
    tokens.filter((t) => t.supported).map((t) => t.idx)
  );
  const unsupportedChars = $derived(
    [...new Set(tokens.filter((t) => !t.supported && !t.isSpace).map((t) => t.ch))]
  );
  const activeToken = $derived(
    playableIndices.length > 0
      ? tokens[playableIndices[Math.min(currentSlot, playableIndices.length - 1)]]
      : null
  );

  // Sync static frame whenever active letter, theme, or guides change while paused
  $effect(() => {
    const _theme = app.theme;
    const tok = activeToken;
    if (!playing && canvasEl && tok?.guide) {
      drawSkeletonFrom128(canvasEl, tok.guide.medoid_features, {
        subtitle: `TEKS → ISYARAT  |  HURUF ${tok.ch} (${tok.guide.hands} TANGAN)`,
        light: _theme === 'light',
      });
    } else if (!playing && canvasEl && !tok) {
      drawSkeletonFrom128(canvasEl, null, {
        subtitle: 'KETIK HURUF A–L (TANPA J) UNTUK MEMUTAR ISYARAT',
        light: _theme === 'light',
      });
    }
  });

  // Clamp currentSlot when inputText shrinks
  $effect(() => {
    if (playableIndices.length === 0) {
      currentSlot = 0;
      stopPlayback();
    } else if (currentSlot >= playableIndices.length) {
      currentSlot = 0;
    }
  });

  onDestroy(() => {
    cancelAnimationFrame(rafId);
  });

  function stopPlayback() {
    playing = false;
    cancelAnimationFrame(rafId);
    rafId = 0;
  }

  function togglePlay() {
    if (playableIndices.length === 0) {
      app.notify('Masukkan minimal satu huruf yang didukung Modul 1 (A–L tanpa J).');
      return;
    }
    if (playing) {
      stopPlayback();
      return;
    }
    if (currentSlot >= playableIndices.length - 1 && !loopEnabled) {
      currentSlot = 0;
    }
    playing = true;
    const tok = tokens[playableIndices[currentSlot]];
    prevFeatures = tok?.guide?.medoid_features || null;
    phaseStart = performance.now();
    rafId = requestAnimationFrame(tick);
  }

  function stepSlot(delta) {
    if (playableIndices.length === 0) return;
    stopPlayback();
    const next = (currentSlot + delta + playableIndices.length) % playableIndices.length;
    currentSlot = next;
  }

  function jumpToToken(tokenIdx) {
    const pos = playableIndices.indexOf(tokenIdx);
    if (pos === -1) return;
    stopPlayback();
    currentSlot = pos;
  }

  function pickPreset(word) {
    inputText = word;
    currentSlot = 0;
    stopPlayback();
    setTimeout(() => togglePlay(), 40);
  }

  function tick(now) {
    if (!playing || playableIndices.length === 0 || !canvasEl) return;

    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    const holdMs = 880 / speed;
    const blendMs = reduceMotion ? 1 : 360 / speed;
    const cycleMs = blendMs + holdMs;
    const elapsed = now - phaseStart;

    const currTok = tokens[playableIndices[currentSlot]];
    const targetFeat = currTok?.guide?.medoid_features || null;

    if (elapsed < blendMs && prevFeatures && targetFeat) {
      const interp = interpolateFeatures128(prevFeatures, targetFeat, elapsed / blendMs);
      drawSkeletonFrom128(canvasEl, interp, {
        subtitle: `TRANSISI → HURUF ${currTok.ch} (${currTok.guide.hands} TANGAN) · ${speed}×`,
        light: app.theme === 'light',
      });
    } else if (targetFeat) {
      drawSkeletonFrom128(canvasEl, targetFeat, {
        subtitle: `TEKS → ISYARAT  |  HURUF ${currTok.ch} (${currTok.guide.hands} TANGAN) · ${speed}×`,
        light: app.theme === 'light',
      });
    }

    if (elapsed >= cycleMs) {
      prevFeatures = targetFeat;
      phaseStart = now;
      if (currentSlot + 1 < playableIndices.length) {
        currentSlot += 1;
      } else if (loopEnabled) {
        currentSlot = 0;
      } else {
        stopPlayback();
        return;
      }
    }

    rafId = requestAnimationFrame(tick);
  }
</script>

<div class="t2s-wrap">
  <!-- Input Bar & Quick Presets -->
  <div class="t2s-input-row">
    <div class="t2s-field">
      <Icon name="type" size={14} />
      <input
        bind:value={inputText}
        type="text"
        maxlength="36"
        class="t2s-input"
        placeholder="Ketik kata atau frasa (mis. BAIK, ADIK, BACA, HALO)..."
        aria-label="Teks untuk diterjemahkan ke animasi isyarat BISINDO"
      />
      {#if inputText}
        <button type="button" class="t2s-clear" onclick={() => { inputText = ''; stopPlayback(); }} aria-label="Bersihkan teks">
          <Icon name="x" size={13} />
        </button>
      {/if}
    </div>

    <button type="button" class="btn btn-ink btn-sm" onclick={togglePlay}>
      <Icon name={playing ? 'pause' : 'play'} size={13} />
      <span>{playing ? 'Jeda' : 'Putar Isyarat'}</span>
    </button>
  </div>

  <div class="t2s-presets">
    <span class="label-xs">Contoh cepat:</span>
    {#each PRESET_WORDS as w}
      <button
        type="button"
        class="preset-pill mono"
        class:active={inputText.toUpperCase() === w}
        onclick={() => pickPreset(w)}
      >
        {w}
      </button>
    {/each}
    {#each wordBank.filter((w) => !PRESET_WORDS.includes(w)).slice(0, 3) as extra}
      <button
        type="button"
        class="preset-pill mono"
        class:active={inputText.toUpperCase() === extra}
        onclick={() => pickPreset(extra)}
      >
        {extra}
      </button>
    {/each}
  </div>

  <!-- Interactive Horizontal Letter Sequence Strip -->
  {#if tokens.length > 0}
    <div class="seq-strip" role="list" aria-label="Urutan huruf isyarat">
      {#each tokens as tok}
        {#if tok.isSpace}
          <span class="seq-space" aria-hidden="true"></span>
        {:else if tok.supported}
          <button
            type="button"
            class="seq-pill mono"
            class:active={activeToken?.idx === tok.idx}
            onclick={() => jumpToToken(tok.idx)}
            title={`Putar huruf ${tok.ch} (${tok.guide.hands} tangan)`}
          >
            <span>{tok.ch}</span>
            <small>{tok.guide.hands}T</small>
          </button>
        {:else}
          <span
            class="seq-pill unsupported mono"
            title={`Huruf "${tok.ch}" belum tersedia di Modul 1 (A–L tanpa J) — dilewati saat pemutaran`}
          >
            <span>{tok.ch}</span>
            <small>—</small>
          </span>
        {/if}
      {/each}
    </div>
  {/if}

  {#if unsupportedChars.length > 0}
    <div class="unsupported-note">
      <span class="tag" style="font-size:10.5px;">Belum di Modul 1</span>
      <span>
        Karakter <strong class="mono">{unsupportedChars.join(', ')}</strong> di luar 11 abjad statis (A–L tanpa J) dan dilewati otomatis.
      </span>
    </div>
  {/if}

  <!-- Animated 128-D Medoid Skeleton Stage -->
  <div class="t2s-stage">
    <canvas bind:this={canvasEl} width="960" height="560"></canvas>
    {#if activeToken}
      <div class="t2s-hud">
        <span class="t2s-glyph">{activeToken.ch}</span>
        <span class="tag tag-accent">{activeToken.guide.hands} Tangan</span>
      </div>
    {/if}
  </div>

  <!-- Playback Controls + Speed + Loop -->
  <div class="t2s-controls">
    <div class="t2s-ctrl-left">
      <button type="button" class="btn btn-sm" onclick={() => stepSlot(-1)} disabled={playableIndices.length <= 1} aria-label="Huruf sebelumnya">
        <Icon name="chevron-left" size={13} />
      </button>
      <button type="button" class="btn btn-ink btn-sm" onclick={togglePlay}>
        <Icon name={playing ? 'pause' : 'play'} size={13} />
        <span>{playing ? 'Jeda' : 'Putar'}</span>
      </button>
      <button type="button" class="btn btn-sm" onclick={() => stepSlot(1)} disabled={playableIndices.length <= 1} aria-label="Huruf berikutnya">
        <Icon name="chevron-right" size={13} />
      </button>

      <button
        type="button"
        class="btn btn-sm"
        class:loop-on={loopEnabled}
        onclick={() => (loopEnabled = !loopEnabled)}
        aria-pressed={loopEnabled}
        title="Ulangi urutan terus-menerus"
      >
        <Icon name="repeat" size={12} />
        <span>Loop</span>
      </button>
    </div>

    <div class="t2s-ctrl-right">
      <span class="label-xs">Kecepatan:</span>
      <div class="speed-seg" role="group" aria-label="Kecepatan animasi">
        {#each SPEED_OPTIONS as s}
          <button
            type="button"
            class="speed-btn mono"
            class:active={speed === s}
            onclick={() => (speed = s)}
          >
            {s}×
          </button>
        {/each}
      </div>
    </div>
  </div>

  {#if activeToken?.guide}
    <div class="callout" style="margin-top:4px;">
      <strong>Huruf {activeToken.ch} ({activeToken.guide.hands} Tangan):</strong> {activeToken.guide.tip}
    </div>
  {/if}
</div>

<style>
  .t2s-wrap {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .t2s-input-row {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .t2s-field {
    flex: 1;
    min-width: 220px;
    display: flex;
    align-items: center;
    gap: 8px;
    height: 38px;
    padding: 0 12px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line);
    color: var(--ink-muted);
    transition: border-color 150ms var(--ease);
  }

  .t2s-field:focus-within {
    border-color: var(--line-strong);
  }

  .t2s-input {
    flex: 1;
    min-width: 0;
    border: none;
    outline: none;
    background: transparent;
    color: var(--ink);
    font-size: 13px;
    font-weight: 500;
  }

  .t2s-clear {
    border: none;
    background: transparent;
    color: var(--ink-muted);
    cursor: pointer;
    display: grid;
    place-items: center;
    padding: 2px;
  }

  .t2s-presets {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
  }

  .preset-pill {
    padding: 3px 10px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-size: 11px;
    cursor: pointer;
    transition: border-color 140ms ease, color 140ms ease;
  }

  .preset-pill:hover,
  .preset-pill.active {
    border-color: var(--line-strong);
    color: var(--ink);
    background: var(--bg-hover);
  }

  .seq-strip {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    padding: 10px 12px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .seq-space {
    width: 14px;
    height: 2px;
    border-bottom: 1.5px dashed var(--line-strong);
  }

  .seq-pill {
    display: inline-flex;
    align-items: baseline;
    gap: 4px;
    padding: 5px 10px;
    border-radius: 8px;
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    transition: border-color 150ms ease, background 150ms ease, color 150ms ease, transform 150ms ease;
  }

  .seq-pill small {
    font-size: 9.5px;
    font-weight: 500;
    color: var(--ink-muted);
  }

  .seq-pill.active {
    border-color: var(--ok);
    background: var(--ok-bg);
    color: var(--ok);
    transform: translateY(-1px);
  }

  .seq-pill.active small {
    color: var(--ok);
  }

  .seq-pill.unsupported {
    border-style: dashed;
    opacity: 0.45;
    cursor: not-allowed;
  }

  .unsupported-note {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    font-size: 11.5px;
    color: var(--ink-muted);
  }

  .t2s-stage {
    position: relative;
    width: 100%;
    aspect-ratio: 16 / 10;
    border-radius: 12px;
    border: 1px solid var(--line);
    background: var(--bg-stage);
    overflow: hidden;
  }

  .t2s-stage canvas {
    width: 100%;
    height: 100%;
    display: block;
    object-fit: contain;
  }

  .t2s-hud {
    position: absolute;
    top: 12px;
    right: 12px;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 5px 12px;
    border-radius: var(--radius-pill);
    background: rgba(9, 9, 11, 0.78);
    border: 1px solid rgba(255, 255, 255, 0.12);
    backdrop-filter: blur(8px);
  }

  .t2s-glyph {
    font-family: var(--font-display);
    font-size: 20px;
    font-weight: 800;
    color: #FAFAFA;
    line-height: 1;
  }

  .t2s-controls {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }

  .t2s-ctrl-left,
  .t2s-ctrl-right {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .loop-on {
    border-color: var(--ok-border) !important;
    background: var(--ok-bg) !important;
    color: var(--ok) !important;
  }

  .speed-seg {
    display: inline-flex;
    align-items: center;
    gap: 2px;
    padding: 2px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .speed-btn {
    height: 24px;
    padding: 0 9px;
    border: none;
    border-radius: var(--radius-pill);
    background: transparent;
    color: var(--ink-muted);
    font-size: 11px;
    cursor: pointer;
  }

  .speed-btn.active {
    background: var(--action-bg);
    color: var(--action-ink);
    font-weight: 600;
  }

  @media (max-width: 640px) {
    .t2s-field {
      min-width: 0;
      width: 100%;
      height: 44px;
    }
    .t2s-input {
      font-size: 16px;
    }
    .t2s-presets {
      flex-wrap: nowrap;
      overflow-x: auto;
      scrollbar-width: none;
      padding-bottom: 2px;
    }
    .t2s-presets::-webkit-scrollbar {
      display: none;
    }
    .preset-pill {
      flex-shrink: 0;
      min-height: 34px;
      padding: 0 12px;
    }
    .t2s-stage {
      aspect-ratio: 4 / 3;
      max-height: 280px;
    }
    .t2s-controls {
      flex-direction: column;
      align-items: stretch;
    }
    .t2s-ctrl-left,
    .t2s-ctrl-right {
      justify-content: space-between;
    }
  }
</style>
