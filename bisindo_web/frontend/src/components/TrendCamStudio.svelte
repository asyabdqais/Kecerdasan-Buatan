<script>
  import { onMount, onDestroy } from 'svelte';
  import { app } from '../lib/store.svelte.js';
  import { apiPredict } from '../lib/api.js';
  import {
    HAND_CONNECTIONS,
    ensureMediaPipe,
    detectHandsForVideo,
    extractFeatures128,
  } from '../lib/mediapipe.js';
  import { LukaHatiSoundEngine } from '../lib/lukaHatiAudio.js';
  import {
    FX_META,
    classifyLukaHatiGesture,
    GestureStabilityGate,
    LukaHatiFxEngine,
  } from '../lib/lukaHatiFx.js';
  import ObsidianCard from './ObsidianCard.svelte';
  import Icon from './Icon.svelte';

  const EFFECT_CARDS = [
    {
      id: 'rain',
      emoji: '👎',
      title: 'Hujan Badai',
      gesture: 'Jempol ke bawah (1 / 2 tangan)',
      desc: 'Hujan deras, petir, kabut biru & tetesan air di lensa.',
      accent: '#38BDF8',
    },
    {
      id: 'love',
      emoji: '🫶',
      title: 'Ledakan Cinta',
      gesture: '2 tangan membentuk hati',
      desc: 'Hati terbang berkilau & aura merah muda hangat.',
      accent: '#F43F5E',
    },
    {
      id: 'disco',
      emoji: '🤘',
      title: 'Disko Jedag-Jedug',
      gesture: 'Tanda metal / rock (1 / 2 tangan)',
      desc: 'Bola disko, sinar laser & denyut cahaya ikut bass lagu.',
      accent: '#A855F7',
    },
  ];

  const BISINDO_MODE_MAP = {
    A: 'rain', E: 'rain', C: 'rain',
    B: 'love', H: 'love', K: 'love',
    D: 'disco', F: 'disco', G: 'disco', I: 'disco', L: 'disco',
  };

  let triggerEngine = $state('lukahati'); // 'lukahati' | 'bisindo'
  let aspectMode = $state('9:16'); // '9:16' | '16:9'
  let showSkeleton = $state(false);
  let manualMode = $state('auto'); // 'auto' | 'rain' | 'love' | 'disco'
  let activeEffect = $state('idle'); // 'idle' | 'rain' | 'love' | 'disco'

  let cameraActive = $state(false);
  let facingMode = $state('user');
  let videoDevices = $state([]);
  let selectedDeviceId = $state('');
  let detectedBadge = $state('Siap');
  let bisindoLetter = $state('');

  // Soundtrack UI state
  let audioState = $state('idle'); // 'idle' | 'loading' | 'playing' | 'paused' | 'error'
  let audioError = $state('');
  let trackLabel = $state('Kau Goreskan Luka Hati (Default)');
  let volume = $state(0.55);
  let isCustomAudio = $state(false);

  // Recording state
  let isRecording = $state(false);
  let recordSeconds = $state(0);

  let videoEl = $state(null);
  let canvasEl = $state(null);
  let audioFileEl = $state(null);
  let bassBarEl = $state(null);

  // Plain non-reactive JS state for zero-lag 60fps canvas loop
  let stream = null;
  let rafId = 0;
  let lastFrameMs = 0;
  let landmarkerRef = null;
  let fxEngine = null;
  let soundEngine = null;
  let gate = new GestureStabilityGate();

  let inferInFlight = false;
  let lastInferMs = 0;
  let bisindoWindow = [];
  let currentBisindoLetter = '';

  let recCanvas = null;
  let mediaRecorder = null;
  let recordedChunks = [];
  let recTimerId = 0;

  const formattedTimer = $derived.by(() => {
    const m = String(Math.floor(recordSeconds / 60)).padStart(2, '0');
    const s = String(recordSeconds % 60).padStart(2, '0');
    return `${m}:${s}`;
  });

  onMount(() => {
    fxEngine = new LukaHatiFxEngine();
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    fxEngine.setReducedMotion(Boolean(mq?.matches));
    const onMotion = () => fxEngine?.setReducedMotion(Boolean(mq?.matches));
    mq?.addEventListener('change', onMotion);

    soundEngine = new LukaHatiSoundEngine((st) => {
      audioState = st.state;
      audioError = st.error || '';
      trackLabel = st.trackLabel;
      volume = st.volume;
    });

    return () => {
      mq?.removeEventListener('change', onMotion);
    };
  });

  onDestroy(() => {
    stopRecording(true);
    stopCamera();
    stopPreviewLoop();
    soundEngine?.dispose();
    soundEngine = null;
  });

  function getCanvasDims() {
    const dprCap = Math.min(window.devicePixelRatio || 1, 1.4);
    if (aspectMode === '9:16') {
      const w = Math.round(460 * Math.min(dprCap, 1.2));
      return { w, h: Math.round((w * 16) / 9) };
    }
    const w = Math.round(780 * Math.min(dprCap, 1.2));
    return { w, h: Math.round((w * 9) / 16) };
  }

  function syncCanvasSize() {
    if (!canvasEl) return;
    const { w, h } = getCanvasDims();
    if (canvasEl.width !== w || canvasEl.height !== h) {
      canvasEl.width = w;
      canvasEl.height = h;
    }
    fxEngine?.resize(w, h);
  }

  function switchAspect(next) {
    if (aspectMode === next) return;
    if (isRecording) {
      app.notify('Hentikan rekaman sebelum mengganti rasio.');
      return;
    }
    aspectMode = next;
    syncCanvasSize();
  }

  function mapLandmarkToCover(lm, vw, vh, cw, ch, mirrored) {
    const srcAspect = vw / Math.max(1, vh);
    const dstAspect = cw / Math.max(1, ch);
    let drawW = cw;
    let drawH = ch;
    let offX = 0;
    let offY = 0;

    if (srcAspect > dstAspect) {
      drawH = ch;
      drawW = ch * srcAspect;
      offX = (cw - drawW) / 2;
    } else {
      drawW = cw;
      drawH = cw / srcAspect;
      offY = (ch - drawH) / 2;
    }

    const nx = mirrored ? 1 - lm.x : lm.x;
    return {
      x: offX + nx * drawW,
      y: offY + lm.y * drawH,
    };
  }

  function drawCoverVideo(ctx, video, cw, ch, mirrored) {
    const vw = video.videoWidth || 640;
    const vh = video.videoHeight || 480;
    const srcAspect = vw / Math.max(1, vh);
    const dstAspect = cw / Math.max(1, ch);

    let sx = 0, sy = 0, sw = vw, sh = vh;
    if (srcAspect > dstAspect) {
      sw = vh * dstAspect;
      sx = (vw - sw) / 2;
    } else {
      sh = vw / dstAspect;
      sy = (vh - sh) / 2;
    }

    ctx.save();
    if (mirrored) {
      ctx.translate(cw, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(video, sx, sy, sw, sh, 0, 0, cw, ch);
    ctx.restore();
  }

  function drawGlowingSkeleton(ctx, hands, vw, vh, cw, ch, mirrored, mode) {
    const color =
      mode === 'rain' ? '#38BDF8' :
      mode === 'love' ? '#F43F5E' :
      mode === 'disco' ? '#C084FC' :
      '#FAFAFA';

    hands.forEach((landmarks) => {
      const pts = landmarks.map((lm) => mapLandmarkToCover(lm, vw, vh, cw, ch, mirrored));
      ctx.save();
      ctx.lineCap = 'round';
      ctx.strokeStyle = color;
      ctx.lineWidth = Math.max(1.8, cw / 260);
      for (const [a, b] of HAND_CONNECTIONS) {
        ctx.beginPath();
        ctx.moveTo(pts[a].x, pts[a].y);
        ctx.lineTo(pts[b].x, pts[b].y);
        ctx.stroke();
      }
      pts.forEach((p, idx) => {
        const isTip = idx === 4 || idx === 8 || idx === 12 || idx === 16 || idx === 20;
        ctx.beginPath();
        ctx.arc(p.x, p.y, isTip ? 3.8 : 2.1, 0, Math.PI * 2);
        ctx.fillStyle = isTip ? '#FFFFFF' : color;
        ctx.fill();
      });
      ctx.restore();
    });
  }

  function drawCanvasOverlayBadges(ctx, cw, ch, mode) {
    // Badge huruf BISINDO saat mode BISINDO aktif
    if (triggerEngine === 'bisindo' && currentBisindoLetter) {
      ctx.save();
      ctx.fillStyle = 'rgba(9, 9, 11, 0.72)';
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.25)';
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.roundRect(16, 16, 52, 52, 13);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#FAFAFA';
      ctx.font = '800 26px "Plus Jakarta Sans", Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(currentBisindoLetter, 42, 43);
      ctx.restore();
    }

    // Watermark halus kanan bawah
    if (mode !== 'idle' || isRecording) {
      ctx.save();
      ctx.globalAlpha = 0.45;
      ctx.font = '600 10.5px "Geist Mono", monospace';
      ctx.textAlign = 'right';
      ctx.fillStyle = '#F4F4F5';
      ctx.fillText('ISYARAT · LUKA HATI AR', cw - 14, ch - 14);
      ctx.restore();
    }
  }

  function applyEffectMode(nextMode) {
    if (activeEffect !== nextMode) {
      activeEffect = nextMode;
    }
    fxEngine?.setMode(nextMode);
  }

  function setManualPreview(next) {
    manualMode = next;
    // Langsung putar lagu saat user mencoba efek!
    if (next !== 'auto' && soundEngine && audioState !== 'playing') {
      soundEngine.start();
    }

    if (next === 'auto') {
      gate.reset();
      if (!cameraActive) {
        applyEffectMode('idle');
        stopPreviewLoop();
      } else {
        detectedBadge = landmarkerRef ? 'Auto · Siap' : 'Memuat AI...';
      }
      return;
    }

    applyEffectMode(next);
    detectedBadge = `${FX_META[next].tag} (Manual)`;

    // Jika kamera belum aktif, jalankan loop preview FX langsung di kanvas!
    if (!cameraActive) {
      startPreviewLoop();
    }
  }

  function startPreviewLoop() {
    if (rafId || cameraActive) return;
    lastFrameMs = performance.now();
    const tick = (now) => {
      if (cameraActive || manualMode === 'auto' || !canvasEl) {
        rafId = 0;
        return;
      }
      rafId = requestAnimationFrame(tick);
      const dtSec = Math.min(0.05, Math.max(0.004, (now - lastFrameMs) / 1000));
      lastFrameMs = now;

      syncCanvasSize();
      const cw = canvasEl.width;
      const ch = canvasEl.height;
      const ctx = canvasEl.getContext('2d');
      ctx.clearRect(0, 0, cw, ch);

      const pulse = soundEngine?.sampleBassEnergy() ?? null;
      if (bassBarEl) {
        bassBarEl.style.transform = `scaleX(${(pulse ?? 0).toFixed(3)})`;
      }
      fxEngine?.render(ctx, dtSec, pulse);
      drawCanvasOverlayBadges(ctx, cw, ch, activeEffect);
    };
    rafId = requestAnimationFrame(tick);
  }

  function stopPreviewLoop() {
    if (rafId && !cameraActive) {
      cancelAnimationFrame(rafId);
      rafId = 0;
      if (canvasEl) {
        canvasEl.getContext('2d')?.clearRect(0, 0, canvasEl.width, canvasEl.height);
      }
    }
  }

  async function refreshVideoDevices(activeStream = null) {
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      videoDevices = devices.filter((d) => d.kind === 'videoinput');
      const track = activeStream?.getVideoTracks?.()[0];
      const settings = track?.getSettings?.() || {};
      if (settings.deviceId) selectedDeviceId = settings.deviceId;
    } catch (_) {}
  }

  async function startCamera(opts = null) {
    // 1. Unlock & putar lagu "Kau Goreskan Luka Hati" langsung di dalam click handler!
    if (soundEngine && audioState !== 'playing') {
      soundEngine.start();
    }

    stopPreviewLoop();
    stopCamera(false); // jangan hentikan musik saat ganti kamera
    const nextFacing = typeof opts === 'string' ? opts : (opts?.facing || facingMode);
    const nextDeviceId = typeof opts === 'object' && opts && 'deviceId' in opts ? opts.deviceId : selectedDeviceId;
    facingMode = nextFacing;

    try {
      const videoConstraints = nextDeviceId
        ? { deviceId: { exact: nextDeviceId }, width: { ideal: 960 }, height: { ideal: 720 } }
        : { width: { ideal: 960 }, height: { ideal: 720 }, facingMode: { ideal: facingMode } };

      let media;
      try {
        media = await navigator.mediaDevices.getUserMedia({ video: videoConstraints, audio: false });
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
      refreshVideoDevices(media);

      syncCanvasSize();
      cameraActive = true;
      app.cameraActive = true;
      lastFrameMs = performance.now();
      gate.reset();
      bisindoWindow = [];
      detectedBadge = manualMode !== 'auto'
        ? `${FX_META[manualMode].tag} (Manual)`
        : (landmarkerRef ? 'Auto · Siap' : 'Memuat AI...');

      ensureMediaPipe('VIDEO', (msg) => app.notify(msg))
        .then((lm) => {
          landmarkerRef = lm;
          if (stream && manualMode === 'auto' && detectedBadge === 'Memuat AI...') {
            detectedBadge = 'Auto · Siap';
          }
        })
        .catch((err) => {
          console.error(err);
          app.notify('Gagal memuat MediaPipe. Periksa koneksi internet.');
        });

      const renderLoop = (now) => {
        if (!stream || !canvasEl || !videoEl) return;
        rafId = requestAnimationFrame(renderLoop);

        if (videoEl.srcObject !== stream) {
          videoEl.srcObject = stream;
          videoEl.play().catch(() => {});
        }

        const dtSec = Math.min(0.05, Math.max(0.004, (now - lastFrameMs) / 1000));
        lastFrameMs = now;

        syncCanvasSize();
        const cw = canvasEl.width;
        const ch = canvasEl.height;
        const ctx = canvasEl.getContext('2d');
        const mirrored = facingMode === 'user';

        // Bersihkan FX canvas transparan di atas <video> native
        ctx.clearRect(0, 0, cw, ch);

        const videoReady = videoEl.readyState >= 2 && videoEl.videoWidth > 0 && videoEl.videoHeight > 0;
        const pulse = soundEngine?.sampleBassEnergy() ?? null;
        if (bassBarEl) {
          bassBarEl.style.transform = `scaleX(${(pulse ?? 0).toFixed(3)})`;
        }

        if (!videoReady) return;

        const vw = videoEl.videoWidth;
        const vh = videoEl.videoHeight;
        const res = landmarkerRef ? detectHandsForVideo(landmarkerRef, videoEl, now) : { landmarks: [] };
        const hands = res.landmarks || [];

        // Klasifikasi gestur otomatis jika tidak sedang dikunci manual
        if (manualMode !== 'auto') {
          applyEffectMode(manualMode);
        } else if (triggerEngine === 'lukahati') {
          const aspect = vw / Math.max(1, vh);
          const cls = classifyLukaHatiGesture(hands, aspect);
          const stableMode = gate.update(cls.mode, now);
          applyEffectMode(stableMode);
          const nextBadge =
            stableMode === 'idle'
              ? (landmarkerRef ? 'Auto · Siap' : 'Memuat AI...')
              : `${FX_META[stableMode].tag} · ${FX_META[stableMode].label}`;
          if (detectedBadge !== nextBadge) detectedBadge = nextBadge;
        } else if (hands.length > 0 && !inferInFlight && now - lastInferMs >= 180) {
          lastInferMs = now;
          inferInFlight = true;
          const feat128 = extractFeatures128(hands);
          apiPredict(feat128, hands.length, app.activeModel)
            .then((out) => {
              if (!stream || triggerEngine !== 'bisindo' || manualMode !== 'auto') return;
              const ood = Boolean(out.ood_detail?.is_ood || out.ood?.status === 'ANOMALY' || !out.hand_valid);
              if (!ood && out.prediction) {
                bisindoWindow.push(out.prediction);
                while (bisindoWindow.length > 5) bisindoWindow.shift();
                const counts = {};
                for (const l of bisindoWindow) counts[l] = (counts[l] || 0) + 1;
                const [bestLetter, bestCount] = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
                if (bestCount >= 3) {
                  currentBisindoLetter = bestLetter;
                  bisindoLetter = bestLetter;
                  const mappedFx = BISINDO_MODE_MAP[bestLetter] || 'love';
                  applyEffectMode(mappedFx);
                  detectedBadge = `BISINDO ${bestLetter} · ${FX_META[mappedFx].label}`;
                }
              }
            })
            .catch(() => {})
            .finally(() => {
              inferInFlight = false;
            });
        }

        // Render AR FX (Rain Apocalypse / Love Explosion / Bass-Reactive Disco Overload)
        fxEngine?.render(ctx, dtSec, pulse);

        // Opsional: gambar kerangka sendi tangan
        if (showSkeleton && hands.length > 0) {
          drawGlowingSkeleton(ctx, hands, vw, vh, cw, ch, mirrored, activeEffect);
        }

        drawCanvasOverlayBadges(ctx, cw, ch, activeEffect);

        // Komposit video + FX ke offscreen recCanvas saat merekam klip
        if (isRecording && recCanvas) {
          if (recCanvas.width !== cw || recCanvas.height !== ch) {
            recCanvas.width = cw;
            recCanvas.height = ch;
          }
          const rCtx = recCanvas.getContext('2d');
          drawCoverVideo(rCtx, videoEl, cw, ch, mirrored);
          rCtx.drawImage(canvasEl, 0, 0);
        }
      };

      rafId = requestAnimationFrame(renderLoop);
    } catch (err) {
      console.error(err);
      app.notify('Kamera tidak dapat diakses atau sedang dipakai aplikasi lain.');
    }
  }

  function stopCamera(pauseMusic = true) {
    if (isRecording) stopRecording(false);
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    if (videoEl) {
      videoEl.srcObject = null;
    }
    if (cameraActive) {
      cameraActive = false;
      app.cameraActive = false;
    }
    if (pauseMusic && soundEngine && audioState === 'playing') {
      soundEngine.pause();
    }
    if (manualMode === 'auto') {
      applyEffectMode('idle');
      if (canvasEl) canvasEl.getContext('2d')?.clearRect(0, 0, canvasEl.width, canvasEl.height);
    }
    detectedBadge = 'Siap';
  }

  function switchCamera() {
    const next = facingMode === 'user' ? 'environment' : 'user';
    facingMode = next;
    selectedDeviceId = '';
    if (cameraActive) startCamera({ facing: next, deviceId: '' });
  }

  function selectCameraDevice(id) {
    selectedDeviceId = id;
    if (cameraActive) startCamera({ deviceId: id });
  }

  async function handleCustomAudio(e) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !soundEngine) return;
    const ok = await soundEngine.loadCustomFile(file);
    if (ok) {
      isCustomAudio = true;
      app.notify(`Lagu diganti: ${file.name}`);
    }
  }

  async function restoreDefaultAudio() {
    if (!soundEngine) return;
    isCustomAudio = false;
    await soundEngine.resetToDefault();
    app.notify('Kembali ke lagu default Luka Hati.');
  }

  // ==================== BUILT-IN CLIP RECORDER (VIDEO + FX + LAGU) ====================
  function pickMimeType() {
    if (typeof MediaRecorder === 'undefined') return '';
    const candidates = [
      'video/webm;codecs=vp9,opus',
      'video/webm;codecs=vp8,opus',
      'video/webm',
      'video/mp4',
    ];
    for (const m of candidates) {
      if (MediaRecorder.isTypeSupported(m)) return m;
    }
    return '';
  }

  function startRecording() {
    if (!cameraActive || !canvasEl) {
      app.notify('Aktifkan kamera Trend Cam terlebih dahulu.');
      return;
    }
    if (typeof MediaRecorder === 'undefined' || !canvasEl.captureStream) {
      app.notify('Browser ini belum mendukung perekaman klip.');
      return;
    }

    // Pastikan lagu ikut berputar agar rekaman langsung berisi soundtrack Luka Hati
    if (soundEngine && audioState !== 'playing') {
      soundEngine.start();
    }

    if (!recCanvas) recCanvas = document.createElement('canvas');
    recCanvas.width = canvasEl.width;
    recCanvas.height = canvasEl.height;
    const rCtx = recCanvas.getContext('2d');
    if (videoEl && videoEl.readyState >= 2) {
      drawCoverVideo(rCtx, videoEl, recCanvas.width, recCanvas.height, facingMode === 'user');
    }
    rCtx.drawImage(canvasEl, 0, 0);

    const canvasStream = recCanvas.captureStream(30);
    const tracks = [...canvasStream.getVideoTracks()];

    const audioStream = soundEngine?.getRecordingStream();
    if (audioStream) {
      tracks.push(...audioStream.getAudioTracks());
    }

    const combined = new MediaStream(tracks);
    const mimeType = pickMimeType();
    recordedChunks = [];

    try {
      mediaRecorder = mimeType
        ? new MediaRecorder(combined, { mimeType, videoBitsPerSecond: 3_500_000 })
        : new MediaRecorder(combined);
    } catch (err) {
      console.error(err);
      app.notify('Gagal memulai perekam klip.');
      return;
    }

    mediaRecorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) recordedChunks.push(ev.data);
    };

    mediaRecorder.onstop = () => {
      const chunks = recordedChunks;
      recordedChunks = [];
      if (chunks.length === 0) return;
      const actualMime = mediaRecorder?.mimeType || mimeType || 'video/webm';
      const ext = actualMime.includes('mp4') ? 'mp4' : 'webm';
      const blob = new Blob(chunks, { type: actualMime });
      const url = URL.createObjectURL(blob);
      const stamp = new Date().toISOString().replace(/[:.T-]/g, '').slice(0, 14);
      const a = document.createElement('a');
      a.href = url;
      a.download = `isyarat-luka-hati-${stamp}.${ext}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 4000);
      app.notify(`Klip + lagu tersimpan (.${ext}).`);
    };

    mediaRecorder.start(250);
    isRecording = true;
    recordSeconds = 0;
    clearInterval(recTimerId);
    recTimerId = window.setInterval(() => {
      recordSeconds += 1;
    }, 1000);
  }

  function stopRecording(silent = false) {
    clearInterval(recTimerId);
    recTimerId = 0;
    if (mediaRecorder && mediaRecorder.state !== 'inactive') {
      if (silent) mediaRecorder.onstop = null;
      mediaRecorder.stop();
    }
    mediaRecorder = null;
    isRecording = false;
    recordSeconds = 0;
  }
</script>

<div class="trend-grid">
  <!-- Left: Native Hardware Camera + 60fps Luka Hati AR FX Overlay -->
  <ObsidianCard mode="static" prism={cameraActive} padding="18px 20px">
    <div class="tc-stage-col">
      <!-- Top Bar: Engine & Camera Controls -->
      <div class="tc-bar">
        <div class="tc-engine-tabs" role="tablist" aria-label="Mode Pemicu Trend Cam">
          <button
            type="button"
            role="tab"
            aria-selected={triggerEngine === 'lukahati'}
            class="tc-seg-btn"
            class:active={triggerEngine === 'lukahati'}
            onclick={() => { triggerEngine = 'lukahati'; bisindoLetter = ''; currentBisindoLetter = ''; }}
          >
            Luka Hati AR
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={triggerEngine === 'bisindo'}
            class="tc-seg-btn"
            class:active={triggerEngine === 'bisindo'}
            onclick={() => { triggerEngine = 'bisindo'; bisindoWindow = []; }}
          >
            Isyarat BISINDO (A–L)
          </button>
        </div>

        <div class="tc-bar-actions">
          {#if cameraActive && videoDevices.length > 1}
            <select
              class="tc-cam-select mono"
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
            <button type="button" class="btn btn-sm" onclick={switchCamera} aria-label="Ganti kamera depan atau belakang">
              <Icon name="switch-camera" size={13} />
              <span>{facingMode === 'user' ? 'Belakang' : 'Depan'}</span>
            </button>
            <button type="button" class="btn btn-danger btn-sm" onclick={() => stopCamera(true)}>
              <Icon name="stop" size={12} />
              <span>Matikan</span>
            </button>
          {:else}
            <button type="button" class="btn btn-ink btn-sm" onclick={() => startCamera()}>
              <Icon name="camera" size={13} />
              <span>Aktifkan</span>
            </button>
          {/if}
        </div>
      </div>

      <!-- Compact FX Toolbar -->
      <div class="tc-fx-strip">
        <div class="tc-fx-group">
          <button type="button" class="tc-pill" class:on={aspectMode === '9:16'} onclick={() => switchAspect('9:16')}>
            9:16
          </button>
          <button type="button" class="tc-pill" class:on={aspectMode === '16:9'} onclick={() => switchAspect('16:9')}>
            16:9
          </button>
        </div>

        <div class="tc-fx-group">
          <button type="button" class="tc-pill" class:on={showSkeleton} onclick={() => (showSkeleton = !showSkeleton)}>
            <span class="tc-dot" class:on={showSkeleton}></span>
            <span>Kerangka Tangan</span>
          </button>
          <button
            type="button"
            class="tc-pill"
            class:on={audioState === 'playing'}
            onclick={() => soundEngine?.toggle()}
          >
            <Icon name={audioState === 'playing' ? 'volume' : 'volume-x'} size={12} />
            <span>{audioState === 'playing' ? 'Lagu Aktif' : 'Putar Lagu'}</span>
          </button>
        </div>
      </div>

      <!-- Native Hardware <video> + 60fps Transparent AR FX <canvas> -->
      <div class="tc-viewport-wrap">
        <div class="tc-viewport" class:portrait={aspectMode === '9:16'} class:landscape={aspectMode === '16:9'}>
          <video
            bind:this={videoEl}
            autoplay
            playsinline
            muted
            class="tc-live-video"
            class:active={cameraActive}
            class:mirrored={facingMode === 'user'}
          ></video>
          <canvas bind:this={canvasEl}></canvas>

          {#if cameraActive || activeEffect !== 'idle'}
            <div class="tc-live-hud mono">
              <span
                class="tc-live-dot"
                class:rec={isRecording}
                class:rain={activeEffect === 'rain'}
                class:love={activeEffect === 'love'}
                class:disco={activeEffect === 'disco'}
              ></span>
              <span>{isRecording ? `REC · ${formattedTimer}` : detectedBadge}</span>
              {#if triggerEngine === 'bisindo' && bisindoLetter}
                <span class="tc-hud-sep">·</span>
                <span>{bisindoLetter}</span>
              {/if}
            </div>
          {/if}

          {#if !cameraActive && activeEffect === 'idle'}
            <div class="tc-empty">
              <h3>Trend "Kau Goreskan Luka Hati"</h3>
              <p>Otomatis memutar lagu &amp; efek AR (👎 Hujan · 🫶 Cinta · 🤘 Disko).</p>
              <button type="button" class="pill-cta" onclick={() => startCamera()}>
                <span class="pill-cta-badge"><Icon name="camera" size={12} /></span>
                <span>Mulai Trend + Lagu</span>
                <Icon name="chevron-right" size={14} />
              </button>
            </div>
          {/if}
        </div>
      </div>

      <!-- Bottom Recorder Bar -->
      <div class="tc-rec-bar">
        <span class="mono tc-rec-hint">
          {triggerEngine === 'lukahati'
            ? '👎 Hujan · 🫶 Cinta · 🤘 Disko (0ms lokal)'
            : `Model ${app.activeModel} · 11 huruf BISINDO`}
        </span>

        {#if isRecording}
          <button type="button" class="tc-rec-btn recording" onclick={() => stopRecording(false)}>
            <span class="rec-pulse"></span>
            <span class="mono">Stop · {formattedTimer}</span>
          </button>
        {:else}
          <button type="button" class="tc-rec-btn" disabled={!cameraActive} onclick={startRecording}>
            <Icon name="circle-dot" size={14} />
            <span>Rekam Klip + Lagu</span>
          </button>
        {/if}
      </div>
    </div>
  </ObsidianCard>

  <!-- Right Column: Built-in Luka Hati Soundtrack Player + 3 Interactive AR Gesture Cards -->
  <div class="tc-side-col">
    <!-- Auto-Playing Soundtrack Card -->
    <ObsidianCard mode="interactive" padding="16px 20px">
      <input
        bind:this={audioFileEl}
        type="file"
        accept="audio/mpeg,audio/mp4,audio/wav,audio/x-m4a,audio/*"
        hidden
        onchange={handleCustomAudio}
      />

      <div class="tc-sound-head">
        <div style="display:flex;align-items:center;gap:8px;">
          <Icon name="music" size={14} />
          <span class="label-xs">Soundtrack Trend</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;">
          {#if isCustomAudio}
            <button type="button" class="btn btn-ghost btn-sm" onclick={restoreDefaultAudio}>Default</button>
          {/if}
          <button type="button" class="btn btn-sm" onclick={() => audioFileEl?.click()}>
            <Icon name="upload" size={12} />
            <span>Ganti MP3</span>
          </button>
        </div>
      </div>

      <div class="tc-sound-player">
        <button
          type="button"
          class="tc-play-btn"
          onclick={() => soundEngine?.toggle()}
          aria-label={audioState === 'playing' ? 'Jeda lagu' : 'Putar lagu'}
        >
          <Icon name={audioState === 'playing' ? 'pause' : 'play'} size={14} />
        </button>

        <div class="tc-sound-meta">
          <div class="tc-track-row">
            <span class="tc-track-title">{trackLabel}</span>
            <span class="mono tc-track-state" class:playing={audioState === 'playing'}>
              {audioState === 'playing'
                ? 'Memutar'
                : audioState === 'loading'
                  ? 'Memuat...'
                  : audioState === 'error'
                    ? 'Error'
                    : 'Siap'}
            </span>
          </div>

          <div class="tc-bass-track" aria-hidden="true">
            <div bind:this={bassBarEl} class="tc-bass-fill"></div>
          </div>

          <div class="tc-vol-row">
            <Icon name="volume" size={12} />
            <input
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={volume}
              oninput={(e) => soundEngine?.setVolume(Number(e.currentTarget.value))}
              class="tc-vol-slider"
              aria-label="Volume lagu"
            />
            <span class="mono tc-vol-pct">{Math.round(volume * 100)}%</span>
          </div>
        </div>
      </div>

      {#if audioError}
        <p class="tc-sound-err">{audioError}</p>
      {/if}
    </ObsidianCard>

    <!-- 3 Viral Gestures & Instant Manual Preview Cards -->
    <ObsidianCard mode="interactive" padding="18px 20px">
      <div class="tc-side-head">
        <div>
          <span class="label-xs">3 Gestur Viral AR</span>
          <p class="tc-side-sub">Peragakan di kamera atau klik kartu untuk pratinjau.</p>
        </div>
        <button
          type="button"
          class="tc-auto-btn"
          class:active={manualMode === 'auto'}
          onclick={() => setManualPreview('auto')}
        >
          Auto (Gestur)
        </button>
      </div>

      <div class="tc-fx-cards">
        {#each EFFECT_CARDS as card}
          {@const isActive = activeEffect === card.id}
          {@const isLocked = manualMode === card.id}
          <button
            type="button"
            class="tc-fx-card"
            class:active={isActive}
            style="--fx-accent: {card.accent};"
            onclick={() => setManualPreview(isLocked ? 'auto' : card.id)}
          >
            <span class="tc-fx-emoji" aria-hidden="true">{card.emoji}</span>
            <div class="tc-fx-body">
              <div class="tc-fx-top">
                <strong>{card.title}</strong>
                {#if isLocked}
                  <span class="tc-fx-state mono">Manual</span>
                {:else if isActive}
                  <span class="tc-fx-state live mono">Aktif</span>
                {/if}
              </div>
              <span class="tc-fx-gesture mono">{card.gesture}</span>
              <p class="tc-fx-desc">{card.desc}</p>
            </div>
          </button>
        {/each}
      </div>
    </ObsidianCard>
  </div>
</div>

<style>
  .trend-grid {
    display: grid;
    grid-template-columns: 1.14fr 0.86fr;
    gap: 20px;
    align-items: start;
  }

  .tc-stage-col {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .tc-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }

  .tc-engine-tabs {
    display: inline-flex;
    align-items: center;
    gap: 2px;
    padding: 3px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line);
  }

  .tc-seg-btn {
    height: 30px;
    padding: 0 12px;
    border: none;
    border-radius: var(--radius-pill);
    background: transparent;
    color: var(--ink-secondary);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: background 140ms ease, color 140ms ease;
  }

  .tc-seg-btn.active {
    background: var(--action-bg);
    color: var(--action-ink);
    font-weight: 600;
  }

  .tc-bar-actions {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    align-items: center;
  }

  .tc-cam-select {
    height: 30px;
    max-width: 165px;
    padding: 0 9px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink);
    font-size: 11px;
    cursor: pointer;
  }

  .tc-fx-strip {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    padding: 8px 10px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .tc-fx-group {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 5px;
  }

  .tc-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    height: 28px;
    padding: 0 10px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-size: 11.5px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color 140ms ease, color 140ms ease, background 140ms ease;
  }

  .tc-pill.on {
    border-color: var(--line-strong);
    color: var(--ink);
    background: var(--bg-hover);
  }

  .tc-dot {
    width: 6.5px;
    height: 6.5px;
    border-radius: 50%;
    background: var(--neutral-bar);
  }

  .tc-dot.on {
    background: #10B981;
  }

  .tc-viewport-wrap {
    display: flex;
    justify-content: center;
    width: 100%;
    background: var(--bg-stage);
    border: 1px solid var(--line);
    border-radius: 12px;
    overflow: hidden;
    padding: 10px;
  }

  .tc-viewport {
    position: relative;
    width: 100%;
    background: #09090B;
    border-radius: 10px;
    overflow: hidden;
    display: grid;
    place-items: center;
  }

  .tc-viewport.portrait {
    max-width: 310px;
    aspect-ratio: 9 / 16;
  }

  .tc-viewport.landscape {
    aspect-ratio: 16 / 9;
  }

  .tc-viewport video.tc-live-video {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    z-index: 1;
    opacity: 0;
    pointer-events: none;
  }

  .tc-viewport video.tc-live-video.active {
    opacity: 1;
  }

  .tc-viewport video.tc-live-video.mirrored {
    transform: scaleX(-1);
  }

  .tc-viewport canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    z-index: 2;
    display: block;
    pointer-events: none;
  }

  .tc-live-hud {
    position: absolute;
    top: 10px;
    right: 10px;
    z-index: 4;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: var(--radius-pill);
    background: rgba(9, 9, 11, 0.8);
    border: 1px solid rgba(255, 255, 255, 0.14);
    color: #FAFAFA;
    font-size: 10.5px;
    backdrop-filter: blur(6px);
  }

  .tc-live-dot {
    width: 6.5px;
    height: 6.5px;
    border-radius: 50%;
    background: #10B981;
  }

  .tc-live-dot.rain { background: #38BDF8; }
  .tc-live-dot.love { background: #F43F5E; }
  .tc-live-dot.disco { background: #A855F7; }
  .tc-live-dot.rec {
    background: #EF4444;
    animation: rec-blink 1s ease-in-out infinite;
  }

  .tc-hud-sep { opacity: 0.45; }

  .tc-empty {
    position: relative;
    z-index: 3;
    text-align: center;
    padding: 24px 18px;
    max-width: 310px;
  }

  .tc-empty h3 {
    font-family: var(--font-display);
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -0.025em;
    color: #FAFAFA;
    margin-bottom: 6px;
  }

  .tc-empty p {
    font-size: 12.5px;
    line-height: 1.5;
    color: #A1A1AA;
    margin-bottom: 16px;
  }

  .tc-rec-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    padding-top: 4px;
  }

  .tc-rec-hint {
    font-size: 11px;
    color: var(--ink-muted);
  }

  .tc-rec-btn {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    height: 36px;
    padding: 0 16px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line-strong);
    background: var(--action-bg);
    color: var(--action-ink);
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
    transition: transform 140ms ease, background 140ms ease, opacity 140ms ease;
  }

  .tc-rec-btn:disabled {
    opacity: 0.35;
    cursor: not-allowed;
  }

  .tc-rec-btn.recording {
    background: #EF4444;
    border-color: #EF4444;
    color: #FFFFFF;
  }

  .rec-pulse {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #FFFFFF;
    animation: rec-blink 1s ease-in-out infinite;
  }

  @keyframes rec-blink {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.25; }
  }

  /* Right Column: Soundtrack + 3 AR Gesture Cards */
  .tc-side-col {
    display: flex;
    flex-direction: column;
    gap: 14px;
    min-width: 0;
  }

  .tc-sound-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 12px;
  }

  .tc-sound-player {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 12px;
    border-radius: 12px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .tc-play-btn {
    width: 42px;
    height: 42px;
    border-radius: 999px;
    border: none;
    background: var(--action-bg);
    color: var(--action-ink);
    display: grid;
    place-items: center;
    flex-shrink: 0;
    cursor: pointer;
    transition: transform 140ms ease, background 140ms ease;
  }

  .tc-play-btn:hover {
    background: var(--action-bg-hover);
    transform: scale(1.04);
  }

  .tc-sound-meta {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 7px;
  }

  .tc-track-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .tc-track-title {
    font-size: 13px;
    font-weight: 600;
    color: var(--ink);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .tc-track-state {
    font-size: 10.5px;
    color: var(--ink-muted);
    flex-shrink: 0;
  }

  .tc-track-state.playing {
    color: #10B981;
  }

  .tc-bass-track {
    width: 100%;
    height: 4px;
    border-radius: 999px;
    background: var(--track-bg);
    overflow: hidden;
  }

  .tc-bass-fill {
    width: 100%;
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #38BDF8 0%, #A855F7 55%, #F43F5E 100%);
    transform-origin: left center;
    transform: scaleX(0);
    will-change: transform;
  }

  .tc-vol-row {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--ink-muted);
  }

  .tc-vol-slider {
    flex: 1;
    accent-color: #F4F4F5;
    cursor: pointer;
    height: 4px;
  }

  .tc-vol-pct {
    font-size: 10.5px;
    min-width: 30px;
    text-align: right;
  }

  .tc-sound-err {
    margin-top: 8px;
    font-size: 11.5px;
    color: var(--err);
  }

  .tc-side-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 12px;
  }

  .tc-side-sub {
    margin-top: 3px;
    font-size: 12px;
    color: var(--ink-muted);
  }

  .tc-auto-btn {
    height: 28px;
    padding: 0 11px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-size: 11px;
    font-weight: 600;
    cursor: pointer;
    flex-shrink: 0;
    transition: background 140ms ease, color 140ms ease, border-color 140ms ease;
  }

  .tc-auto-btn.active {
    background: var(--action-bg);
    border-color: transparent;
    color: var(--action-ink);
  }

  .tc-fx-cards {
    display: flex;
    flex-direction: column;
    gap: 9px;
  }

  .tc-fx-card {
    width: 100%;
    text-align: left;
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 12px 13px;
    border-radius: 12px;
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink);
    cursor: pointer;
    transition: border-color 150ms ease, background 150ms ease, transform 150ms ease;
  }

  .tc-fx-card:hover {
    border-color: var(--line-strong);
    transform: translateY(-1px);
  }

  .tc-fx-card.active {
    border-color: var(--fx-accent);
    background: color-mix(in srgb, var(--fx-accent) 10%, var(--bg-nested));
  }

  .tc-fx-emoji {
    width: 40px;
    height: 40px;
    border-radius: 10px;
    background: var(--bg-surface);
    border: 1px solid var(--line-subtle);
    display: grid;
    place-items: center;
    font-size: 20px;
    flex-shrink: 0;
  }

  .tc-fx-body {
    flex: 1;
    min-width: 0;
  }

  .tc-fx-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .tc-fx-top strong {
    font-family: var(--font-display);
    font-size: 14px;
    font-weight: 700;
    color: var(--ink);
  }

  .tc-fx-state {
    padding: 2px 7px;
    border-radius: var(--radius-pill);
    background: var(--bg-surface);
    border: 1px solid var(--line);
    font-size: 10px;
    color: var(--ink-secondary);
  }

  .tc-fx-state.live {
    border-color: var(--fx-accent);
    color: var(--fx-accent);
  }

  .tc-fx-gesture {
    display: block;
    margin-top: 2px;
    font-size: 11px;
    color: var(--ink-muted);
  }

  .tc-fx-desc {
    margin-top: 4px;
    font-size: 12px;
    line-height: 1.45;
    color: var(--ink-secondary);
  }

  @media (prefers-reduced-motion: reduce) {
    .tc-live-dot.rec,
    .rec-pulse {
      animation: none;
    }
  }

  @media (max-width: 1080px) {
    .trend-grid {
      grid-template-columns: 1fr;
    }
  }

  @media (max-width: 680px) {
    .tc-seg-btn,
    .tc-pill,
    .tc-rec-btn,
    .tc-auto-btn {
      min-height: 38px;
    }
    .tc-viewport.portrait {
      max-width: 100%;
    }
  }
</style>
