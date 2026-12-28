<script>
  import { onDestroy } from 'svelte';
  import { fade, scale } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import { downloadCsv } from '../lib/api.js';
  import {
    ensureMediaPipe,
    detectHandsForVideo,
    extractFeatures128,
    getHandDetectionConfidence,
    drawMediaPipeSkeleton,
  } from '../lib/mediapipe.js';
  import { playChime } from '../lib/audio.js';
  import Icon from './Icon.svelte';

  const BURST_TARGET = 10;
  const BURST_INTERVAL_MS = 250;
  const MIN_CONFIDENCE = 0.70;

  let subjectIdRaw = $state('S01_Responden');
  let selectedLetter = $state('G');
  let cameraActive = $state(false);
  let recording = $state(false);
  let burstCaptured = $state(0);
  let liveHands = $state(0);
  let liveConf = $state(null);
  let liveReady = $state(false);
  let recordedRows = $state([]); // { id, subject_id, label, hands, confidence, time, features[128] }

  let videoEl = $state(null);
  let canvasEl = $state(null);

  let stream = null;
  let rafId = null;
  let lastCaptureAt = 0;
  let rowSeq = 0;

  const dist = $derived(app.bootstrap?.evaluation?.dataset?.distribution || []);
  const distMap = $derived(Object.fromEntries(dist.map((d) => [d.label, d])));
  const classes = $derived(app.bootstrap?.classes || ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'K', 'L']);
  const oneHandSet = $derived(new Set(app.bootstrap?.one_hand_classes || ['C', 'E', 'I', 'L']));

  // Urutkan kelas berdasarkan jumlah sampel terendah untuk prioritas tambah data
  const priorityLetters = $derived.by(() => {
    if (dist.length === 0) return new Set(['G', 'F', 'B', 'K']);
    const sorted = [...dist].sort((a, b) => a.count - b.count);
    return new Set(sorted.slice(0, 4).map((d) => d.label));
  });

  const expectedHands = $derived(oneHandSet.has(selectedLetter) ? 1 : 2);
  const sanitizedSubjectId = $derived(
    (subjectIdRaw || '').trim().replace(/[^A-Za-z0-9_]/g, '_').replace(/_+/g, '_').replace(/^_|_$/g, '')
  );

  // Hitung ringkasan sampel terekam per huruf
  const countsByLetter = $derived.by(() => {
    const out = {};
    for (const r of recordedRows) out[r.label] = (out[r.label] || 0) + 1;
    return out;
  });

  // Sync initial letter when opened from EvalView or TranslatorView
  $effect(() => {
    if (app.datasetRecorderOpen) {
      if (app.recorderInitialLetter && classes.includes(app.recorderInitialLetter)) {
        selectedLetter = app.recorderInitialLetter;
      } else if (dist.length > 0) {
        const lowest = [...dist].sort((a, b) => a.count - b.count)[0];
        if (lowest) selectedLetter = lowest.label;
      }
    } else {
      stopCamera();
    }
  });

  onDestroy(() => {
    stopCamera();
  });

  function closeModal() {
    stopCamera();
    app.closeDatasetRecorder();
  }

  function handleKeydown(e) {
    if (app.datasetRecorderOpen && e.key === 'Escape') {
      e.preventDefault();
      closeModal();
    }
  }

  async function startCamera() {
    stopCamera();
    try {
      let media;
      try {
        media = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 640 }, height: { ideal: 400 }, facingMode: 'user' },
          audio: false,
        });
      } catch (_) {
        media = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      }
      if (!videoEl) {
        media.getTracks().forEach((t) => t.stop());
        return;
      }
      stream = media;
      videoEl.srcObject = media;
      videoEl.muted = true;
      await videoEl.play();
      cameraActive = true;
      app.cameraActive = true;

      let landmarker = null;
      ensureMediaPipe('VIDEO', (m) => app.notify(m))
        .then((lm) => { landmarker = lm; })
        .catch(() => {});

      const loop = (now) => {
        if (!stream || !videoEl || !canvasEl) return;
        rafId = requestAnimationFrame(loop);

        if (videoEl.readyState < 2 || videoEl.videoWidth <= 0 || videoEl.videoHeight <= 0) return;
        const ctx = canvasEl.getContext('2d');
        if (canvasEl.width !== videoEl.videoWidth || canvasEl.height !== videoEl.videoHeight) {
          canvasEl.width = videoEl.videoWidth;
          canvasEl.height = videoEl.videoHeight;
        }

        ctx.clearRect(0, 0, canvasEl.width, canvasEl.height);

        const res = landmarker ? detectHandsForVideo(landmarker, videoEl, now) : { landmarks: [], handedness: [] };
        const hands = res.landmarks || [];
        const conf = getHandDetectionConfidence(res);
        liveHands = hands.length;
        liveConf = conf;

        const validNow = hands.length === expectedHands && conf !== null && conf >= MIN_CONFIDENCE;
        liveReady = validNow;

        if (hands.length > 0) {
          drawMediaPipeSkeleton(ctx, canvasEl.width, canvasEl.height, hands, true);
        }

        // Controlled 10-sample burst capture at ~250ms strictly when hand count & confidence >= 0.70 match
        if (recording && validNow && now - lastCaptureAt >= BURST_INTERVAL_MS) {
          const feat128 = extractFeatures128(hands);
          if (feat128 && feat128.length === 128) {
            lastCaptureAt = now;
            burstCaptured += 1;
            recordedRows = [
              {
                id: ++rowSeq,
                subject_id: sanitizedSubjectId || 'S01_User',
                label: selectedLetter,
                hands: hands.length,
                confidence: Math.round(conf * 100),
                time: new Date().toLocaleTimeString('id-ID'),
                features: feat128,
              },
              ...recordedRows,
            ];
            if (burstCaptured >= BURST_TARGET) {
              recording = false;
              playChime(880, 0.11);
              app.notify(`Burst selesai: 10 sampel huruf ${selectedLetter} (${sanitizedSubjectId || 'S01_User'}) terekam.`);
            }
          }
        }
      };
      rafId = requestAnimationFrame(loop);
    } catch (err) {
      console.error(err);
      app.notify('Kamera tidak tersedia untuk perekaman dataset.');
    }
  }

  function stopCamera() {
    recording = false;
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    cameraActive = false;
    app.cameraActive = false;
    liveHands = 0;
    liveConf = null;
    liveReady = false;
  }

  async function toggleBurst() {
    if (recording) {
      recording = false;
      return;
    }
    if (!sanitizedSubjectId) {
      app.notify('Isi subject_id terlebih dahulu (huruf, angka, atau underscore).');
      return;
    }
    if (!cameraActive) {
      await startCamera();
      if (!cameraActive) return;
    }
    burstCaptured = 0;
    lastCaptureAt = 0;
    recording = true;
    playChime(620, 0.07);
  }

  function removeRow(id) {
    recordedRows = recordedRows.filter((r) => r.id !== id);
  }

  function exportLosoCsv() {
    if (recordedRows.length === 0) {
      app.notify('Belum ada sampel terekam untuk diunduh.');
      return;
    }
    // Kolom cocok penuh dengan landmarks.csv + kolom subject_id (auto-deteksi LeaveOneGroupOut)
    const header = ['subject_id', 'label', ...Array.from({ length: 128 }, (_, i) => `f${i}`)].join(',');
    const ordered = [...recordedRows].reverse();
    const lines = ordered.map((r) =>
      [r.subject_id, r.label, ...r.features.map((v) => Number(v).toFixed(6))].join(',')
    );
    const subjTag = sanitizedSubjectId || 'batch';
    downloadCsv(`landmarks_loso_${subjTag}_${ordered.length}.csv`, [header, ...lines].join('\n'));
    app.notify(`CSV LOSO (${ordered.length} baris + subject_id) berhasil diunduh.`);
  }
</script>

<svelte:window onkeydown={handleKeydown} />

{#if app.datasetRecorderOpen}
  <div class="rec-overlay" role="dialog" aria-modal="true" aria-label="Rekam Sampel Dataset LOSO" transition:fade={{ duration: 150 }}>
    <div class="rec-dialog" in:scale={{ start: 0.96, duration: 170 }}>
      <div class="rec-head">
        <div>
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
            <span class="tag tag-accent">LOSO Contributor Studio</span>
            <span class="mono" style="font-size:11px;color:var(--ink-muted);">subject_id + 128-D landmarks</span>
          </div>
          <h2 class="rec-title">Rekam Sampel Dataset (LOSO)</h2>
        </div>
        <button type="button" class="btn btn-sm" onclick={closeModal}>
          <Icon name="x" size={14} />
          <span>Tutup</span>
        </button>
      </div>

      <div class="rec-body">
        <!-- Left: Config + Camera Burst Recorder -->
        <div class="rec-left">
          <div class="rec-form-row">
            <label class="rec-label">
              <span class="label-xs">Subject ID (Signer Unik)</span>
              <input
                bind:value={subjectIdRaw}
                type="text"
                class="rec-input mono"
                placeholder="S01_Asyajj"
                maxlength="32"
              />
              <span class="mono" style="font-size:10.5px;color:var(--ink-muted);">
                Tersimpan sebagai: <strong>{sanitizedSubjectId || '(kosong)'}</strong>
              </span>
            </label>
          </div>

          <!-- Priority Class Suggestions -->
          <div>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;gap:8px;">
              <span class="label-xs">Pilih Huruf Target ({expectedHands} Tangan)</span>
              <span class="tag tag-warn" style="font-size:10px;">● Prioritas Tambah Data</span>
            </div>
            <div class="rec-letter-grid">
              {#each classes as c}
                {@const isPrio = priorityLetters.has(c)}
                {@const curCount = distMap[c]?.count ?? 0}
                {@const recCount = countsByLetter[c] ?? 0}
                <button
                  type="button"
                  class="rec-letter-btn"
                  class:active={selectedLetter === c}
                  class:prio={isPrio}
                  onclick={() => { selectedLetter = c; burstCaptured = 0; recording = false; }}
                >
                  <div class="rl-top">
                    <span class="rl-char">{c}</span>
                    {#if isPrio}<span class="prio-dot" title="Prioritas tambah data (sampel sedikit)"></span>{/if}
                  </div>
                  <span class="mono rl-sub">{curCount}{recCount ? `+${recCount}` : ''} · {oneHandSet.has(c) ? '1T' : '2T'}</span>
                </button>
              {/each}
            </div>
          </div>

          <!-- Camera Stage -->
          <div class="rec-cam-stage">
            <video bind:this={videoEl} autoplay playsinline muted></video>
            <canvas bind:this={canvasEl} width="640" height="400"></canvas>

            {#if !cameraActive}
              <div class="rec-cam-empty">
                <p>Rekam burst 10 sampel (keyakinan ≥70%).</p>
                <button type="button" class="btn btn-ink btn-sm" onclick={startCamera}>
                  <Icon name="camera" size={13} />
                  <span>Aktifkan Kamera</span>
                </button>
              </div>
            {:else}
              <div class="rec-live-pill" class:ready={liveReady}>
                <span class="mono">
                  Tangan {liveHands}/{expectedHands} · Conf {liveConf !== null ? `${Math.round(liveConf * 100)}%` : '—'}
                </span>
                <span>{liveReady ? 'Siap Rekam' : `Butuh ${expectedHands}T & ≥70%`}</span>
              </div>
            {/if}
          </div>

          <!-- Burst Progress & Actions -->
          <div class="rec-burst-bar">
            <div style="flex:1;">
              <div class="meter-head mono" style="margin-bottom:5px;">
                <span>{recording ? `Merekam burst huruf ${selectedLetter}...` : 'Progres Burst (250ms/sampel)'}</span>
                <strong>{burstCaptured}/{BURST_TARGET} sampel terekam</strong>
              </div>
              <div class="meter-track">
                <div class="meter-fill {recording ? 'ok' : 'accent'}" style="width:{(burstCaptured / BURST_TARGET) * 100}%"></div>
              </div>
            </div>

            <button
              type="button"
              class="btn {recording ? 'btn-danger' : 'btn-ink'} btn-sm"
              onclick={toggleBurst}
            >
              <Icon name={recording ? 'stop' : 'camera'} size={13} />
              <span>{recording ? 'Hentikan' : `Rekam 10 Sampel (${selectedLetter})`}</span>
            </button>
          </div>
        </div>

        <!-- Right: Queue & LOSO CSV Export -->
        <div class="rec-right">
          <div class="rec-q-head">
            <div>
              <span class="label-xs">Antrean Sampel Sesi</span>
              <div style="font-size:13px;font-weight:600;color:var(--ink);margin-top:2px;">
                <span class="mono">{recordedRows.length}</span> baris siap ekspor
              </div>
            </div>
            {#if recordedRows.length > 0}
              <button type="button" class="btn btn-ghost btn-sm" onclick={() => (recordedRows = [])}>
                Hapus Semua
              </button>
            {/if}
          </div>

          <div class="rec-q-list">
            {#if recordedRows.length === 0}
              <div class="rec-q-empty">
                Belum ada sampel direkam. Pilih huruf prioritas (bertitik amber) lalu klik <strong>Rekam 10 Sampel</strong>.
              </div>
            {:else}
              {#each recordedRows as r (r.id)}
                <div class="rec-q-item">
                  <div style="display:flex;align-items:center;gap:8px;">
                    <span class="rq-char">{r.label}</span>
                    <div>
                      <div class="mono" style="font-size:11.5px;color:var(--ink);">{r.subject_id}</div>
                      <div class="mono" style="font-size:10.5px;color:var(--ink-muted);">{r.hands}T · {r.confidence}% · {r.time}</div>
                    </div>
                  </div>
                  <button type="button" class="rq-del" onclick={() => removeRow(r.id)} aria-label="Hapus sampel">
                    <Icon name="x" size={12} />
                  </button>
                </div>
              {/each}
            {/if}
          </div>

          <div class="rec-q-foot">
            <div class="callout" style="font-size:11.5px;margin-bottom:10px;">
              Gabungkan berkas CSV unduhan ke <code>landmarks.csv</code> dengan minimal <strong>2 subject_id unik</strong> — server akan otomatis mengaktifkan <strong>LeaveOneGroupOut (LOSO CV)</strong> saat dimuat ulang.
            </div>
            <button
              type="button"
              class="btn btn-ink"
              style="width:100%;"
              disabled={recordedRows.length === 0}
              onclick={exportLosoCsv}
            >
              <Icon name="download" size={14} />
              <span>Unduh CSV (Format landmarks.csv + subject_id)</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
{/if}

<style>
  .rec-overlay {
    position: fixed;
    inset: 0;
    z-index: 130;
    background: rgba(9, 9, 11, 0.82);
    backdrop-filter: blur(8px);
    display: grid;
    place-items: center;
    padding: 20px;
    overflow-y: auto;
  }

  .rec-dialog {
    width: 100%;
    max-width: 1020px;
    max-height: calc(100vh - 40px);
    background: var(--bg-surface);
    border: 1px solid var(--line-strong);
    border-radius: 18px;
    box-shadow: 0 36px 80px -20px rgba(0, 0, 0, 0.92);
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  .rec-head {
    padding: 18px 22px;
    border-bottom: 1px solid var(--line-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .rec-title {
    font-family: var(--font-display);
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .rec-body {
    display: grid;
    grid-template-columns: 1.28fr 0.72fr;
    gap: 20px;
    padding: 20px 22px;
    overflow-y: auto;
  }

  .rec-left {
    display: flex;
    flex-direction: column;
    gap: 14px;
    min-width: 0;
  }

  .rec-label {
    display: flex;
    flex-direction: column;
    gap: 5px;
  }

  .rec-input {
    height: 38px;
    padding: 0 12px;
    border-radius: 10px;
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink);
    font-size: 13px;
  }

  .rec-letter-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 6px;
  }

  .rec-letter-btn {
    padding: 7px 8px;
    border-radius: 10px;
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink);
    text-align: left;
    cursor: pointer;
    transition: border-color 140ms ease, background 140ms ease;
  }

  .rec-letter-btn.prio {
    border-color: var(--accent-border);
  }

  .rec-letter-btn.active {
    border-color: var(--ok);
    background: var(--ok-bg);
  }

  .rl-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .rl-char {
    font-family: var(--font-display);
    font-size: 16px;
    font-weight: 800;
    line-height: 1;
  }

  .prio-dot {
    width: 6.5px;
    height: 6.5px;
    border-radius: 50%;
    background: #F59E0B;
  }

  .rl-sub {
    display: block;
    margin-top: 3px;
    font-size: 9.5px;
    color: var(--ink-muted);
  }

  .rec-cam-stage {
    position: relative;
    aspect-ratio: 16 / 9;
    border-radius: 12px;
    border: 1px solid var(--line);
    background: var(--bg-stage);
    overflow: hidden;
    display: grid;
    place-items: center;
  }

  .rec-cam-stage video {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
    transform: scaleX(-1);
    z-index: 1;
    pointer-events: none;
  }
  .rec-cam-stage canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
    z-index: 2;
    pointer-events: none;
  }

  .rec-cam-empty {
    position: relative;
    z-index: 2;
    text-align: center;
    max-width: 340px;
    padding: 20px;
  }

  .rec-cam-empty p {
    font-size: 12.5px;
    color: var(--ink-secondary);
    margin-bottom: 14px;
    line-height: 1.5;
  }

  .rec-live-pill {
    position: absolute;
    bottom: 10px;
    left: 10px;
    right: 10px;
    z-index: 4;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 6px 12px;
    border-radius: var(--radius-pill);
    background: rgba(9, 9, 11, 0.85);
    border: 1px solid rgba(245, 158, 11, 0.45);
    color: #FBBF24;
    font-size: 11px;
  }

  .rec-live-pill.ready {
    border-color: rgba(16, 185, 129, 0.5);
    color: #34D399;
  }

  .rec-burst-bar {
    display: flex;
    align-items: flex-end;
    gap: 12px;
    flex-wrap: wrap;
    padding: 12px 14px;
    border-radius: 12px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .rec-right {
    display: flex;
    flex-direction: column;
    border-left: 1px solid var(--line-subtle);
    padding-left: 20px;
    min-width: 0;
  }

  .rec-q-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
  }

  .rec-q-list {
    flex: 1;
    min-height: 220px;
    max-height: 360px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin-bottom: 12px;
  }

  .rec-q-empty {
    padding: 24px 14px;
    border-radius: 10px;
    border: 1px dashed var(--line);
    text-align: center;
    font-size: 12px;
    color: var(--ink-muted);
    line-height: 1.5;
  }

  .rec-q-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 8px 10px;
    border-radius: 9px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .rq-char {
    width: 28px;
    height: 28px;
    border-radius: 7px;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    display: grid;
    place-items: center;
    font-family: var(--font-display);
    font-weight: 800;
    font-size: 14px;
  }

  .rq-del {
    width: 24px;
    height: 24px;
    border-radius: 999px;
    border: none;
    background: transparent;
    color: var(--ink-muted);
    display: grid;
    place-items: center;
    cursor: pointer;
  }

  .rq-del:hover { color: var(--err); background: var(--err-bg); }

  @media (max-width: 860px) {
    .rec-body { grid-template-columns: 1fr; }
    .rec-right { border-left: none; padding-left: 0; border-top: 1px solid var(--line-subtle); padding-top: 16px; }
    .rec-letter-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  }

  @media (max-width: 680px) {
    .rec-overlay {
      align-items: flex-end;
      padding: 0;
    }
    .rec-dialog {
      max-height: 92dvh;
      border-radius: 20px 20px 0 0;
      padding-bottom: env(safe-area-inset-bottom, 0px);
    }
    .rec-head,
    .rec-body {
      padding-left: 16px;
      padding-right: 16px;
    }
    .rec-input {
      height: 44px;
      font-size: 16px;
    }
    .rec-cam-stage {
      aspect-ratio: 4 / 3;
    }
  }
</style>
