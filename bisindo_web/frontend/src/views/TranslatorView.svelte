<script>
  import { onDestroy } from 'svelte';
  import { fade, slide } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import { guidePhotos } from '../lib/guidePhotos.svelte.js';
  import { apiPredict, apiTestSample } from '../lib/api.js';
  import {
    ensureMediaPipe,
    detectHandsForVideo,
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
  import TextToSignPlayer from '../components/TextToSignPlayer.svelte';
  import TrendCamStudio from '../components/TrendCamStudio.svelte';
  import LetterPhotoGuide from '../components/LetterPhotoGuide.svelte';
  import Magnet from '../components/Magnet.svelte';
  import DecryptedText from '../components/DecryptedText.svelte';
  import ClickSpark from '../components/ClickSpark.svelte';

  const RING_R = 39;
  const RING_CIRC = 2 * Math.PI * RING_R;
  const HOLD_DURATION_MS = 900;
  const WINDOW_SIZE = 8;
  const FRAMING_DEBOUNCE_MS = 400;

  let inputMode = $state('webcam'); // 'webcam' | 'trendcam' | 'upload' | 'simulator' | 'text2sign'
  let cameraActive = $state(false);
  let hasVisual = $state(false);
  let autoCommit = $state(true);
  let mirrorView = $state(true);
  let facingMode = $state('user'); // 'user' | 'environment'
  let videoDevices = $state([]);
  let selectedDeviceId = $state('');
  let activeCamLabel = $state('');
  let aiReady = $state(false);
  let showXaiOverlay = $state(true);
  let showGhostPose = $state(false);
  let ghostLetter = $state('A');

  let hudHands = $state(0);
  let framingWarning = $state(null);
  let simTruth = $state('');

  let smoothedLetter = $state(null);
  let holdLetter = $state('—');
  let holdRatio = $state(0);
  let holdActive = $state(false);

  let spelledChars = $state([]);
  let pred = $state(null);

  let videoEl = $state(null);
  let canvasEl = $state(null);
  let fileInputEl = $state(null);

  let stream = null;
  let rafId = null;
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
  const xaiRefGuide = $derived.by(() => {
    const lbl = pred?.xai?.reference_label || (showGhostPose ? ghostLetter : null);
    if (!lbl) return null;
    return guides.find((g) => g.label === lbl) || null;
  });
  const spelledText = $derived(spelledChars.join(''));
  const smartSuggestions = $derived(getSmartWordSuggestions(spelledText, wordBank, 6));
  const displayLetter = $derived(smoothedLetter || pred?.prediction || '—');

  const isPredOod = $derived(Boolean(pred && (pred.ood_detail?.is_ood || pred.ood?.status === 'ANOMALY' || !pred.hand_valid)));
  const isPredAmbiguous = $derived(Boolean(pred?.is_ambiguous));

  $effect(() => {
    const act = app.studioAutoAction;
    if (!act) return;
    app.studioAutoAction = null;
    if (act === 'camera') startWebcam();
    else if (act === 'sim') runSimulator();
    else if (act === 'trendcam') {
      stopWebcam();
      inputMode = 'trendcam';
    } else if (act === 'text2sign') {
      stopWebcam();
      inputMode = 'text2sign';
    }
  });

  $effect(() => {
    const model = app.activeModel;
    if (app.lastFeatures && pred && pred.active_model !== model) {
      const targetRef = showGhostPose ? ghostLetter : null;
      apiPredict(app.lastFeatures, app.lastHands, model, targetRef)
        .then((res) => applyPrediction(res, app.lastFeatures, app.lastHands))
        .catch(() => {});
    }
  });

  onDestroy(() => {
    stopWebcam();
  });

  function applyPrediction(res, features, hands) {
    pred = res;
    lastPredSnapshot = res;
    app.recordPrediction(res, features, hands);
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

  async function refreshVideoDevices(activeStream = null) {
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const cams = devices.filter((d) => d.kind === 'videoinput');
      videoDevices = cams;
      const track = activeStream?.getVideoTracks?.()[0];
      if (track) {
        const settings = track.getSettings?.() || {};
        if (settings.deviceId) selectedDeviceId = settings.deviceId;
        activeCamLabel = track.label || '';
      }
    } catch (_) {}
  }

  async function startWebcam(opts = null) {
    stopWebcam();
    inputMode = 'webcam';
    const nextFacing = typeof opts === 'string' ? opts : (opts?.facing || facingMode);
    const nextDeviceId = typeof opts === 'object' && opts && 'deviceId' in opts ? opts.deviceId : selectedDeviceId;
    facingMode = nextFacing;

    try {
      const videoConstraints = nextDeviceId
        ? { deviceId: { exact: nextDeviceId }, width: { ideal: 960 }, height: { ideal: 600 } }
        : { width: { ideal: 960 }, height: { ideal: 600 }, facingMode: { ideal: facingMode } };

      let media;
      try {
        media = await navigator.mediaDevices.getUserMedia({ video: videoConstraints, audio: false });
      } catch (_) {
        // Fallback tanpa constraint ketat jika deviceId / facingMode ditolak driver kamera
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
      refreshVideoDevices(media);

      cameraActive = true;
      app.cameraActive = true;
      hasVisual = true;
      voteWindow = [];
      smoothedLetter = null;
      framingWarning = null;
      pendingFramingCode = null;
      resetHold();

      let landmarker = null;
      aiReady = false;
      ensureMediaPipe('VIDEO', (msg) => app.notify(msg))
        .then((lm) => {
          landmarker = lm;
          aiReady = true;
        })
        .catch((err) => {
          console.error(err);
          app.notify('Gagal memuat MediaPipe. Periksa koneksi internet.');
        });

      const loop = (now) => {
        if (!stream || !canvasEl || !videoEl) return;
        rafId = requestAnimationFrame(loop);

        if (videoEl.srcObject !== stream) {
          videoEl.srcObject = stream;
          videoEl.play().catch(() => {});
        }

        if (videoEl.readyState < 2 || videoEl.videoWidth <= 0 || videoEl.videoHeight <= 0) return;
        const ctx = canvasEl.getContext('2d');
        if (canvasEl.width !== videoEl.videoWidth || canvasEl.height !== videoEl.videoHeight) {
          canvasEl.width = videoEl.videoWidth;
          canvasEl.height = videoEl.videoHeight;
        }

        // Bersihkan canvas transparan — video asli tampil langsung di belakang canvas (100% hardware-native)
        ctx.clearRect(0, 0, canvasEl.width, canvasEl.height);

        const res = landmarker ? detectHandsForVideo(landmarker, videoEl, now) : { landmarks: [], handedness: [] };
        const hands = res.landmarks || [];
        hudHands = hands.length;
        const handConf = getHandDetectionConfidence(res);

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
          updateDebouncedFraming(checkCameraFraming(hands, handConf), now);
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
                applyPrediction(out, feat128, hands.length);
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
          updateDebouncedFraming(null, now);
          resetHold();
        }
      };
      rafId = requestAnimationFrame(loop);
    } catch (err) {
      console.error(err);
      app.notify('Kamera tidak tersedia atau sedang dipakai aplikasi lain.');
    }
  }

  function switchCamera() {
    const next = facingMode === 'user' ? 'environment' : 'user';
    facingMode = next;
    mirrorView = next === 'user';
    selectedDeviceId = '';
    if (cameraActive) {
      startWebcam({ facing: next, deviceId: '' });
    }
  }

  function selectCameraDevice(id) {
    selectedDeviceId = id;
    if (cameraActive) {
      startWebcam({ deviceId: id });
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
    if (videoEl) {
      videoEl.srcObject = null;
    }
    cameraActive = false;
    app.cameraActive = false;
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
      while (voteWindow.length > WINDOW_SIZE) voteWindow.shift();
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
    const minQuorum = Math.ceil(WINDOW_SIZE * 0.5);

    if (voteCount >= Math.min(3, minQuorum)) {
      smoothedLetter = voted;
    }

    if (!autoCommit || oodFrame || out.is_ambiguous || voteCount < minQuorum || now < holdCooldownUntil) {
      resetHold();
      return;
    }

    if (holdLetter !== voted) {
      holdLetter = voted;
      holdStart = now;
    }

    holdActive = true;
    holdRatio = Math.min(1, (now - holdStart) / HOLD_DURATION_MS);

    if (holdRatio >= 1) {
      appendChar(voted);
      playChime(780, 0.09);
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
      const det = await detectImageFile(file, canvasEl);
      hudHands = det.hands;
      if (!det.features) {
        app.notify('Tidak ada tangan terdeteksi pada foto.');
        return;
      }
      const targetRef = showGhostPose ? ghostLetter : null;
      const out = await apiPredict(det.features, det.hands, app.activeModel, targetRef);
      applyPrediction(out, det.features, det.hands);
      smoothedLetter = out.prediction;

      if (canvasEl && det.rawHands?.length && showXaiOverlay) {
        const ctx = canvasEl.getContext('2d');
        drawMediaPipeSkeleton(ctx, canvasEl.width, canvasEl.height, det.rawHands, false, {
          showXai: true,
          xaiFingers: out.xai?.fingers || null,
        });
      }
    } catch (err) {
      console.error(err);
      app.notify('Gagal memproses foto.');
    }
  }

  async function runSimulator(label = null) {
    stopWebcam();
    inputMode = 'simulator';
    hasVisual = true;
    try {
      const targetRef = showGhostPose ? ghostLetter : null;
      const payload = await apiTestSample(app.activeModel, label, targetRef);
      const { sample, result } = payload;
      applyPrediction(result, sample.features, sample.detected_hands);
      smoothedLetter = result.prediction;
      hudHands = sample.detected_hands;
      simTruth = `Sampel #${sample.sample_index} · Asli: ${sample.true_label} (${sample.true_label === result.prediction ? 'Tepat' : 'Meleset'})`;

      if (canvasEl) {
        canvasEl.width = 960;
        canvasEl.height = 600;
        drawSkeletonFrom128(canvasEl, sample.features, {
          subtitle: `SAMPEL #${sample.sample_index}  |  ASLI: ${sample.true_label}  |  PREDIKSI: ${result.prediction}`,
        });
      }
    } catch (err) {
      console.error(err);
      app.notify('Gagal memuat sampel uji.');
    }
  }

  function appendChar(ch) {
    spelledChars = [...spelledChars, ch];
  }

  function applySuggestion(word) {
    const parts = spelledText.split(' ');
    parts[parts.length - 1] = word;
    spelledChars = parts.join(' ').split('');
    playChime(700, 0.06);
    speakIndonesian(word, (m) => app.notify(m));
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

  function handleKeydown(e) {
    if (app.datasetRecorderOpen) return;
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
    title="Penerjemah Isyarat"
    subtitle="Arahkan tangan ke kamera atau unggah foto."
    background="dotgrid-static"
    titleEffect="decrypted"
  >
    {#snippet actions()}
      <div class="tabs" role="tablist" aria-label="Sumber Input">
        <button class="tab-btn" class:active={inputMode === 'webcam'} onclick={() => (inputMode = 'webcam')}>Kamera</button>
        <button
          class="tab-btn"
          class:active={inputMode === 'trendcam'}
          onclick={() => { stopWebcam(); inputMode = 'trendcam'; }}
        >
          Trend Cam
        </button>
        <button class="tab-btn" class:active={inputMode === 'upload'} onclick={() => fileInputEl?.click()}>Unggah Foto</button>
        <button class="tab-btn" class:active={inputMode === 'simulator'} onclick={() => runSimulator()}>Simulasi</button>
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

  {#if inputMode === 'trendcam'}
    <section class="rail-band trendcam-wrap">
      <TrendCamStudio />
    </section>
  {:else}
  <section class="studio-grid rail-band">
    <!-- Left Column: Camera Stage OR Text -> Sign Player -->
    <div class="left-stack">
      <ObsidianCard mode="static" prism={cameraActive || inputMode === 'text2sign'} padding="20px 22px">
        {#if inputMode === 'text2sign'}
          <div class="stage-col-inner">
            <div class="stage-bar">
              <div class="stage-status">
                <span class="dot live"></span>
                <span class="mono">Teks → Animasi Isyarat 128-D</span>
              </div>
              <button class="btn btn-sm" onclick={() => (inputMode = 'webcam')}>
                <Icon name="camera" size={13} />
                <span>Kamera</span>
              </button>
            </div>
            <TextToSignPlayer />
          </div>
        {:else}
          <div class="stage-col-inner">
            <div class="stage-bar">
              <div class="stage-status">
                <span class="dot" class:live={cameraActive}></span>
                <span class="mono">
                  {cameraActive
                    ? (aiReady ? `Kamera Aktif · ${hudHands} tangan` : 'Kamera Aktif · Memuat MediaPipe...')
                    : inputMode === 'simulator' && simTruth
                      ? simTruth
                      : 'Siap'}
                </span>
              </div>
              <div class="stage-bar-actions">
                {#if cameraActive && videoDevices.length > 1}
                  <select
                    class="cam-select mono"
                    value={selectedDeviceId}
                    onchange={(e) => selectCameraDevice(e.currentTarget.value)}
                    aria-label="Pilih perangkat kamera"
                  >
                    {#each videoDevices as dev, i}
                      <option value={dev.deviceId}>{dev.label || `Kamera ${i + 1}`}</option>
                    {/each}
                  </select>
                {/if}
                {#if cameraActive}
                  <button
                    type="button"
                    class="btn btn-sm"
                    onclick={switchCamera}
                    title={facingMode === 'user' ? 'Ganti ke kamera belakang' : 'Ganti ke kamera depan'}
                    aria-label="Ganti kamera depan atau belakang"
                  >
                    <Icon name="switch-camera" size={13} />
                    <span>{facingMode === 'user' ? 'Belakang' : 'Depan'}</span>
                  </button>
                  <button class="btn btn-danger btn-sm" onclick={stopWebcam}>
                    <Icon name="stop" size={12} />
                    <span>Matikan</span>
                  </button>
                {:else if hasVisual}
                  <button class="btn btn-ink btn-sm" onclick={() => startWebcam()}>
                    <Icon name="camera" size={13} />
                    <span>Kamera</span>
                  </button>
                {/if}
                <button class="btn btn-sm" onclick={() => runSimulator()}>
                  <Icon name="shuffle" size={13} />
                  <span>Uji Acak</span>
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
                >
                  <span class="sw-dot" class:on={showXaiOverlay}></span>
                  <span>Overlay XAI</span>
                </button>

                <button
                  type="button"
                  class="pill-switch"
                  class:on={showGhostPose}
                  onclick={() => (showGhostPose = !showGhostPose)}
                >
                  <span class="sw-dot cyan" class:on={showGhostPose}></span>
                  <span>Ghost Pose</span>
                </button>

                {#if showGhostPose}
                  <select
                    bind:value={ghostLetter}
                    class="ghost-select mono"
                    aria-label="Pilih huruf Ghost Pose"
                  >
                    {#each classes as c}
                      <option value={c}>Huruf {c}</option>
                    {/each}
                  </select>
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
              <video
                bind:this={videoEl}
                autoplay
                playsinline
                muted
                class="live-video"
                class:active={cameraActive}
                class:mirrored={mirrorView}
              ></video>
              <canvas bind:this={canvasEl} width="960" height="600"></canvas>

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
                  <h2>Aktifkan kamera untuk mulai</h2>
                  <div class="empty-btns">
                    <Magnet padding={44} strength={5.5}>
                      <button class="pill-cta" onclick={() => startWebcam()}>
                        <span class="pill-cta-badge">
                          <Icon name="camera" size={12} />
                        </span>
                        <span>Aktifkan Kamera</span>
                        <Icon name="chevron-right" size={14} />
                      </button>
                    </Magnet>
                    <button class="btn-stage" onclick={() => fileInputEl?.click()}>Unggah Foto</button>
                    <button class="btn-stage" onclick={() => runSimulator()}>Simulasi</button>
                  </div>
                </div>
              {/if}
            </div>

            {#if inputMode === 'simulator'}
              <div class="sim-strip" transition:slide={{ duration: 160 }}>
                <span class="label-xs">Pilih huruf sampel ({totalSamples}):</span>
                <div class="sim-letters">
                  {#each classes as c}
                    <button class="btn btn-sm mono" onclick={() => runSimulator(c)}>{c}</button>
                  {/each}
                </div>
              </div>
            {/if}

            <!-- Two Clean Obsidian Toggle Switches -->
            <div class="stage-foot">
              <div class="check-row">
                <button
                  type="button"
                  role="switch"
                  aria-checked={autoCommit}
                  class="obs-toggle-wrap"
                  onclick={() => (autoCommit = !autoCommit)}
                >
                  <span class="obs-switch" class:on={autoCommit}><span class="obs-thumb"></span></span>
                  <span>Auto-Kunci (0.9s)</span>
                </button>

                <button
                  type="button"
                  role="switch"
                  aria-checked={mirrorView}
                  class="obs-toggle-wrap"
                  onclick={() => (mirrorView = !mirrorView)}
                >
                  <span class="obs-switch" class:on={mirrorView}><span class="obs-thumb"></span></span>
                  <span>Cermin</span>
                </button>
              </div>

              {#if pred}
                <span class="mono" style="font-size:11px;color:var(--ink-muted);">
                  {pred.active_model} · {pred.inference_ms ?? pred.latency_ms} ms
                </span>
              {/if}
            </div>
          </div>
        {/if}
      </ObsidianCard>
    </div>

    <!-- Right Column: Live Prediction Card + Word Builder -->
    <div class="comm-col">
      <ObsidianCard mode="interactive" padding="20px 22px">
        <div class="reading-head">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="label-xs">Terdeteksi</span>
            {#if pred && isPredAmbiguous}
              <StatusBadge tone="warn">Pose Ambigu · Δ{(pred.margin * 100).toFixed(0)}%</StatusBadge>
            {/if}
          </div>

          {#if pred}
            <StatusBadge tone={!isPredOod ? 'ok' : 'err'} pulse={cameraActive}>
              {pred.confidence.toFixed(1)}% yakin
            </StatusBadge>
          {:else}
            <StatusBadge tone="neutral">Menunggu</StatusBadge>
          {/if}
        </div>

        <div class="reading-hero">
          <div class="letter-ring-wrap">
            <svg class="commit-svg" width="90" height="90" viewBox="0 0 90 90" aria-hidden="true">
              <circle cx="45" cy="45" r={RING_R} fill="none" stroke="var(--line)" stroke-width="3" />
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
                    ? `Gestur valid (${pred.detected_hands} tangan).`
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
                  class="btn btn-ghost btn-sm"
                  onclick={() => app.navigate('academy', { mode: 'practice', letter: pred.prediction })}
                >
                  Latih {pred.prediction} →
                </button>
              </div>
            {:else}
              <p class="reading-msg muted">Belum ada pose terdeteksi.</p>
            {/if}
          </div>
        </div>

        {#if pred?.consensus}
          <div class="consensus-strip">
            <div class="cs-votes">
              <span class="cs-pill">
                <span class="cs-m">SVM</span>
                <strong class="cs-l">{pred.consensus.svm?.label ?? pred.models.SVM.label}</strong>
                <span class="mono cs-c">{(pred.consensus.svm?.confidence ?? pred.models.SVM.confidence).toFixed(0)}%</span>
              </span>
              <span class="cs-pill">
                <span class="cs-m">KNN</span>
                <strong class="cs-l">{pred.consensus.knn?.label ?? pred.models.KNN.label}</strong>
                <span class="mono cs-c">{(pred.consensus.knn?.confidence ?? pred.models.KNN.confidence).toFixed(0)}%</span>
              </span>
            </div>

            <span class="tag {pred.consensus.unanimous ? 'tag-ok' : 'tag-warn'}" style="font-size:10.5px;">
              {pred.consensus.unanimous ? 'Sepakat 2/2' : 'Berbeda'}
            </span>
          </div>
        {/if}

        {#if pred?.xai}
          <div class="xai-inline-card">
            <div class="xai-inline-head">
              <span class="xai-chip"><span style="color:#38BDF8;">✳</span> XAI Coach</span>
              <span class="mono" style="font-size:11px;color:var(--ink-muted);">Ref: {pred.xai.reference_label}</span>
            </div>
            <div class="xai-inline-body">
              {#if xaiRefGuide}
                <button
                  type="button"
                  class="xai-photo-thumb"
                  onclick={() => guidePhotos.openLightbox(xaiRefGuide.label)}
                  title="Perbesar foto panduan huruf {xaiRefGuide.label}"
                >
                  <LetterPhotoGuide guide={xaiRefGuide} compact={true} aspect="1/1" showControls={false} />
                </button>
              {/if}
              <p class="xai-inline-text">
                <mark class="amber-mark">Huruf {pred.xai.reference_label}</mark> — {pred.xai.coaching_tip}
              </p>
            </div>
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
        {:else if showGhostPose && activeGhostGuide}
          <div class="xai-inline-card">
            <div class="xai-inline-head">
              <span class="xai-chip"><span style="color:#38BDF8;">◎</span> Ghost Pose</span>
              <span class="mono" style="font-size:11px;color:var(--ink-muted);">Huruf {activeGhostGuide.label} ({activeGhostGuide.hands}T)</span>
            </div>
            <div class="xai-inline-body">
              <button
                type="button"
                class="xai-photo-thumb"
                onclick={() => guidePhotos.openLightbox(activeGhostGuide.label)}
                title="Perbesar foto panduan huruf {activeGhostGuide.label}"
              >
                <LetterPhotoGuide guide={activeGhostGuide} compact={true} aspect="1/1" showControls={false} />
              </button>
              <p class="xai-inline-text">
                <mark class="amber-mark">Huruf {activeGhostGuide.label}</mark> — {activeGhostGuide.tip}
              </p>
            </div>
          </div>
        {/if}
      </ObsidianCard>

      <!-- Word Builder + Smart Suggestions + TTS -->
      <ObsidianCard mode="interactive" padding="20px 22px">
        <div class="composer-inner">
          <div class="composer-head">
            <span class="label-xs">Pengeja Kata</span>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <ClickSpark sparkColor="#10B981" sparkRadius={16}>
                <PillButton variant="secondary" size="sm" disabled={!spelledText.trim()} onclick={copyText}>
                  <Icon name="copy" size={12} />
                  <span>Salin</span>
                </PillButton>
              </ClickSpark>
              <Magnet padding={28} strength={6.5}>
                <PillButton variant="primary" size="sm" onclick={() => speakIndonesian(spelledText, (m) => app.notify(m))}>
                  <Icon name="volume" size={13} />
                  <span>Ucapkan</span>
                </PillButton>
              </Magnet>
            </div>
          </div>

          <div class="word-tray">
            {#if spelledChars.length === 0}
              <span class="tray-placeholder">Rangkai huruf...</span>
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
              <span style="font-size:12px;color:var(--ink-muted);">Tidak ada saran.</span>
            {:else}
              {#each smartSuggestions as item}
                <button
                  type="button"
                  class="suggest-chip"
                  class:fuzzy={item.matchType === 'fuzzy'}
                  class:exact={item.matchType === 'exact'}
                  onclick={() => applySuggestion(item.word)}
                >
                  {#if item.matchType === 'fuzzy'}<span class="fuzzy-mark">≈</span>{/if}
                  <span>{item.word}</span>
                </button>
              {/each}
            {/if}
          </div>

          <div class="composer-foot">
            <div style="display:flex;gap:4px;">
              <button class="btn btn-ghost btn-sm" onclick={() => appendChar(' ')}>Spasi</button>
              <button class="btn btn-ghost btn-sm" onclick={() => (spelledChars = spelledChars.slice(0, -1))}>Hapus</button>
              <button class="btn btn-ghost btn-sm" onclick={() => (spelledChars = [])}>Bersihkan</button>
            </div>
            <span class="mono" style="font-size:11px;color:var(--ink-muted);">Enter: tambah · Backspace: hapus</span>
          </div>
        </div>
      </ObsidianCard>
    </div>
  </section>
  {/if}
</div>

<style>
  .trendcam-wrap {
    padding-bottom: 44px;
  }

  .xai-inline-body {
    display: flex;
    align-items: flex-start;
    gap: 10px;
  }

  .xai-photo-thumb {
    width: 56px;
    height: 56px;
    padding: 0;
    border: none;
    background: transparent;
    border-radius: var(--radius-nested);
    overflow: hidden;
    flex-shrink: 0;
    cursor: pointer;
    transition: transform 140ms ease, opacity 140ms ease;
  }

  .xai-photo-thumb:hover {
    transform: scale(1.04);
  }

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
    padding-bottom: 44px;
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

  .cam-select {
    height: 30px;
    max-width: 170px;
    padding: 0 9px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink);
    font-size: 11px;
    cursor: pointer;
  }

  .viewport video.live-video {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
    z-index: 1;
    opacity: 0;
    pointer-events: none;
  }

  .viewport video.live-video.active {
    opacity: 1;
  }

  .viewport video.live-video.mirrored {
    transform: scaleX(-1);
  }

  .viewport canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
    z-index: 2;
    pointer-events: none;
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

  .empty-stage h2 {
    font-family: var(--font-display);
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.03em;
    color: #FAFAFA;
    margin-bottom: 18px;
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
    gap: 14px;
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

  .obs-toggle-wrap:hover { color: var(--ink); }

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

  .obs-switch.on .obs-thumb { transform: translateX(14px); }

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

  .commit-svg { position: absolute; inset: 0; }
  .commit-arc { transition: stroke-dashoffset 110ms linear, stroke 180ms ease; }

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

  .reading-msg.ood-msg { color: var(--err); font-weight: 500; }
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

  .top3-lbl { font-size: 11px; color: var(--ink-muted); font-weight: 600; }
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

  .top3-val { font-size: 11px; color: var(--ink-secondary); text-align: right; }

  .reading-actions { display: flex; flex-wrap: wrap; gap: 6px; }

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

  .cs-votes { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }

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

  .xai-inline-text { font-size: 12px; line-height: 1.5; color: var(--ink-secondary); }

  .amber-mark {
    background: var(--accent-soft);
    color: var(--accent-text);
    padding: 1px 6px;
    border-radius: 4px;
    font-weight: 600;
  }

  .finger-chips { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 9px; }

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

  .f-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
  .f-chip.optimal .f-dot { background: #10B981; }
  .f-chip.warning { border-color: var(--warn-border); }
  .f-chip.warning .f-dot { background: #F59E0B; }
  .f-chip.error { border-color: var(--err-border); color: var(--err); }
  .f-chip.error .f-dot { background: #EF4444; }

  .composer-inner { display: flex; flex-direction: column; }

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

  .tray-placeholder { font-size: 12.5px; color: var(--ink-muted); }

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

  .keycap.space { min-width: 16px; background: transparent; border-style: dashed; }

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

  .suggest-chip:hover { border-color: var(--line-strong); color: var(--ink); }
  .suggest-chip.fuzzy { border-color: var(--accent-border); color: var(--accent-text); }
  .suggest-chip.exact { border-color: var(--ok-border); background: var(--ok-bg); color: var(--ok); }
  .fuzzy-mark { opacity: 0.75; font-weight: 700; }

  .composer-foot {
    padding-top: 10px;
    border-top: 1px solid var(--line-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }

  @media (prefers-reduced-motion: reduce) {
    .obs-thumb { transition: none; }
  }

  @media (max-width: 1080px) {
    .studio-grid { grid-template-columns: 1fr; }
  }

  @media (max-width: 640px) {
    .viewport {
      aspect-ratio: 4 / 3;
    }
    .empty-stage {
      padding: 18px 14px;
    }
    .empty-stage h2 {
      font-size: 20px;
      margin-bottom: 14px;
    }
    .btn-stage {
      min-height: 44px;
    }
    .reading-hero {
      grid-template-columns: 78px minmax(0, 1fr);
      gap: 12px;
      align-items: start;
    }
    .letter-ring-wrap {
      width: 76px;
      height: 76px;
    }
    .commit-svg {
      width: 76px;
      height: 76px;
    }
    .reading-letter-ring {
      font-size: 38px;
    }
    .pill-switch,
    .ghost-select {
      min-height: 36px;
    }
    .obs-toggle-wrap {
      min-height: 38px;
    }
    .composer-foot {
      flex-direction: column;
      align-items: flex-start;
    }
  }
</style>
