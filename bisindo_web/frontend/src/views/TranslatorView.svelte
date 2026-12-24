<script>
  import { onDestroy } from 'svelte';
  import { fade, slide } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import { apiPredict, apiTestSample, downloadCsv, downloadJson } from '../lib/api.js';
  import {
    ensureMediaPipe,
    extractFeatures128,
    getHandDetectionConfidence,
    checkCameraFraming,
    drawMediaPipeSkeleton,
    drawGhostPoseOverlay,
    drawSkeletonFrom128,
    detectImageFile,
  } from '../lib/mediapipe.js';
  import { getSmartWordSuggestions } from '../lib/wordMatch.js';
  import { playChime, speakIndonesian } from '../lib/audio.js';
  import Icon from '../components/Icon.svelte';
  import PageHeader from '../components/PageHeader.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import PillButton from '../components/PillButton.svelte';
  import StatusBadge from '../components/StatusBadge.svelte';
  import LivePcaRadar from '../components/LivePcaRadar.svelte';
  import TextToSignPlayer from '../components/TextToSignPlayer.svelte';
  import FullscreenSpeechModal from '../components/FullscreenSpeechModal.svelte';
  import Magnet from '../components/Magnet.svelte';
  import DecryptedText from '../components/DecryptedText.svelte';
  import ClickSpark from '../components/ClickSpark.svelte';
  import { reveal } from '../lib/reveal.js';

  const RING_R = 39;
  const RING_CIRC = 2 * Math.PI * RING_R;
  const HOLD_PRESETS = [600, 900, 1200, 1500];
  const WINDOW_PRESETS = [7, 8, 9, 10];
  const FRAMING_DEBOUNCE_MS = 400;

  let inputMode = $state('webcam'); // 'webcam' | 'upload' | 'simulator' | 'text2sign'
  let cameraActive = $state(false);
  let hasVisual = $state(false);
  let autoCommit = $state(true);
  let mirrorView = $state(true);
  let showXaiOverlay = $state(true);
  let showGhostPose = $state(false);
  let ghostLetter = $state('A');
  let holdDurationMs = $state(900);
  let windowSize = $state(8);
  let radarCollapsed = $state(false);
  let fullscreenOpen = $state(false);

  let showInspector = $state(false);
  let inspectorTab = $state('consensus'); // 'consensus' | 'top5' | 'xai'
  let correctionOpen = $state(false);

  // Live Telemetry & Debounced Framing Pre-Check
  let hudHands = $state(0);
  let hudFps = $state(0);
  let hudMpMs = $state(0);
  let hudApiMs = $state(0);
  let handConfidence = $state(null);
  let framingWarning = $state(null); // debounced { code, message, tone } | null
  let simTruth = $state('');

  // Temporal Smoothing & Hold-to-Commit State
  let smoothedLetter = $state(null);
  let holdLetter = $state('—');
  let holdRatio = $state(0);
  let holdActive = $state(false);

  // Word Builder & Session Stats
  let spelledChars = $state([]);
  let speechHistory = $state([]);
  let pred = $state(null);
  let sessionPredCount = $state(0);
  let sessionConfSum = $state(0);
  let sessionOodCount = $state(0);

  let videoEl = $state(null);
  let canvasEl = $state(null);
  let fileInputEl = $state(null);

  // Non-reactive loop handles
  let stream = null;
  let rafId = null;
  let lastFrameTime = 0;
  let fpsSmooth = 0;
  let mpMsSmooth = 0;
  let lastInferTime = 0;
  let inferInFlight = false;
  let voteWindow = [];
  let holdStart = 0;
  let holdCooldownUntil = 0;
  let lastPredSnapshot = null;
  let pendingFramingCode = null;
  let pendingFramingSince = 0;

  const classes = $derived(app.bootstrap?.classes || ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'K', 'L']);
  const guides = $derived(app.bootstrap?.guides || []);
  const wordBank = $derived(app.bootstrap?.word_bank || []);
  const totalSamples = $derived(app.bootstrap?.evaluation?.dataset?.total_samples || 554);

  const activeGhostGuide = $derived(guides.find((g) => g.label === ghostLetter) || guides[0] || null);
  const spelledText = $derived(spelledChars.join(''));
  const smartSuggestions = $derived(getSmartWordSuggestions(spelledText, wordBank, 6));
  const displayLetter = $derived(smoothedLetter || pred?.prediction || '—');

  const isPredOod = $derived(Boolean(pred && (pred.ood_detail?.is_ood || pred.ood?.status === 'ANOMALY' || !pred.hand_valid)));
  const isPredAmbiguous = $derived(Boolean(pred?.is_ambiguous));
  const holdSecondsLabel = $derived(`${(holdDurationMs / 1000).toFixed(1)}s`);

  // React to auto-action handoff from Home / Navbar
  $effect(() => {
    const act = app.studioAutoAction;
    if (!act) return;
    app.studioAutoAction = null;
    if (act === 'camera') startWebcam();
    else if (act === 'sim') runSimulator();
    else if (act === 'text2sign') {
      stopWebcam();
      inputMode = 'text2sign';
    }
  });

  // Re-run prediction automatically when user switches active model in Navbar
  $effect(() => {
    const model = app.activeModel;
    if (app.lastFeatures && pred && pred.active_model !== model) {
      const targetRef = showGhostPose ? ghostLetter : null;
      apiPredict(app.lastFeatures, app.lastHands, model, targetRef)
        .then((res) => {
          applyPrediction(res, app.lastFeatures, app.lastHands, false);
        })
        .catch(() => {});
    }
  });

  onDestroy(() => {
    stopWebcam();
  });

  function applyPrediction(res, features, hands, saveLog = false) {
    pred = res;
    lastPredSnapshot = res;
    hudApiMs = Math.round(res.inference_ms ?? res.latency_ms ?? 0);
    sessionPredCount += 1;
    sessionConfSum += Number(res.confidence || 0);
    if (res.ood_detail?.is_ood || res.ood?.status === 'ANOMALY') {
      sessionOodCount += 1;
    }
    app.recordPrediction(res, features, hands, saveLog);
  }

  function updateDebouncedFraming(candidate, now) {
    const code = candidate ? candidate.code : null;
    if (code === pendingFramingCode) {
      if (now - pendingFramingSince >= FRAMING_DEBOUNCE_MS) {
        const currentCode = framingWarning ? framingWarning.code : null;
        if (currentCode !== code || (candidate && framingWarning?.message !== candidate.message)) {
          framingWarning = candidate;
        }
      }
    } else {
      pendingFramingCode = code;
      pendingFramingSince = now;
    }
  }

  async function startWebcam() {
    stopWebcam();
    inputMode = 'webcam';
    try {
      const landmarker = await ensureMediaPipe('VIDEO', (msg) => app.notify(msg));
      const media = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 960 }, height: { ideal: 600 }, facingMode: 'user' },
        audio: false,
      });
      stream = media;
      videoEl.srcObject = media;
      await videoEl.play();

      cameraActive = true;
      hasVisual = true;
      voteWindow = [];
      smoothedLetter = null;
      framingWarning = null;
      pendingFramingCode = null;
      resetHold();
      lastFrameTime = performance.now();

      const loop = (now) => {
        if (!stream || !canvasEl || !videoEl) return;
        const dt = Math.max(now - lastFrameTime, 1);
        lastFrameTime = now;
        fpsSmooth = fpsSmooth ? fpsSmooth * 0.88 + (1000 / dt) * 0.12 : 1000 / dt;
        hudFps = Math.round(fpsSmooth);

        const ctx = canvasEl.getContext('2d');
        if (videoEl.videoWidth > 0 && (canvasEl.width !== videoEl.videoWidth || canvasEl.height !== videoEl.videoHeight)) {
          canvasEl.width = videoEl.videoWidth;
          canvasEl.height = videoEl.videoHeight;
        }

        ctx.save();
        if (mirrorView) {
          ctx.translate(canvasEl.width, 0);
          ctx.scale(-1, 1);
        }
        ctx.drawImage(videoEl, 0, 0, canvasEl.width, canvasEl.height);
        ctx.restore();

        const mpStart = performance.now();
        const res = landmarker.detectForVideo(videoEl, now);
        const mpElapsed = performance.now() - mpStart;
        mpMsSmooth = mpMsSmooth ? mpMsSmooth * 0.85 + mpElapsed * 0.15 : mpElapsed;
        hudMpMs = Math.round(mpMsSmooth);

        const hands = res.landmarks || [];
        hudHands = hands.length;
        handConfidence = getHandDetectionConfidence(res);

        // Draw Ghost Pose underneath live skeleton
        if (showGhostPose && activeGhostGuide?.ghost_landmarks) {
          drawGhostPoseOverlay(
            ctx,
            canvasEl.width,
            canvasEl.height,
            activeGhostGuide.ghost_landmarks,
            hands,
            mirrorView,
            activeGhostGuide.label
          );
        }

        if (hands.length > 0) {
          // Lightweight debounced framing & lighting pre-check (400ms)
          const rawCheck = checkCameraFraming(hands, handConfidence);
          updateDebouncedFraming(rawCheck, now);

          drawMediaPipeSkeleton(ctx, canvasEl.width, canvasEl.height, hands, mirrorView, {
            showXai: showXaiOverlay,
            xaiFingers: lastPredSnapshot?.xai?.fingers || null,
          });
          const feat128 = extractFeatures128(hands);

          if (!inferInFlight && now - lastInferTime >= 160) {
            lastInferTime = now;
            inferInFlight = true;
            const targetRef = showGhostPose ? ghostLetter : null;
            apiPredict(feat128, hands.length, app.activeModel, targetRef)
              .then((out) => {
                if (!stream) return;
                applyPrediction(out, feat128, hands.length, false);
                handleTemporalAndHold(out, now);
              })
              .catch(() => {})
              .finally(() => {
                inferInFlight = false;
              });
          }
        } else {
          voteWindow = [];
          smoothedLetter = null;
          handConfidence = null;
          updateDebouncedFraming(null, now);
          resetHold();
        }

        rafId = requestAnimationFrame(loop);
      };
      rafId = requestAnimationFrame(loop);
    } catch (err) {
      console.error(err);
      app.notify('Kamera tidak tersedia. Anda tetap bisa mengunggah foto, mencoba simulasi, atau Teks → Isyarat.');
    }
  }

  function stopWebcam() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    cameraActive = false;
    hudFps = 0;
    hudMpMs = 0;
    handConfidence = null;
    framingWarning = null;
    smoothedLetter = null;
    resetHold();
  }

  function resetHold() {
    holdLetter = '—';
    holdStart = 0;
    holdRatio = 0;
    holdActive = false;
  }

  function handleTemporalAndHold(out, now) {
    const oodFrame = Boolean(out.ood_detail?.is_ood || out.ood?.status === 'ANOMALY' || !out.hand_valid);

    if (!oodFrame) {
      voteWindow.push(out.prediction);
      while (voteWindow.length > windowSize) voteWindow.shift();
    } else if (voteWindow.length > 0) {
      voteWindow.shift();
    }

    if (voteWindow.length === 0) {
      smoothedLetter = null;
      resetHold();
      return;
    }

    const counts = {};
    for (const l of voteWindow) counts[l] = (counts[l] || 0) + 1;
    const [voted, voteCount] = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
    const minQuorum = Math.ceil(windowSize * 0.5);

    if (voteCount >= Math.min(3, minQuorum)) {
      smoothedLetter = voted;
    }

    if (
      !autoCommit ||
      oodFrame ||
      out.is_ambiguous ||
      voteCount < minQuorum ||
      now < holdCooldownUntil
    ) {
      resetHold();
      return;
    }

    if (holdLetter !== voted) {
      holdLetter = voted;
      holdStart = now;
    }

    holdActive = true;
    holdRatio = Math.min(1, (now - holdStart) / holdDurationMs);

    if (holdRatio >= 1) {
      appendChar(voted);
      playChime(780, 0.09);
      app.notify(`Huruf "${voted}" terkunci ke Pengeja Kata.`);
      holdCooldownUntil = now + 720;
      resetHold();
    }
  }

  async function handleFileUpload(e) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    stopWebcam();
    inputMode = 'upload';
    hasVisual = true;
    simTruth = '';
    try {
      const tMp = performance.now();
      const det = await detectImageFile(file, canvasEl);
      hudMpMs = Math.round(performance.now() - tMp);
      hudHands = det.hands;
      handConfidence = det.handConfidence;

      if (!det.features) {
        app.notify('Tidak ada tangan terdeteksi pada foto tersebut.');
        return;
      }
      const targetRef = showGhostPose ? ghostLetter : null;
      const out = await apiPredict(det.features, det.hands, app.activeModel, targetRef);
      applyPrediction(out, det.features, det.hands, true);
      smoothedLetter = out.prediction;

      if (canvasEl && det.rawHands?.length && showXaiOverlay) {
        const ctx = canvasEl.getContext('2d');
        drawMediaPipeSkeleton(ctx, canvasEl.width, canvasEl.height, det.rawHands, false, {
          showXai: true,
          xaiFingers: out.xai?.fingers || null,
        });
      }
      app.notify(`Terbaca huruf ${out.prediction} (${out.confidence.toFixed(1)}%).`);
    } catch (err) {
      console.error(err);
      app.notify('Gagal memproses foto.');
    }
  }

  async function runSimulator(label = null) {
    stopWebcam();
    inputMode = 'simulator';
    hasVisual = true;
    handConfidence = null;
    hudMpMs = 0;
    try {
      const targetRef = showGhostPose ? ghostLetter : null;
      const payload = await apiTestSample(app.activeModel, label, targetRef);
      const { sample, result } = payload;
      applyPrediction(result, sample.features, sample.detected_hands, true);
      smoothedLetter = result.prediction;
      hudHands = sample.detected_hands;
      simTruth = `Sampel #${sample.sample_index} · Label Asli: ${sample.true_label} (${sample.true_label === result.prediction ? 'Tepat' : 'Meleset'})`;

      if (canvasEl) {
        canvasEl.width = 960;
        canvasEl.height = 600;
        drawSkeletonFrom128(canvasEl, sample.features, {
          subtitle: `SAMPEL NYATA #${sample.sample_index}  |  ASLI: ${sample.true_label}  |  PREDIKSI: ${result.prediction}`,
        });
      }
    } catch (err) {
      console.error(err);
      app.notify('Gagal memuat sampel uji.');
    }
  }

  function openRecorderFromStudio() {
    stopWebcam();
    app.openDatasetRecorder(pred?.prediction || null);
  }

  function appendChar(ch) {
    spelledChars = [...spelledChars, ch];
  }

  function speakAndRecord(text) {
    const clean = (text || '').trim();
    if (!clean) {
      speakIndonesian('', (m) => app.notify(m));
      return;
    }
    speakIndonesian(clean, (m) => app.notify(m));
    speechHistory = [clean, ...speechHistory.filter((item) => item !== clean)].slice(0, 6);
  }

  function applySuggestion(word) {
    const parts = spelledText.split(' ');
    parts[parts.length - 1] = word;
    spelledChars = parts.join(' ').split('');
    playChime(700, 0.06);
    speakAndRecord(word);
  }

  async function copyText() {
    const txt = spelledText.trim();
    if (!txt) return;
    try {
      await navigator.clipboard.writeText(txt);
      app.notify(`Disalin: "${txt}"`);
    } catch (_) {
      app.notify(`Teks: "${txt}"`);
    }
  }

  function submitCorrection(trueLabel) {
    if (!app.lastFeatures || app.lastFeatures.length !== 128) {
      app.notify('Belum ada vektor 128-D yang dapat dikoreksi.');
      correctionOpen = false;
      return;
    }
    app.addCorrectedSample({
      label: trueLabel,
      predicted: pred?.prediction || null,
      confidence: pred?.confidence ?? null,
      detected_hands: app.lastHands,
      timestamp: new Date().toISOString(),
      features: [...app.lastFeatures],
    });
    correctionOpen = false;
    playChime(660, 0.07);
    app.notify(`Koreksi tersimpan: label asli "${trueLabel}" (${app.activeLearningSamples.length} sampel).`);
  }

  function exportCorrectedSamplesCsv() {
    const items = app.activeLearningSamples;
    if (items.length === 0) {
      app.notify('Belum ada sampel koreksi untuk diekspor.');
      return;
    }
    const header = ['label', ...Array.from({ length: 128 }, (_, i) => `f${i}`)].join(',');
    const rows = items.map((it) => [it.label, ...it.features.map((v) => Number(v).toFixed(6))].join(','));
    downloadCsv(`isyarat_koreksi_landmarks_${items.length}.csv`, [header, ...rows].join('\n'));
    app.notify(`Diekspor ${items.length} sampel format landmarks.csv.`);
  }

  function exportSessionJson() {
    const avgConf = sessionPredCount > 0 ? Number((sessionConfSum / sessionPredCount).toFixed(2)) : null;
    const payload = {
      exported_at: new Date().toISOString(),
      active_model: app.activeModel,
      assembled_text: spelledText.trim(),
      speech_history: speechHistory,
      telemetry: {
        total_predictions: sessionPredCount,
        mean_confidence_pct: avgConf,
        ood_count: sessionOodCount,
        last_mediapipe_ms: hudMpMs,
        last_api_ms: hudApiMs,
        last_fps: hudFps,
      },
      corrected_samples_count: app.activeLearningSamples.length,
      corrected_samples: app.activeLearningSamples,
      session_logs: app.sessionLogs,
    };
    downloadJson('isyarat_session_export.json', payload);
    app.notify('Laporan sesi JSON berhasil diunduh.');
  }

  function exportLogCsv() {
    if (app.sessionLogs.length === 0) {
      app.notify('Belum ada riwayat deteksi di sesi ini.');
      return;
    }
    const headers = ['Waktu', 'Model', 'Prediksi', 'Keyakinan(%)', 'Tangan', 'Konsensus', 'OOD', 'Latensi(ms)'];
    const rows = app.sessionLogs.map((r) => [
      r.time, r.model, r.prediction, r.confidence, r.hands, `"${r.consensus}"`, r.ood, r.latency_ms,
    ]);
    downloadCsv('isyarat_session_log.csv', [headers.join(','), ...rows.map((r) => r.join(','))].join('\n'));
  }

  function handleKeydown(e) {
    if (fullscreenOpen || app.datasetRecorderOpen) return;
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'BUTTON' || tag === 'SELECT') return;
    if (e.key === 'Enter' && pred) {
      e.preventDefault();
      appendChar(displayLetter !== '—' ? displayLetter : pred.prediction);
      playChime(700, 0.08);
    } else if (e.key === 'Backspace' && spelledChars.length > 0) {
      e.preventDefault();
      spelledChars = spelledChars.slice(0, -1);
    }
  }
</script>

<svelte:window onkeydown={handleKeydown} />

<div class="translator-root">
  <PageHeader
    eyebrow={cameraActive ? `Kamera Aktif · ${hudFps} FPS · ${app.activeModel}` : `Penerjemah Dua Arah · ${app.activeModel}`}
    title="Penerjemah Isyarat"
    subtitle="Terjemahkan gestur BISINDO ke teks & suara secara real-time, atau ubah teks Bahasa Indonesia menjadi animasi isyarat dua arah."
    background="dotgrid-static"
    titleEffect="decrypted"
    shinyEyebrow={true}
  >
    {#snippet actions()}
      <div class="tabs" role="tablist" aria-label="Sumber Input">
        <button class="tab-btn" class:active={inputMode === 'webcam'} onclick={() => (inputMode = 'webcam')}>Kamera</button>
        <button class="tab-btn" class:active={inputMode === 'upload'} onclick={() => fileInputEl?.click()}>Unggah Foto</button>
        <button class="tab-btn" class:active={inputMode === 'simulator'} onclick={() => runSimulator()}>Simulasi Data</button>
        <button
          class="tab-btn"
          class:active={inputMode === 'text2sign'}
          onclick={() => { stopWebcam(); inputMode = 'text2sign'; }}
        >
          Teks → Isyarat
        </button>
      </div>
    {/snippet}
  </PageHeader>

  <input bind:this={fileInputEl} type="file" accept="image/jpeg,image/png,image/webp" hidden onchange={handleFileUpload} />

  <!-- ==================== BALANCED 2-COLUMN WORKSPACE ==================== -->
  <section class="studio-grid rail-band">
    <!-- Left Column: Optical Camera Stage OR Two-Way Text → Sign Player -->
    <div class="left-stack">
      <ObsidianCard mode="static" prism={cameraActive || inputMode === 'text2sign'} padding="20px 22px" className="stage-card">
        {#if inputMode === 'text2sign'}
          <div class="stage-col-inner">
            <div class="stage-bar">
              <div class="stage-status">
                <span class="dot live"></span>
                <span class="mono">Mode Dua Arah · Teks → Animasi Medoid 128-D</span>
              </div>
              <button class="btn btn-sm" onclick={() => (inputMode = 'webcam')}>
                <Icon name="camera" size={13} />
                <span>Kembali ke Kamera</span>
              </button>
            </div>
            <TextToSignPlayer />
          </div>
        {:else}
          <div class="stage-col-inner">
            <!-- Stage Header & Action Buttons -->
            <div class="stage-bar">
              <div class="stage-status">
                <span class="dot" class:live={cameraActive}></span>
                <span class="mono">
                  {cameraActive
                    ? `Kamera Aktif · ${hudHands} tangan`
                    : inputMode === 'simulator' && simTruth
                      ? simTruth
                      : 'Siap menerima input'}
                </span>
              </div>
              <div class="stage-bar-actions">
                {#if cameraActive}
                  <button class="btn btn-danger btn-sm" onclick={stopWebcam}>
                    <Icon name="stop" size={12} />
                    <span>Matikan</span>
                  </button>
                {:else}
                  <button class="btn btn-ink btn-sm" onclick={startWebcam}>
                    <Icon name="camera" size={13} />
                    <span>Aktifkan Kamera</span>
                  </button>
                {/if}
                <button class="btn btn-sm" onclick={() => runSimulator()}>
                  <Icon name="shuffle" size={13} />
                  <span>Uji Acak</span>
                </button>
                <button
                  type="button"
                  class="btn btn-ghost btn-sm"
                  onclick={openRecorderFromStudio}
                  title="Rekam burst 10 sampel dengan subject_id untuk LOSO CV"
                >
                  <Icon name="database" size={13} />
                  <span>Rekam LOSO</span>
                </button>
              </div>
            </div>

            <!-- Visual XAI Overlay + Ghost Pose Switch Bar -->
            <div class="overlay-bar">
              <div class="overlay-left">
                <button
                  type="button"
                  class="pill-switch"
                  class:on={showXaiOverlay}
                  onclick={() => (showXaiOverlay = !showXaiOverlay)}
                  title="Warnai rantai jari berdasarkan skor XAI (Hijau/Kuning/Merah)"
                >
                  <span class="sw-dot" class:on={showXaiOverlay}></span>
                  <span>Overlay XAI</span>
                </button>

                <button
                  type="button"
                  class="pill-switch"
                  class:on={showGhostPose}
                  onclick={() => (showGhostPose = !showGhostPose)}
                  title="Tampilkan kerangka centroid huruf target di atas kamera"
                >
                  <span class="sw-dot cyan" class:on={showGhostPose}></span>
                  <span>Ghost Pose</span>
                </button>

                {#if showGhostPose}
                  <div class="ghost-picker">
                    <span class="mono" style="font-size:10.5px;color:var(--ink-muted);">Target:</span>
                    <select
                      bind:value={ghostLetter}
                      class="ghost-select mono"
                      aria-label="Pilih huruf Ghost Pose"
                    >
                      {#each classes as c}
                        <option value={c}>Huruf {c}</option>
                      {/each}
                    </select>
                  </div>
                {/if}
              </div>

              {#if showXaiOverlay}
                <div class="xai-legend" aria-label="Legenda warna XAI">
                  <span><i class="xl-dot ok"></i>Optimal</span>
                  <span><i class="xl-dot warn"></i>Perbaiki</span>
                  <span><i class="xl-dot err"></i>Meleset</span>
                </div>
              {/if}
            </div>

            <!-- Camera / Visual Viewport -->
            <div class="viewport">
              <video bind:this={videoEl} playsinline muted></video>
              <canvas bind:this={canvasEl} width="960" height="600"></canvas>

              <!-- Single Calm Debounced Framing / Lighting / OOD Status Pill -->
              {#if cameraActive && framingWarning}
                <div class="stage-pill-warn" transition:fade={{ duration: 150 }}>
                  <Icon name="alert" size={13} />
                  <span>{framingWarning.message}</span>
                </div>
              {:else if cameraActive && pred?.ood_detail?.is_ood}
                <div class="stage-pill-err" transition:fade={{ duration: 150 }}>
                  <Icon name="alert" size={13} />
                  <span>{pred.ood_detail.message_id}</span>
                </div>
              {/if}

              {#if !hasVisual}
                <div class="empty-stage">
                  <span class="hand-note empty-hint">arahkan telapak tangan ke frame</span>
                  <h2>Arahkan tangan ke kamera</h2>
                  <p class="empty-steps">1. Kamera / Foto &nbsp;→&nbsp; 2. Tahan {holdSecondsLabel} &nbsp;→&nbsp; 3. Ucapkan suara</p>
                  <div class="empty-btns">
                    <Magnet padding={44} strength={5.5}>
                      <button class="pill-cta" onclick={startWebcam}>
                        <span class="pill-cta-badge">
                          <Icon name="camera" size={12} />
                        </span>
                        <span>Aktifkan Kamera</span>
                        <Icon name="chevron-right" size={14} />
                      </button>
                    </Magnet>
                    <button class="btn-stage" onclick={() => fileInputEl?.click()}>Unggah Foto</button>
                    <button class="btn-stage" onclick={() => runSimulator()}>Coba Tanpa Kamera</button>
                  </div>
                </div>
              {/if}
            </div>

            {#if inputMode === 'simulator'}
              <div class="sim-strip" transition:slide={{ duration: 160 }}>
                <span class="label-xs">Pilih huruf dari {totalSamples} sampel nyata dataset:</span>
                <div class="sim-letters">
                  {#each classes as c}
                    <button class="btn btn-sm mono" onclick={() => runSimulator(c)}>{c}</button>
                  {/each}
                </div>
              </div>
            {/if}

            <!-- Custom Obsidian Pill Toggle Switches + Unified Time/Window Controls -->
            <div class="stage-foot">
              <div class="check-row">
                <button
                  type="button"
                  role="switch"
                  aria-checked={autoCommit}
                  class="obs-toggle-wrap"
                  onclick={() => (autoCommit = !autoCommit)}
                >
                  <span class="obs-switch" class:on={autoCommit}>
                    <span class="obs-thumb"></span>
                  </span>
                  <span>Hold-to-Commit</span>
                </button>

                {#if autoCommit}
                  <div class="mini-seg" role="group" aria-label="Durasi tahan kunci huruf">
                    {#each HOLD_PRESETS as ms}
                      <button
                        type="button"
                        class="mini-seg-btn mono"
                        class:active={holdDurationMs === ms}
                        onclick={() => (holdDurationMs = ms)}
                      >
                        {(ms / 1000).toFixed(1)}s
                      </button>
                    {/each}
                  </div>
                {/if}

                <div class="mini-seg" title="Jendela sliding-window majority vote (abaikan frame OOD)">
                  <span class="mono" style="font-size:10px;color:var(--ink-muted);padding:0 6px;">Window {windowSize}f</span>
                  {#each WINDOW_PRESETS as w}
                    <button
                      type="button"
                      class="mini-seg-btn mono"
                      class:active={windowSize === w}
                      onclick={() => (windowSize = w)}
                    >
                      {w}f
                    </button>
                  {/each}
                </div>

                <button
                  type="button"
                  role="switch"
                  aria-checked={mirrorView}
                  class="obs-toggle-wrap"
                  onclick={() => (mirrorView = !mirrorView)}
                  title="Membalik tampilan horizontal kamera depan agar terasa seperti bercermin (berguna juga untuk penyesuaian orientasi tangan kiri/kanan)"
                >
                  <span class="obs-switch" class:on={mirrorView}>
                    <span class="obs-thumb"></span>
                  </span>
                  <span>Cermin</span>
                </button>
              </div>
            </div>

            <!-- Discreet Monospace Telemetry & Session Export Bar -->
            <div class="telemetry-bar">
              <div class="telemetry-readout mono">
                <span>MediaPipe: <strong>{hudMpMs}ms</strong></span>
                <span class="sep">·</span>
                <span>API: <strong>{hudApiMs}ms</strong></span>
                <span class="sep">·</span>
                <span><strong>{hudFps} FPS</strong></span>
                {#if handConfidence !== null}
                  <span class="sep">·</span>
                  <span>Deteksi: <strong>{Math.round(handConfidence * 100)}%</strong></span>
                {/if}
              </div>
              <div class="telemetry-actions">
                <button type="button" class="btn btn-ghost btn-sm" onclick={exportSessionJson}>
                  <Icon name="download" size={12} />
                  <span>Ekspor Sesi</span>
                </button>
              </div>
            </div>
          </div>
        {/if}
      </ObsidianCard>
    </div>

    <!-- Right Column: Prediction + Word Builder + Docked Live PCA 2D Radar (Balanced 2-Column Height) -->
    <div class="comm-col">
      <!-- Live Prediction Analytics Card -->
      <ObsidianCard mode="interactive" padding="20px 22px">
        <div class="reading-head">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="label-xs">Terdeteksi</span>
            {#if pred && isPredAmbiguous}
              <StatusBadge tone="warn">Pose Ambigu · Δ{(pred.margin * 100).toFixed(0)}%</StatusBadge>
            {/if}
          </div>

          <div style="display:flex;align-items:center;gap:6px;">
            {#if pred}
              <StatusBadge tone={!isPredOod ? 'ok' : 'err'} pulse={cameraActive}>
                {pred.confidence.toFixed(1)}% yakin
              </StatusBadge>
            {:else}
              <StatusBadge tone="neutral">Menunggu</StatusBadge>
            {/if}
          </div>
        </div>

        <!-- Live Letter Badge Wrapped in Circular Hold-to-Commit SVG Ring -->
        <div class="reading-hero">
          <div class="letter-ring-wrap" title={autoCommit ? `Tahan ${holdSecondsLabel} untuk kunci huruf` : 'Auto-commit nonaktif'}>
            <svg class="commit-svg" width="90" height="90" viewBox="0 0 90 90" aria-hidden="true">
              <circle
                cx="45"
                cy="45"
                r={RING_R}
                fill="none"
                stroke="var(--line)"
                stroke-width="3"
              />
              <circle
                cx="45"
                cy="45"
                r={RING_R}
                fill="none"
                stroke={isPredOod ? '#EF4444' : isPredAmbiguous ? '#F59E0B' : '#10B981'}
                stroke-width="3.2"
                stroke-linecap="round"
                stroke-dasharray={RING_CIRC.toFixed(2)}
                stroke-dashoffset={(RING_CIRC * (1 - (holdActive ? holdRatio : 0))).toFixed(2)}
                transform="rotate(-90 45 45)"
                class="commit-arc"
              />
            </svg>
            <div class="reading-letter-ring">
              {#if displayLetter !== '—'}
                <DecryptedText text={displayLetter} speed={26} />
              {:else}
                —
              {/if}
            </div>
            {#if holdActive}
              <span class="hold-pct-badge mono">{Math.round(holdRatio * 100)}%</span>
            {/if}
          </div>

          <div class="reading-info">
            {#if pred}
              <p class="reading-msg" class:ood-msg={isPredOod}>
                {pred.ood_detail?.message_id ||
                  (pred.hand_valid
                    ? `Gestur valid (${pred.detected_hands} tangan). Siap dirangkai.`
                    : `Huruf ${pred.prediction} butuh ${pred.expected_hands} tangan.`)}
              </p>

              {#if pred.top3?.length}
                <div class="top3-list">
                  {#each pred.top3 as item, idx}
                    <div class="top3-row">
                      <span class="mono top3-lbl" class:top={idx === 0}>{item.label}</span>
                      <div class="top3-track">
                        <div
                          class="top3-fill"
                          class:primary={idx === 0 && !isPredAmbiguous && !isPredOod}
                          class:warn={idx === 0 && isPredAmbiguous}
                          class:err={idx === 0 && isPredOod}
                          style="width:{Math.max(3, Math.round(item.probability * 100))}%"
                        ></div>
                      </div>
                      <span class="mono top3-val">{(item.probability * 100).toFixed(1)}%</span>
                    </div>
                  {/each}
                </div>
              {/if}

              <div class="reading-actions">
                <button
                  class="btn btn-ink btn-sm"
                  onclick={() => {
                    appendChar(displayLetter !== '—' ? displayLetter : pred.prediction);
                    playChime(700, 0.08);
                  }}
                >
                  + Tambah "{displayLetter !== '—' ? displayLetter : pred.prediction}"
                </button>
                <button
                  type="button"
                  class="btn btn-ghost btn-sm"
                  class:active-hitl={correctionOpen}
                  onclick={() => (correctionOpen = !correctionOpen)}
                >
                  <Icon name="flag" size={12} />
                  <span>Salah tebak?</span>
                </button>
                <button
                  class="btn btn-ghost btn-sm"
                  onclick={() => app.navigate('academy', { mode: 'practice', letter: pred.prediction })}
                >
                  Latih {pred.prediction} →
                </button>
              </div>
            {:else}
              <p class="reading-msg muted">
                Mulai kamera, unggah foto, klik <strong>Uji Acak</strong>, atau gunakan mode <strong>Teks → Isyarat</strong> untuk komunikasi dua arah.
              </p>
            {/if}
          </div>
        </div>

        {#if correctionOpen && pred}
          <div class="hitl-popover" transition:slide={{ duration: 150 }}>
            <div class="hitl-head">
              <span class="label-xs">Pilih huruf sebenarnya (simpan ke Active Learning 128-D):</span>
              <button type="button" class="hitl-close" onclick={() => (correctionOpen = false)} aria-label="Tutup">
                <Icon name="x" size={13} />
              </button>
            </div>
            <div class="hitl-grid">
              {#each classes as c}
                <button
                  type="button"
                  class="hitl-letter-btn mono"
                  class:predicted={c === pred.prediction}
                  onclick={() => submitCorrection(c)}
                >
                  {c}
                </button>
              {/each}
            </div>
          </div>
        {/if}

        {#if pred?.consensus}
          <div class="consensus-strip">
            <div class="cs-votes">
              <span class="cs-pill">
                <span class="cs-m">KNN</span>
                <strong class="cs-l">{pred.consensus.knn?.label ?? pred.models.KNN.label}</strong>
                <span class="mono cs-c">{(pred.consensus.knn?.confidence ?? pred.models.KNN.confidence).toFixed(0)}%</span>
              </span>
              <span class="cs-pill">
                <span class="cs-m">SVM</span>
                <strong class="cs-l">{pred.consensus.svm?.label ?? pred.models.SVM.label}</strong>
                <span class="mono cs-c">{(pred.consensus.svm?.confidence ?? pred.models.SVM.confidence).toFixed(0)}%</span>
              </span>
              <span class="cs-pill">
                <span class="cs-m">RF</span>
                <strong class="cs-l">{pred.consensus.rf?.label ?? pred.models.RF.label}</strong>
                <span class="mono cs-c">{(pred.consensus.rf?.confidence ?? pred.models.RF.confidence).toFixed(0)}%</span>
              </span>
            </div>

            <span class="tag {pred.consensus.unanimous ? 'tag-ok' : 'tag-warn'}" style="font-size:10.5px;">
              {pred.consensus.unanimous ? 'Konsensus Bulat' : pred.consensus.status === 'MAJORITY' ? 'Mayoritas 2/3' : 'Terbelah'}
            </span>
          </div>
        {/if}

        {#if pred?.xai}
          <div class="xai-inline-card">
            <div class="xai-inline-head">
              <span class="xai-chip"><span style="color:#38BDF8;">✳</span> XAI Coach</span>
              <span class="mono" style="font-size:11px;color:var(--ink-muted);">
                Ref: {pred.xai.reference_label} · {pred.inference_ms ?? pred.latency_ms} ms
              </span>
            </div>
            <p class="xai-inline-text">
              <mark class="amber-mark">Huruf {pred.xai.reference_label}</mark> — {pred.xai.coaching_tip}
            </p>
            {#if pred.xai.fingers?.length}
              <div class="finger-chips">
                {#each pred.xai.fingers as f}
                  <span class="f-chip {f.status}" title={f.tip}>
                    <i class="f-dot"></i>
                    <span>{f.label}</span>
                    <span class="mono">{Math.round(f.score)}%</span>
                  </span>
                {/each}
              </div>
            {/if}
          </div>
        {/if}
      </ObsidianCard>

      <!-- Pengeja Kata + Levenshtein Smart Suggestions + Full-Screen Layar Lawan Bicara -->
      <ObsidianCard mode="interactive" padding="20px 22px">
        <div class="composer-inner">
          <div class="composer-head">
            <span class="label-xs">Pengeja Kata &amp; Koreksi Cerdas</span>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button
                type="button"
                class="btn btn-ghost btn-sm"
                onclick={() => (fullscreenOpen = true)}
                title="Buka mode Layar Lawan Bicara kontras tinggi"
              >
                <Icon name="maximize" size={12} />
                <span>Layar Penuh</span>
              </button>
              <ClickSpark sparkColor="#10B981" sparkRadius={16}>
                <PillButton variant="secondary" size="sm" disabled={!spelledText.trim()} onclick={copyText}>
                  <Icon name="copy" size={12} />
                  <span>Salin</span>
                </PillButton>
              </ClickSpark>
              <Magnet padding={28} strength={6.5}>
                <PillButton variant="primary" size="sm" onclick={() => speakAndRecord(spelledText)}>
                  <Icon name="volume" size={13} />
                  <span>Ucapkan</span>
                </PillButton>
              </Magnet>
            </div>
          </div>

          <div class="word-tray">
            {#if spelledChars.length === 0}
              <span class="tray-placeholder">Rangkai huruf menjadi kata (mis. BAIK, ADIK, BACA, HADIAH)...</span>
            {:else}
              {#each spelledChars as ch}
                {#if ch === ' '}
                  <span class="keycap space" title="Spasi"></span>
                {:else}
                  <span class="keycap">{ch}</span>
                {/if}
              {/each}
            {/if}
          </div>

          <div class="suggest-row">
            <span class="label-xs">Saran:</span>
            {#if smartSuggestions.length === 0}
              <span style="font-size:12px;color:var(--ink-muted);">Tidak ada kata dekat di kamus</span>
            {:else}
              {#each smartSuggestions as item}
                <button
                  type="button"
                  class="suggest-chip"
                  class:fuzzy={item.matchType === 'fuzzy'}
                  class:exact={item.matchType === 'exact'}
                  title={item.matchType === 'fuzzy'
                    ? `Koreksi typo otomatis (edit distance ${item.distance}) → "${item.word}"`
                    : `Lengkapi & ucapkan "${item.word}"`}
                  onclick={() => applySuggestion(item.word)}
                >
                  {#if item.matchType === 'fuzzy'}<span class="fuzzy-mark">≈</span>{/if}
                  <span>{item.word}</span>
                </button>
              {/each}
            {/if}
          </div>

          {#if speechHistory.length > 0}
            <div class="speech-history-row">
              <span class="label-xs">Riwayat Suara:</span>
              {#each speechHistory as phrase}
                <button
                  type="button"
                  class="history-pill"
                  title={`Putar ulang "${phrase}"`}
                  onclick={() => speakAndRecord(phrase)}
                >
                  <Icon name="volume" size={11} />
                  <span>{phrase}</span>
                </button>
              {/each}
            </div>
          {/if}

          <div class="composer-foot">
            <div style="display:flex;gap:4px;">
              <button class="btn btn-ghost btn-sm" onclick={() => appendChar(' ')}>Spasi</button>
              <button class="btn btn-ghost btn-sm" onclick={() => (spelledChars = spelledChars.slice(0, -1))}>Hapus</button>
              <button class="btn btn-ghost btn-sm" onclick={() => (spelledChars = [])}>Bersihkan</button>
            </div>
            <span class="mono" style="font-size:11px;color:var(--ink-muted);">Enter = tambah · Backspace = hapus</span>
          </div>
        </div>
      </ObsidianCard>

      <!-- Active Learning Queue Bar (right column, clean compact bar when >= 1 sample corrected) -->
      {#if app.activeLearningSamples.length > 0}
        <div class="hitl-queue-card" transition:slide={{ duration: 150 }}>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="tag tag-accent tabular">{app.activeLearningSamples.length} koreksi Active Learning</span>
            <span style="font-size:11.5px;color:var(--ink-muted);">Format landmarks.csv</span>
          </div>
          <div style="display:flex;gap:6px;">
            <button type="button" class="btn btn-ink btn-sm" onclick={exportCorrectedSamplesCsv}>
              <Icon name="download" size={12} />
              <span>Ekspor CSV</span>
            </button>
            <button type="button" class="btn btn-ghost btn-sm" onclick={() => app.clearCorrectedSamples()}>
              Reset
            </button>
          </div>
        </div>
      {/if}

      <!-- Docked Mini Live PCA 2D Radar (Right Column for Balanced 2-Column Alignment) -->
      <LivePcaRadar
        pcaPoint={pred?.pca_point || app.pcaQuery}
        prediction={pred?.prediction || app.pcaQuery?.label || null}
        isOod={isPredOod}
        oodMessage={pred?.ood_detail?.message_id || ''}
        bind:collapsed={radarCollapsed}
      />
    </div>
  </section>

  <!-- ==================== COLLAPSIBLE AI INSPECTOR ==================== -->
  <section class="inspector-band rail-band" use:reveal={{ delay: 60 }}>
    <button class="inspector-toggle" onclick={() => (showInspector = !showInspector)} aria-expanded={showInspector}>
      <div style="display:flex;align-items:center;gap:10px;">
        <Icon name="sliders" size={14} />
        <span class="inspector-toggle-title">Inspektor Model AI</span>
        <span class="mono" style="font-size:11.5px;color:var(--ink-muted);">
          {#if pred}
            {pred.active_model} · {pred.consensus.text} · {pred.inference_ms ?? pred.latency_ms} ms
          {:else}
            Konsensus 4 Model, Top-5 Kandidat &amp; Anatomi Jari XAI
          {/if}
        </span>
      </div>
      <span class="mono" style="font-size:12px;color:var(--ink-secondary);">
        {showInspector ? 'Sembunyikan −' : 'Tampilkan +'}
      </span>
    </button>

    {#if showInspector}
      <div class="inspector-body" transition:slide={{ duration: 180 }}>
        <div class="inspector-bar">
          <div class="tabs">
            <button class="tab-btn" class:active={inspectorTab === 'consensus'} onclick={() => (inspectorTab = 'consensus')}>Konsensus 4 Model</button>
            <button class="tab-btn" class:active={inspectorTab === 'top5'} onclick={() => (inspectorTab = 'top5')}>Top-5 Kandidat</button>
            <button class="tab-btn" class:active={inspectorTab === 'xai'} onclick={() => (inspectorTab = 'xai')}>Anatomi Jari (XAI)</button>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            {#if pred}
              <span class="tag {!isPredOod ? 'tag-ok' : 'tag-err'}">
                OOD: {pred.ood_detail?.reason_code || pred.ood.status} ({pred.ood_detail?.distance_ratio ?? 0}× P95)
              </span>
            {/if}
            <button class="btn btn-sm" onclick={exportLogCsv}>
              <Icon name="download" size={12} />
              <span>Ekspor Log CSV</span>
            </button>
          </div>
        </div>

        {#if !pred}
          <p style="font-size:13px;color:var(--ink-muted);padding:12px 0;">
            Jalankan deteksi kamera, unggah foto, atau klik <strong>Uji Acak</strong> untuk memeriksa rincian 4 model dan anatomi jari.
          </p>
        {:else if inspectorTab === 'consensus'}
          <div class="consensus-grid">
            {#each ['ENSEMBLE', 'RF', 'SVM', 'KNN'] as mKey}
              {@const info = pred.models[mKey]}
              <div class="c-cell" class:active={mKey === pred.active_model}>
                <div class="label-xs">{mKey}</div>
                <div class="c-letter">{info.label}</div>
                <div class="mono" style="font-size:11.5px;color:var(--ink-secondary);">{info.confidence.toFixed(1)}%</div>
              </div>
            {/each}
          </div>
        {:else if inspectorTab === 'top5'}
          <div class="meter-list" style="max-width:640px;">
            {#each pred.top5 as item, idx}
              <div>
                <div class="meter-head mono">
                  <span>0{idx + 1} &nbsp; Huruf {item.label}</span>
                  <span>{item.score.toFixed(1)}% <span style="color:var(--ink-muted);">(d={item.distance})</span></span>
                </div>
                <div class="meter-track">
                  <div class="meter-fill {idx === 0 ? 'accent' : 'muted'}" style="width:{Math.max(3, item.score)}%"></div>
                </div>
              </div>
            {/each}
          </div>
        {:else}
          <div class="xai-split">
            <div class="meter-list">
              {#each pred.xai.regions as r}
                {@const cls = r.match_pct >= 72 ? 'ok' : r.match_pct >= 48 ? 'warn' : 'err'}
                <div>
                  <div class="meter-head">
                    <span>{r.region}</span>
                    <span class="mono">{r.match_pct.toFixed(1)}%</span>
                  </div>
                  <div class="meter-track">
                    <div class="meter-fill {cls}" style="width:{Math.max(4, r.match_pct)}%"></div>
                  </div>
                </div>
              {/each}
            </div>
            <div class="callout">
              <strong>Saran Koreksi Jari (Ref: {pred.xai.reference_label}):</strong><br />
              {pred.xai.coaching_tip}
            </div>
          </div>
        {/if}
      </div>
    {/if}
  </section>

  <!-- Full-Screen "Layar Lawan Bicara" Communication Overlay -->
  <FullscreenSpeechModal
    bind:open={fullscreenOpen}
    text={spelledText}
    onSpeak={() => speakAndRecord(spelledText)}
    onSpace={() => appendChar(' ')}
    onBackspace={() => (spelledChars = spelledChars.slice(0, -1))}
    onClear={() => (spelledChars = [])}
  />
</div>

<style>
  .translator-root {
    position: relative;
    isolation: isolate;
    overflow-x: clip;
  }

  .studio-grid {
    display: grid;
    grid-template-columns: 1.24fr 0.96fr;
    gap: 20px;
    align-items: start;
  }

  .left-stack {
    display: flex;
    flex-direction: column;
    gap: 16px;
    min-width: 0;
  }

  .stage-col-inner {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .stage-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }

  .stage-status {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--ink-muted);
  }

  .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--neutral-bar);
  }

  .dot.live { background: var(--ok); }

  .stage-bar-actions {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  /* Overlay Switch Bar */
  .overlay-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    padding: 8px 12px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .overlay-left {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
  }

  .pill-switch {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 28px;
    padding: 0 11px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-size: 11.5px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color 150ms var(--ease), color 150ms var(--ease);
  }

  .pill-switch.on {
    border-color: var(--line-strong);
    color: var(--ink);
  }

  .sw-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--neutral-bar);
  }

  .sw-dot.on { background: var(--ok); }
  .sw-dot.cyan.on { background: #38BDF8; }

  .ghost-picker {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }

  .ghost-select {
    height: 28px;
    padding: 0 8px;
    border-radius: var(--radius-pill);
    border: 1px solid rgba(56, 189, 248, 0.35);
    background: var(--bg-surface);
    color: var(--ink);
    font-size: 11.5px;
    cursor: pointer;
  }

  .xai-legend {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    font-size: 11px;
    color: var(--ink-muted);
  }

  .xai-legend span {
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }

  .xl-dot {
    width: 6.5px;
    height: 6.5px;
    border-radius: 50%;
    display: inline-block;
  }
  .xl-dot.ok { background: #10B981; }
  .xl-dot.warn { background: #F59E0B; }
  .xl-dot.err { background: #EF4444; }

  .viewport {
    position: relative;
    width: 100%;
    aspect-ratio: 16 / 10;
    background: var(--bg-stage);
    border: 1px solid var(--line);
    border-radius: 12px;
    overflow: hidden;
    display: grid;
    place-items: center;
  }

  .viewport video {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: none;
  }

  .viewport canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
  }

  .stage-pill-warn,
  .stage-pill-err {
    position: absolute;
    bottom: 12px;
    left: 12px;
    right: 12px;
    z-index: 6;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 13px;
    border-radius: var(--radius-pill);
    font-size: 12px;
    font-weight: 500;
    width: fit-content;
    max-width: calc(100% - 24px);
    background: rgba(9, 9, 11, 0.88);
    backdrop-filter: blur(6px);
  }

  .stage-pill-warn {
    border: 1px solid rgba(245, 158, 11, 0.45);
    color: #FBBF24;
  }

  .stage-pill-err {
    border: 1px solid rgba(239, 68, 68, 0.5);
    color: #FCA5A5;
  }

  .empty-stage {
    position: relative;
    z-index: 3;
    text-align: center;
    padding: 28px;
    max-width: 460px;
  }

  .empty-hint {
    display: inline-block;
    font-size: 18px;
    color: var(--ink-muted);
    margin-bottom: 6px;
  }

  .empty-stage h2 {
    font-family: var(--font-display);
    font-size: 26px;
    font-weight: 700;
    letter-spacing: -0.03em;
    color: #FAFAFA;
    margin-bottom: 8px;
  }

  .empty-steps {
    font-family: var(--font-mono);
    font-size: 11.5px;
    color: rgba(244, 244, 245, 0.56);
    margin-bottom: 22px;
  }

  .empty-btns {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    gap: 8px;
  }

  .btn-stage {
    height: 40px;
    padding: 0 16px;
    border-radius: var(--radius-pill);
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(255, 255, 255, 0.04);
    color: #E4E4E7;
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
    transition: background var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
  }

  .btn-stage:hover {
    background: rgba(255, 255, 255, 0.09);
    border-color: rgba(255, 255, 255, 0.3);
  }

  .sim-strip {
    padding: 12px 14px;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    border-radius: 12px;
  }

  .sim-letters {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 8px;
  }

  /* Custom Obsidian Pill Toggle Switches */
  .stage-foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }

  .check-row {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }

  .obs-toggle-wrap {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 0;
    border: none;
    background: transparent;
    color: var(--ink-secondary);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: color 150ms ease;
  }

  .obs-toggle-wrap:hover {
    color: var(--ink);
  }

  .obs-switch {
    position: relative;
    width: 34px;
    height: 20px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line-strong);
    display: inline-flex;
    align-items: center;
    padding: 2px;
    transition: background 180ms var(--ease), border-color 180ms var(--ease);
  }

  .obs-switch.on {
    background: #10B981;
    border-color: #10B981;
  }

  .obs-thumb {
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: #FAFAFA;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
    transform: translateX(0);
    transition: transform 220ms cubic-bezier(0.22, 1.25, 0.36, 1);
  }

  .obs-switch.on .obs-thumb {
    transform: translateX(14px);
  }

  .mini-seg {
    display: inline-flex;
    align-items: center;
    gap: 2px;
    padding: 2px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .mini-seg-btn {
    height: 22px;
    padding: 0 7px;
    border: none;
    border-radius: var(--radius-pill);
    background: transparent;
    color: var(--ink-muted);
    font-size: 10.5px;
    cursor: pointer;
    transition: background 140ms ease, color 140ms ease;
  }

  .mini-seg-btn.active {
    background: var(--action-bg);
    color: var(--action-ink);
    font-weight: 600;
  }

  /* Telemetry Bar */
  .telemetry-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    padding-top: 10px;
    border-top: 1px solid var(--line-subtle);
  }

  .telemetry-readout {
    display: inline-flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    font-size: 11px;
    color: var(--ink-muted);
  }

  .telemetry-readout strong {
    color: var(--ink-secondary);
    font-weight: 600;
  }

  .telemetry-readout .sep {
    opacity: 0.45;
  }

  /* Right Column */
  .comm-col {
    display: flex;
    flex-direction: column;
    gap: 16px;
    min-width: 0;
  }

  .reading-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 14px;
  }

  .reading-hero {
    display: grid;
    grid-template-columns: 94px minmax(0, 1fr);
    align-items: center;
    gap: 18px;
  }

  .letter-ring-wrap {
    position: relative;
    width: 90px;
    height: 90px;
    display: grid;
    place-items: center;
    flex-shrink: 0;
  }

  .commit-svg {
    position: absolute;
    inset: 0;
  }

  .commit-arc {
    transition: stroke-dashoffset 110ms linear, stroke 180ms ease;
  }

  .reading-letter-ring {
    position: relative;
    font-family: var(--font-display);
    font-size: 46px;
    font-weight: 800;
    line-height: 1;
    letter-spacing: -0.04em;
    color: var(--ink);
  }

  .hold-pct-badge {
    position: absolute;
    bottom: -6px;
    padding: 1px 6px;
    border-radius: var(--radius-pill);
    background: var(--bg-surface);
    border: 1px solid var(--ok-border);
    color: var(--ok);
    font-size: 9.5px;
    font-weight: 600;
  }

  .reading-msg {
    font-size: 12.5px;
    line-height: 1.5;
    color: var(--ink-secondary);
    margin-bottom: 10px;
  }

  .reading-msg.ood-msg {
    color: var(--err);
    font-weight: 500;
  }

  .reading-msg.muted { margin-bottom: 0; color: var(--ink-muted); }

  .top3-list {
    display: flex;
    flex-direction: column;
    gap: 5px;
    margin-bottom: 12px;
  }

  .top3-row {
    display: grid;
    grid-template-columns: 18px 1fr 44px;
    align-items: center;
    gap: 8px;
  }

  .top3-lbl {
    font-size: 11px;
    color: var(--ink-muted);
    font-weight: 600;
  }

  .top3-lbl.top { color: var(--ink); }

  .top3-track {
    height: 5px;
    border-radius: var(--radius-pill);
    background: var(--track-bg);
    overflow: hidden;
  }

  .top3-fill {
    height: 100%;
    border-radius: var(--radius-pill);
    background: var(--neutral-bar);
    transition: width 240ms var(--ease);
  }

  .top3-fill.primary { background: var(--ok); }
  .top3-fill.warn { background: var(--warn); }
  .top3-fill.err { background: var(--err); }

  .top3-val {
    font-size: 11px;
    color: var(--ink-secondary);
    text-align: right;
  }

  .reading-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .active-hitl {
    border-color: var(--accent-border) !important;
    color: var(--accent-text) !important;
  }

  .hitl-popover {
    margin-top: 12px;
    padding: 12px 14px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--accent-border);
  }

  .hitl-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 10px;
  }

  .hitl-close {
    background: transparent;
    border: none;
    color: var(--ink-muted);
    cursor: pointer;
    padding: 2px;
  }

  .hitl-grid {
    display: grid;
    grid-template-columns: repeat(11, minmax(0, 1fr));
    gap: 5px;
  }

  .hitl-letter-btn {
    height: 30px;
    border-radius: 7px;
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: border-color 140ms ease, background 140ms ease, transform 120ms ease;
  }

  .hitl-letter-btn:hover {
    border-color: var(--accent);
    background: var(--accent-soft);
    color: var(--accent-text);
    transform: translateY(-1px);
  }

  .hitl-letter-btn.predicted { opacity: 0.45; }

  .hitl-queue-card {
    padding: 12px 16px;
    border-radius: var(--radius-card);
    background: var(--bg-surface);
    border: 1px solid var(--accent-border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }

  .consensus-strip {
    margin-top: 14px;
    padding: 9px 12px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }

  .cs-votes {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
  }

  .cs-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 8px;
    border-radius: 6px;
    background: var(--bg-surface);
    border: 1px solid var(--line-subtle);
    font-size: 11px;
  }

  .cs-m { color: var(--ink-muted); font-weight: 500; }
  .cs-l { font-family: var(--font-display); color: var(--ink); font-weight: 700; }
  .cs-c { color: var(--ink-secondary); font-size: 10.5px; }

  .xai-inline-card {
    margin-top: 12px;
    padding: 12px 14px;
    border-radius: var(--radius-nested);
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .xai-inline-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 7px;
  }

  .xai-chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 2px 8px;
    border-radius: 6px;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    font-size: 11px;
    font-weight: 600;
    color: var(--ink);
  }

  .xai-inline-text {
    font-size: 12px;
    line-height: 1.5;
    color: var(--ink-secondary);
  }

  .amber-mark {
    background: var(--accent-soft);
    color: var(--accent-text);
    padding: 1px 6px;
    border-radius: 4px;
    font-weight: 600;
  }

  .finger-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-top: 9px;
  }

  .f-chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 2px 8px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-surface);
    font-size: 10.5px;
    color: var(--ink-secondary);
  }

  .f-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    display: inline-block;
  }

  .f-chip.optimal .f-dot { background: #10B981; }
  .f-chip.warning { border-color: var(--warn-border); }
  .f-chip.warning .f-dot { background: #F59E0B; }
  .f-chip.error { border-color: var(--err-border); color: var(--err); }
  .f-chip.error .f-dot { background: #EF4444; }

  /* Word Builder */
  .composer-inner {
    display: flex;
    flex-direction: column;
  }

  .composer-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 12px;
  }

  .word-tray {
    min-height: 54px;
    padding: 10px 13px;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    border-radius: 10px;
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 12px;
  }

  .tray-placeholder {
    font-size: 12.5px;
    color: var(--ink-muted);
  }

  .keycap {
    display: inline-grid;
    place-items: center;
    min-width: 30px;
    height: 32px;
    padding: 0 9px;
    background: var(--bg-surface);
    border: 1px solid var(--line-strong);
    border-radius: var(--radius-nested);
    font-family: var(--font-mono);
    font-size: 14px;
    font-weight: 500;
    color: var(--ink);
  }

  .keycap.space {
    min-width: 16px;
    background: transparent;
    border-style: dashed;
  }

  .suggest-row {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 12px;
  }

  .suggest-chip {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 11px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-family: var(--font-mono);
    font-size: 11px;
    cursor: pointer;
    transition: border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
  }

  .suggest-chip:hover {
    border-color: var(--line-strong);
    color: var(--ink);
  }

  .suggest-chip.fuzzy {
    border-color: var(--accent-border);
    color: var(--accent-text);
  }

  .suggest-chip.exact {
    border-color: var(--ok-border);
    background: var(--ok-bg);
    color: var(--ok);
  }

  .fuzzy-mark { opacity: 0.75; font-weight: 700; }

  .speech-history-row {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 12px;
  }

  .history-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 10px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--ok-border);
    background: var(--ok-bg);
    color: var(--ok);
    font-size: 11.5px;
    font-weight: 500;
    cursor: pointer;
    transition: transform 150ms var(--ease);
  }

  .history-pill:hover { transform: translateY(-1px); }

  .composer-foot {
    padding-top: 10px;
    border-top: 1px solid var(--line-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }

  /* Collapsible AI Inspector */
  .inspector-band { padding-bottom: 36px; }

  .inspector-toggle {
    width: 100%;
    padding: 18px 24px;
    border: 1px solid var(--line);
    border-radius: var(--radius-card);
    background: var(--bg-surface);
    color: var(--ink);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    cursor: pointer;
    box-shadow: var(--shadow-card);
    transition: background var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
  }

  .inspector-toggle[aria-expanded="true"] {
    border-radius: var(--radius-card) var(--radius-card) 0 0;
  }

  .inspector-toggle:hover {
    background: var(--bg-hover);
    border-color: var(--line-strong);
  }

  .inspector-toggle-title { font-size: 13.5px; font-weight: 500; }

  .inspector-body {
    padding: 20px 24px 26px 24px;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    border-top: none;
    border-radius: 0 0 var(--radius-card) var(--radius-card);
    box-shadow: var(--shadow-card);
  }

  .inspector-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    padding-bottom: 14px;
    margin-bottom: 20px;
    border-bottom: 1px solid var(--line-subtle);
  }

  .consensus-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
  }

  .c-cell {
    position: relative;
    padding: 16px 12px;
    text-align: center;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    border-radius: 12px;
  }

  .c-cell.active {
    background: var(--bg-surface);
    border-color: var(--accent-border);
  }

  .c-letter {
    font-family: var(--font-display);
    font-size: 30px;
    font-weight: 700;
    line-height: 1.05;
    letter-spacing: -0.03em;
    margin: 6px 0 4px 0;
    color: var(--ink);
  }

  .c-cell.active .c-letter { color: var(--accent-text); }

  .xai-split {
    display: grid;
    grid-template-columns: 1.2fr 0.8fr;
    gap: 28px;
    align-items: start;
  }

  @media (prefers-reduced-motion: reduce) {
    .obs-thumb { transition: none; }
  }

  @media (max-width: 1080px) {
    .studio-grid { grid-template-columns: 1fr; }
    .xai-split { grid-template-columns: 1fr; }
  }

  @media (max-width: 720px) {
    .inspector-toggle, .inspector-body {
      padding-left: 16px;
      padding-right: 16px;
    }
    .consensus-grid { grid-template-columns: repeat(2, 1fr); }
    .hitl-grid { grid-template-columns: repeat(6, minmax(0, 1fr)); }
    .reading-hero { grid-template-columns: 1fr; justify-items: center; }
    .reading-info { width: 100%; }
  }
</style>
