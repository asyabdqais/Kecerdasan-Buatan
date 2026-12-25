<script>
  import { onDestroy } from 'svelte';
  import { fade, scale } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import { guidePhotos } from '../lib/guidePhotos.svelte.js';
  import Icon from './Icon.svelte';

  const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'K', 'L'];

  let tab = $state('camera'); // 'camera' | 'upload'
  let cameraActive = $state(false);
  let facingMode = $state('user');
  let countdown = $state(0);
  let flashActive = $state(false);

  let videoEl = $state(null);
  let fileInputEl = $state(null);

  let stream = null;
  let countTimer = 0;

  const letter = $derived(guidePhotos.captureLetter || 'A');
  const currentSrc = $derived(guidePhotos.getSrc(letter));
  const isCustom = $derived(guidePhotos.isCustom(letter));
  const customCount = $derived(guidePhotos.customCount);
  const guideInfo = $derived(
    (app.bootstrap?.guides || []).find((g) => g.label === letter) || null
  );

  $effect(() => {
    if (!guidePhotos.captureOpen) {
      stopCamera();
    }
  });

  onDestroy(() => {
    stopCamera();
  });

  function closeModal() {
    stopCamera();
    guidePhotos.closeCapture();
  }

  function handleKeydown(e) {
    if (guidePhotos.captureOpen && e.key === 'Escape') {
      e.preventDefault();
      closeModal();
    }
  }

  async function startCamera(nextFacing = facingMode) {
    stopCamera();
    facingMode = nextFacing;
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 800 }, height: { ideal: 600 }, facingMode: { ideal: facingMode } },
        audio: false,
      });
      stream = media;
      if (videoEl) {
        videoEl.srcObject = media;
        await videoEl.play();
      }
      cameraActive = true;
      app.cameraActive = true;
    } catch (err) {
      console.error(err);
      app.notify('Kamera tidak tersedia. Gunakan Unggah Foto.');
      tab = 'upload';
    }
  }

  function stopCamera() {
    clearInterval(countTimer);
    countTimer = 0;
    countdown = 0;
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    if (cameraActive) {
      cameraActive = false;
      app.cameraActive = false;
    }
  }

  function switchCamera() {
    const next = facingMode === 'user' ? 'environment' : 'user';
    facingMode = next;
    if (cameraActive) startCamera(next);
  }

  async function startCountdownCapture() {
    if (!cameraActive) {
      await startCamera();
      if (!cameraActive) return;
    }
    clearInterval(countTimer);
    countdown = 3;
    countTimer = window.setInterval(() => {
      countdown -= 1;
      if (countdown <= 0) {
        clearInterval(countTimer);
        countTimer = 0;
        snapFromVideo();
      }
    }, 850);
  }

  async function snapFromVideo() {
    if (!videoEl || videoEl.videoWidth === 0) return;
    const outW = 800;
    const outH = 600;
    const canvas = document.createElement('canvas');
    canvas.width = outW;
    canvas.height = outH;
    const ctx = canvas.getContext('2d');

    // Center-crop video cleanly into 4:3 frame
    const vw = videoEl.videoWidth;
    const vh = videoEl.videoHeight;
    const targetAspect = outW / outH;
    const srcAspect = vw / vh;
    let sx = 0, sy = 0, sw = vw, sh = vh;
    if (srcAspect > targetAspect) {
      sw = vh * targetAspect;
      sx = (vw - sw) / 2;
    } else {
      sh = vw / targetAspect;
      sy = (vh - sh) / 2;
    }

    ctx.save();
    if (facingMode === 'user') {
      ctx.translate(outW, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(videoEl, sx, sy, sw, sh, 0, 0, outW, outH);
    ctx.restore();

    const dataUrl = canvas.toDataURL('image/jpeg', 0.88);
    flashActive = true;
    window.setTimeout(() => { flashActive = false; }, 180);
    await guidePhotos.savePhoto(letter, dataUrl);
    app.notify(`Foto huruf ${letter} tersimpan.`);
  }

  function handleUpload(e) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = async () => {
        const outW = 800;
        const outH = 600;
        const canvas = document.createElement('canvas');
        canvas.width = outW;
        canvas.height = outH;
        const ctx = canvas.getContext('2d');

        const targetAspect = outW / outH;
        const srcAspect = img.width / img.height;
        let sx = 0, sy = 0, sw = img.width, sh = img.height;
        if (srcAspect > targetAspect) {
          sw = img.height * targetAspect;
          sx = (img.width - sw) / 2;
        } else {
          sh = img.width / targetAspect;
          sy = (img.height - sh) / 2;
        }
        ctx.drawImage(img, sx, sy, sw, sh, 0, 0, outW, outH);
        const dataUrl = canvas.toDataURL('image/jpeg', 0.88);
        await guidePhotos.savePhoto(letter, dataUrl);
        app.notify(`Foto huruf ${letter} terpasang.`);
      };
      img.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  }

  async function handleRemove() {
    await guidePhotos.removePhoto(letter);
    app.notify(`Foto lokal huruf ${letter} dihapus.`);
  }

  function handleDownloadOne() {
    if (guidePhotos.downloadLetter(letter)) {
      app.notify(`Mengunduh ${letter}.jpg`);
    }
  }

  function handleDownloadAll() {
    const n = guidePhotos.downloadAll();
    if (n > 0) app.notify(`Mengunduh ${n} foto panduan.`);
  }
</script>

<svelte:window onkeydown={handleKeydown} />

{#if guidePhotos.captureOpen}
  <div
    class="pc-overlay"
    role="dialog"
    aria-modal="true"
    aria-label="Pasang Foto Panduan Huruf {letter}"
    transition:fade={{ duration: 150 }}
  >
    <div class="pc-backdrop" role="presentation" onclick={closeModal}></div>
    <div class="pc-dialog" in:scale={{ start: 0.96, duration: 170 }}>
      <div class="pc-head">
        <div>
          <h2 class="pc-title">Foto Panduan Huruf {letter}</h2>
          <p class="pc-sub">
            {guideInfo ? `${guideInfo.hands} Tangan · ${guideInfo.tip}` : 'Simpan foto tangan asli 4:3.'}
          </p>
        </div>
        <button type="button" class="btn btn-sm" onclick={closeModal}>
          <Icon name="x" size={14} />
          <span>Tutup</span>
        </button>
      </div>

      <!-- Quick Letter Strip (A-L) -->
      <div class="pc-letters no-scrollbar">
        {#each LETTERS as l}
          {@const hasImg = Boolean(guidePhotos.getSrc(l))}
          <button
            type="button"
            class="pc-ltr-btn mono"
            class:active={letter === l}
            class:has-img={hasImg}
            onclick={() => { guidePhotos.captureLetter = l; }}
          >
            <span>{l}</span>
            {#if hasImg}<i class="pc-ltr-dot"></i>{/if}
          </button>
        {/each}
      </div>

      <!-- Mode Switch -->
      <div class="pc-toolbar">
        <div class="tabs">
          <button
            type="button"
            class="tab-btn"
            class:active={tab === 'camera'}
            onclick={() => (tab = 'camera')}
          >
            Potret Kamera
          </button>
          <button
            type="button"
            class="tab-btn"
            class:active={tab === 'upload'}
            onclick={() => { stopCamera(); tab = 'upload'; }}
          >
            Unggah Foto
          </button>
        </div>

        {#if tab === 'camera' && cameraActive}
          <button type="button" class="btn btn-sm" onclick={switchCamera}>
            <Icon name="switch-camera" size={13} />
            <span>{facingMode === 'user' ? 'Belakang' : 'Depan'}</span>
          </button>
        {/if}
      </div>

      <input bind:this={fileInputEl} type="file" accept="image/*" hidden onchange={handleUpload} />

      <div class="pc-grid">
        <!-- Capture / Upload Zone -->
        <div class="pc-stage">
          {#if tab === 'camera'}
            <div class="pc-cam-box">
              <video
                bind:this={videoEl}
                autoplay
                playsinline
                muted
                class:mirrored={facingMode === 'user'}
                class:active={cameraActive}
              ></video>
              <div class="pc-guide-box" aria-hidden="true"></div>

              {#if countdown > 0}
                <div class="pc-countdown">{countdown}</div>
              {/if}
              {#if flashActive}
                <div class="pc-flash"></div>
              {/if}

              {#if !cameraActive}
                <div class="pc-cam-empty">
                  <button type="button" class="btn btn-ink" onclick={() => startCamera()}>
                    <Icon name="camera" size={14} />
                    <span>Aktifkan Kamera</span>
                  </button>
                </div>
              {/if}
            </div>

            <div class="pc-cam-actions">
              <button
                type="button"
                class="btn btn-ink"
                disabled={countdown > 0}
                onclick={startCountdownCapture}
              >
                <Icon name="camera" size={14} />
                <span>{countdown > 0 ? `Tahan (${countdown})...` : 'Potret (3 Detik)'}</span>
              </button>
              {#if cameraActive}
                <button type="button" class="btn" onclick={snapFromVideo}>Potret Langsung</button>
              {/if}
            </div>
          {:else}
            <button
              type="button"
              class="pc-upload-drop"
              onclick={() => fileInputEl?.click()}
            >
              <Icon name="upload" size={20} />
              <strong>Pilih foto dari perangkat</strong>
              <span>Otomatis dipotong pas 4:3</span>
            </button>
          {/if}
        </div>

        <!-- Current Saved Preview & Permanent Export Actions -->
        <div class="pc-preview-col">
          <span class="label-xs">Pratinjau Aktif ({letter}.jpg)</span>
          <div class="pc-prev-frame">
            {#if currentSrc}
              <img src={currentSrc} alt="Pratinjau huruf {letter}" draggable="false" />
            {:else}
              <span class="pc-prev-empty">Belum ada foto</span>
            {/if}
          </div>

          <div class="pc-prev-actions">
            <button type="button" class="btn btn-sm" disabled={!currentSrc} onclick={handleDownloadOne}>
              <Icon name="download" size={12} />
              <span>Unduh {letter}.jpg</span>
            </button>
            {#if customCount > 0}
              <button type="button" class="btn btn-sm" onclick={handleDownloadAll}>
                <Icon name="download" size={12} />
                <span>Unduh Semua ({customCount})</span>
              </button>
            {/if}
            {#if isCustom}
              <button type="button" class="btn btn-danger btn-sm" onclick={handleRemove}>
                Hapus
              </button>
            {/if}
          </div>
          <p class="pc-note mono">
            Simpan ke <code>public/guides/{letter}.jpg</code> untuk permanen.
          </p>
        </div>
      </div>
    </div>
  </div>
{/if}

<style>
  .pc-overlay {
    position: fixed;
    inset: 0;
    z-index: 150;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
  }

  .pc-backdrop {
    position: absolute;
    inset: 0;
    background: rgba(0, 0, 0, 0.72);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
  }

  .pc-dialog {
    position: relative;
    z-index: 2;
    width: 100%;
    max-width: 780px;
    max-height: 90dvh;
    overflow-y: auto;
    border-radius: 18px;
    background: var(--bg-surface);
    border: 1px solid var(--line-strong);
    box-shadow: 0 28px 70px rgba(0, 0, 0, 0.85);
    padding: 20px 22px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .pc-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }

  .pc-title {
    font-family: var(--font-display);
    font-size: 19px;
    font-weight: 800;
    letter-spacing: -0.025em;
    color: var(--ink);
  }

  .pc-sub {
    margin-top: 3px;
    font-size: 12.5px;
    color: var(--ink-secondary);
  }

  .pc-letters {
    display: flex;
    gap: 6px;
    overflow-x: auto;
    padding-bottom: 2px;
  }

  .pc-ltr-btn {
    position: relative;
    flex-shrink: 0;
    width: 38px;
    height: 36px;
    border-radius: 9px;
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    display: grid;
    place-items: center;
  }

  .pc-ltr-btn.active {
    background: var(--action-bg);
    border-color: transparent;
    color: var(--action-ink);
  }

  .pc-ltr-dot {
    position: absolute;
    top: 4px;
    right: 4px;
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: #10B981;
  }

  .pc-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }

  .pc-grid {
    display: grid;
    grid-template-columns: 1.25fr 0.75fr;
    gap: 16px;
    align-items: start;
  }

  .pc-stage {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .pc-cam-box {
    position: relative;
    width: 100%;
    aspect-ratio: 4 / 3;
    border-radius: 12px;
    border: 1px solid var(--line);
    background: var(--bg-stage);
    overflow: hidden;
    display: grid;
    place-items: center;
  }

  .pc-cam-box video {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    opacity: 0;
  }

  .pc-cam-box video.active { opacity: 1; }
  .pc-cam-box video.mirrored { transform: scaleX(-1); }

  .pc-guide-box {
    position: absolute;
    inset: 14%;
    border: 1px dashed rgba(255, 255, 255, 0.22);
    border-radius: 14px;
    pointer-events: none;
  }

  .pc-countdown {
    position: relative;
    z-index: 4;
    width: 72px;
    height: 72px;
    border-radius: 999px;
    background: rgba(9, 9, 11, 0.76);
    border: 2px solid #10B981;
    color: #FAFAFA;
    font-family: var(--font-display);
    font-size: 34px;
    font-weight: 800;
    display: grid;
    place-items: center;
  }

  .pc-flash {
    position: absolute;
    inset: 0;
    z-index: 5;
    background: #FFFFFF;
    opacity: 0.75;
    pointer-events: none;
  }

  .pc-cam-empty {
    position: relative;
    z-index: 3;
  }

  .pc-cam-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  .pc-upload-drop {
    width: 100%;
    aspect-ratio: 4 / 3;
    border-radius: 12px;
    border: 1px dashed var(--line-strong);
    background: var(--bg-nested);
    color: var(--ink);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    cursor: pointer;
    transition: border-color 140ms ease, background 140ms ease;
  }

  .pc-upload-drop:hover {
    border-color: var(--line-ink);
    background: var(--bg-hover);
  }

  .pc-upload-drop span {
    font-size: 12px;
    color: var(--ink-muted);
  }

  .pc-preview-col {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .pc-prev-frame {
    width: 100%;
    aspect-ratio: 4 / 3;
    border-radius: 10px;
    border: 1px solid var(--line);
    background: var(--bg-stage);
    overflow: hidden;
    display: grid;
    place-items: center;
  }

  .pc-prev-frame img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }

  .pc-prev-empty {
    font-size: 12px;
    color: var(--ink-muted);
  }

  .pc-prev-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .pc-note {
    font-size: 10.5px;
    color: var(--ink-muted);
    line-height: 1.5;
  }

  @media (max-width: 680px) {
    .pc-overlay {
      align-items: flex-end;
      padding: 0;
    }
    .pc-dialog {
      max-height: 92dvh;
      border-radius: 20px 20px 0 0;
      padding: 18px 16px calc(18px + env(safe-area-inset-bottom, 0px)) 16px;
    }
    .pc-grid {
      grid-template-columns: 1fr;
    }
  }
</style>
