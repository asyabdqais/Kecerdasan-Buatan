<script>
  import { onDestroy } from 'svelte';
  import { fade, fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { app } from '../lib/store.svelte.js';
  import { apiPredict, apiTestSample } from '../lib/api.js';
  import {
    ensureMediaPipe,
    extractFeatures128,
    drawMediaPipeSkeleton,
    drawGhostPoseOverlay,
    detectImageFile,
  } from '../lib/mediapipe.js';
  import { playChime } from '../lib/audio.js';
  import Icon from '../components/Icon.svelte';
  import HandCanvas from '../components/HandCanvas.svelte';
  import PageHeader from '../components/PageHeader.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import TiltedCard from '../components/TiltedCard.svelte';
  import StarBorder from '../components/StarBorder.svelte';
  import SplitText from '../components/SplitText.svelte';
  import SpeedGuessGame from '../components/SpeedGuessGame.svelte';
  import { reveal } from '../lib/reveal.js';

  let mode = $state('practice'); // 'practice' | 'pairs' | 'quiz' | 'speed'
  let selectedLetter = $state('A');
  let selectedPairIdx = $state(0);
  let pairSlot = $state(0); // 0 = pair[0], 1 = pair[1]
  let confirmReset = $state(false);

  // Visual XAI + Ghost Pose Coaching Controls
  let showXaiOverlay = $state(true);
  let showGhostOverlay = $state(true);
  let liveFingers = $state([]);

  // Quiz 3-state machine: 'ready' | 'playing' | 'summary'
  let quizType = $state('letters'); // 'letters' (5 random) | 'word' (VALID_WORDS)
  let quizWord = $state('');
  let quizPhase = $state('ready');
  let quizQuestions = $state([]);
  let quizIndex = $state(0);
  let quizResults = $state([]);
  let quizHintOpen = $state(false);

  // Camera & Evaluation
  let cameraActive = $state(false);
  let hasPreviewPhoto = $state(false);
  let liveTone = $state('idle');
  let liveStatusText = $state('Arahkan tangan ke kamera sesuai target...');
  let holdPct = $state(0);
  let evalResult = $state(null);

  let videoEl = $state(null);
  let canvasEl = $state(null);
  let fileInputEl = $state(null);

  let stream = null;
  let rafId = null;
  let inferInFlight = false;
  let lastInfer = 0;
  let holdStart = 0;
  let passLock = false;
  let latestFeatures = null;
  let latestHands = 0;
  let latestXaiFingers = null;

  const guides = $derived(app.bootstrap?.guides || []);
  const guideMap = $derived(Object.fromEntries(guides.map((g) => [g.label, g])));
  const classes = $derived(app.bootstrap?.classes || []);
  const wordBank = $derived(app.bootstrap?.word_bank || ['BAIK', 'ADIK', 'BACA', 'HADIAH']);

  // Fallback jika semua kelas 100% tanpa off-diagonal error
  const confusedPairs = $derived.by(() => {
    const fromApi = app.bootstrap?.confused_pairs || app.bootstrap?.evaluation?.confused_pairs || [];
    if (fromApi.length > 0) return fromApi;
    return [
      { pair: ['B', 'H'], label: 'B ↔ H', errors: 0, diff_fingers: ['Telunjuk', 'Jari Tengah'], diff_summary: 'Bandingkan posisi jari horizontal tengah dan lengkungan telapak.' },
      { pair: ['F', 'G'], label: 'F ↔ G', errors: 0, diff_fingers: ['Telunjuk', 'Ibu Jari'], diff_summary: 'Bandingkan posisi dua jari menempel pada F vs kepalan kait G.' },
      { pair: ['C', 'L'], label: 'C ↔ L', errors: 0, diff_fingers: ['Jari Tengah', 'Jari Manis'], diff_summary: 'C melengkungkan kelima jari, sedangkan L membentuk sudut siku 90° ibu jari & telunjuk.' },
    ];
  });

  const activePair = $derived(confusedPairs[Math.min(selectedPairIdx, Math.max(0, confusedPairs.length - 1))] || null);
  const pairGuideA = $derived(activePair ? guideMap[activePair.pair[0]] || null : null);
  const pairGuideB = $derived(activePair ? guideMap[activePair.pair[1]] || null : null);

  const activeGuide = $derived(guides.find((g) => g.label === selectedLetter) || guides[0] || null);
  const activeIndex = $derived(Math.max(0, guides.findIndex((g) => g.label === selectedLetter)));
  const quizScore = $derived(quizResults.filter((r) => r.passed).length);
  const quizMissed = $derived(quizResults.filter((r) => !r.passed).map((r) => r.target));

  const ghostAllowedNow = $derived(
    showGhostOverlay && (mode === 'practice' || mode === 'pairs' || quizHintOpen)
  );

  $effect(() => {
    const launch = app.academyLaunch;
    if (!launch || classes.length === 0) return;
    if (launch.letter && classes.includes(launch.letter)) {
      selectedLetter = launch.letter;
    }
    if (launch.mode === 'quiz') {
      mode = 'quiz';
      if (launch.autoStartQuiz) startQuiz('letters');
      else quizPhase = 'ready';
    } else if (launch.mode === 'speed') {
      mode = 'speed';
    } else if (launch.mode === 'pairs') {
      mode = 'pairs';
      if (activePair) {
        pairSlot = 0;
        selectedLetter = activePair.pair[0];
      }
    } else if (launch.mode === 'practice') {
      mode = 'practice';
      quizPhase = 'ready';
    }
    app.academyLaunch = null;
  });

  onDestroy(() => {
    stopCamera();
  });

  function switchMode(next) {
    if (mode === next) return;
    stopCamera();
    mode = next;
    evalResult = null;
    liveFingers = [];
    latestXaiFingers = null;
    quizHintOpen = false;
    quizPhase = 'ready';
    showGhostOverlay = next !== 'quiz';

    if (next === 'pairs' && activePair) {
      pairSlot = 0;
      selectedLetter = activePair.pair[0];
    }
  }

  function pickConfusedPair(idx) {
    selectedPairIdx = idx;
    pairSlot = 0;
    const p = confusedPairs[idx];
    if (p) selectLetter(p.pair[0]);
  }

  function selectPairSide(slot) {
    if (!activePair) return;
    pairSlot = slot;
    selectLetter(activePair.pair[slot]);
  }

  function selectLetter(letter) {
    selectedLetter = letter;
    quizHintOpen = false;
    evalResult = null;
    liveFingers = [];
    latestXaiFingers = null;
    holdStart = 0;
    holdPct = 0;
    if (!cameraActive) {
      hasPreviewPhoto = false;
      if (canvasEl) canvasEl.getContext('2d').clearRect(0, 0, canvasEl.width, canvasEl.height);
    }
  }

  function stepLetter(delta) {
    if (classes.length === 0) return;
    const nextIdx = (activeIndex + delta + classes.length) % classes.length;
    selectLetter(classes[nextIdx]);
  }

  function handleConfirmReset() {
    app.resetMastered();
    confirmReset = false;
    app.notify('Progres penguasaan huruf direset ke 0/11.');
  }

  function startQuiz(type = quizType, allLetters = false) {
    if (classes.length === 0) return;
    quizType = type;
    if (type === 'word' && wordBank.length > 0 && !allLetters) {
      const pool = wordBank.filter((w) => w.length >= 4 && w.length <= 6);
      const chosen = (pool.length ? pool : wordBank)[Math.floor(Math.random() * (pool.length || wordBank.length))];
      quizWord = chosen;
      quizQuestions = chosen.split('');
    } else {
      quizWord = '';
      const shuffled = [...classes].sort(() => Math.random() - 0.5);
      quizQuestions = allLetters ? shuffled : shuffled.slice(0, 5);
    }
    quizIndex = 0;
    quizResults = [];
    quizPhase = 'playing';
    showGhostOverlay = false;
    selectLetter(quizQuestions[0]);
    app.notify(
      quizWord
        ? `Kuis eja kata "${quizWord}" dimulai — peragakan huruf demi huruf!`
        : `Kuis ${quizQuestions.length} huruf dimulai — peragakan tanpa contekan!`
    );
  }

  function launchFullQuizFromGrid() {
    mode = 'quiz';
    startQuiz('letters', true);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function toggleQuizGhost() {
    if (mode === 'quiz') {
      if (!ghostAllowedNow) {
        quizHintOpen = true;
        showGhostOverlay = true;
      } else {
        showGhostOverlay = false;
      }
    } else {
      showGhostOverlay = !showGhostOverlay;
    }
  }

  function recordQuizStep(entry) {
    quizResults = [...quizResults, entry];
    quizIndex += 1;
    if (quizIndex < quizQuestions.length) {
      const nextTarget = quizQuestions[quizIndex];
      setTimeout(() => {
        if (quizPhase === 'playing') selectLetter(nextTarget);
      }, 850);
    } else {
      quizPhase = 'summary';
      stopCamera();
    }
  }

  function skipQuizQuestion() {
    if (quizPhase !== 'playing') return;
    recordQuizStep({ target: selectedLetter, predicted: 'Dilewati', passed: false, skipped: true });
  }

  function practiceLetterFromSummary(letter) {
    mode = 'practice';
    quizPhase = 'ready';
    showGhostOverlay = true;
    selectLetter(letter);
  }

  async function startCamera() {
    stopCamera();
    try {
      const landmarker = await ensureMediaPipe('VIDEO', (msg) => app.notify(msg));
      const media = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 400 }, facingMode: 'user' },
        audio: false,
      });
      stream = media;
      videoEl.srcObject = media;
      await videoEl.play();

      cameraActive = true;
      hasPreviewPhoto = false;
      holdStart = 0;
      holdPct = 0;
      passLock = false;
      liveTone = 'idle';
      liveStatusText = `Arahkan tangan ke kamera untuk huruf ${selectedLetter}...`;

      const loop = (now) => {
        if (!stream || !videoEl || !canvasEl) return;
        const ctx = canvasEl.getContext('2d');
        if (videoEl.videoWidth > 0 && (canvasEl.width !== videoEl.videoWidth || canvasEl.height !== videoEl.videoHeight)) {
          canvasEl.width = videoEl.videoWidth;
          canvasEl.height = videoEl.videoHeight;
        }

        ctx.save();
        ctx.translate(canvasEl.width, 0);
        ctx.scale(-1, 1);
        ctx.drawImage(videoEl, 0, 0, canvasEl.width, canvasEl.height);
        ctx.restore();

        const res = landmarker.detectForVideo(videoEl, now);
        const hands = res.landmarks || [];

        if (ghostAllowedNow && activeGuide?.ghost_landmarks) {
          drawGhostPoseOverlay(
            ctx,
            canvasEl.width,
            canvasEl.height,
            activeGuide.ghost_landmarks,
            hands,
            true,
            activeGuide.label
          );
        }

        if (hands.length > 0) {
          drawMediaPipeSkeleton(ctx, canvasEl.width, canvasEl.height, hands, true, {
            showXai: showXaiOverlay,
            xaiFingers: latestXaiFingers,
          });
          const feat128 = extractFeatures128(hands);
          latestFeatures = feat128;
          latestHands = hands.length;

          if (!inferInFlight && !passLock && now - lastInfer >= 200) {
            lastInfer = now;
            inferInFlight = true;
            const target = selectedLetter;
            apiPredict(feat128, hands.length, app.activeModel, target)
              .then((out) => {
                if (!stream || passLock) return;
                latestXaiFingers = out.xai?.fingers || null;
                liveFingers = out.xai?.fingers || [];

                const oodFail = Boolean(out.ood_detail?.is_ood || out.ood?.status === 'ANOMALY');
                const matched = out.prediction === target && out.hand_valid && !oodFail;
                if (matched) {
                  if (!holdStart) holdStart = now;
                  const ratio = Math.min(1, (now - holdStart) / 900);
                  holdPct = Math.round(ratio * 100);
                  liveTone = 'ok';
                  liveStatusText = `Tepat (${out.prediction} · ${out.confidence.toFixed(0)}%) — tahan sebentar...`;

                  if (ratio >= 1) {
                    passLock = true;
                    holdStart = 0;
                    holdPct = 100;
                    applyEvaluation(out, target);
                    setTimeout(() => {
                      passLock = false;
                      holdPct = 0;
                    }, 1100);
                  }
                } else {
                  holdStart = 0;
                  holdPct = 0;
                  const guide = guides.find((g) => g.label === target);
                  if (guide && hands.length !== guide.hands) {
                    liveTone = 'warn';
                    liveStatusText = `Huruf ${target} butuh ${guide.hands} tangan (terdeteksi ${hands.length}).`;
                  } else if (out.ood_detail?.is_ood) {
                    liveTone = 'warn';
                    liveStatusText = out.ood_detail.message_id;
                  } else {
                    liveTone = 'idle';
                    liveStatusText = `Terbaca ${out.prediction} (${out.confidence.toFixed(0)}%) — target: ${target}.`;
                  }
                }
              })
              .catch(() => {})
              .finally(() => {
                inferInFlight = false;
              });
          }
        } else {
          holdStart = 0;
          holdPct = 0;
          latestFeatures = null;
          latestHands = 0;
          latestXaiFingers = null;
          liveFingers = [];
          liveTone = 'idle';
          liveStatusText = `Arahkan tangan ke kamera untuk huruf ${selectedLetter}...`;
        }

        rafId = requestAnimationFrame(loop);
      };
      rafId = requestAnimationFrame(loop);
    } catch (err) {
      console.error(err);
      app.notify('Kamera latihan tidak dapat diakses. Gunakan Unggah Foto atau Simulasi.');
    }
  }

  function stopCamera() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    cameraActive = false;
    holdStart = 0;
    holdPct = 0;
    passLock = false;
  }

  function applyEvaluation(result, target) {
    const passed =
      result.prediction === target &&
      result.hand_valid &&
      !result.ood_detail?.is_ood &&
      result.ood.status !== 'ANOMALY';
    evalResult = { passed, target, result };
    liveFingers = result.xai?.fingers || [];
    latestXaiFingers = result.xai?.fingers || null;

    if (passed) {
      app.markMastered(target);
      playChime(880, 0.11);

      // Di mode Pasangan Rawan Tertukar, otomatis bergantian ke huruf pasangan berikutnya
      if (mode === 'pairs' && activePair) {
        const nextSlot = pairSlot === 0 ? 1 : 0;
        const nextLetter = activePair.pair[nextSlot];
        setTimeout(() => {
          if (mode === 'pairs') {
            pairSlot = nextSlot;
            selectedLetter = nextLetter;
            holdStart = 0;
            holdPct = 0;
            app.notify(`Bagus! Sekarang bandingkan dengan huruf "${nextLetter}".`);
          }
        }, 900);
      }
    } else {
      playChime(320, 0.12);
    }

    if (mode === 'quiz' && quizPhase === 'playing') {
      recordQuizStep({ target, predicted: result.prediction, passed, skipped: false });
    }
  }

  async function captureNow() {
    if (!latestFeatures) {
      app.notify('Belum ada tangan terdeteksi di kamera.');
      return;
    }
    const out = await apiPredict(latestFeatures, latestHands, app.activeModel, selectedLetter);
    applyEvaluation(out, selectedLetter);
  }

  async function handlePhotoUpload(e) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const targetCanvas = cameraActive ? null : canvasEl;
      if (targetCanvas) hasPreviewPhoto = true;
      const det = await detectImageFile(file, targetCanvas);
      if (!det.features) {
        app.notify('Tidak ada tangan terdeteksi pada foto.');
        return;
      }
      const out = await apiPredict(det.features, det.hands, app.activeModel, selectedLetter);
      if (targetCanvas && det.rawHands?.length && showXaiOverlay) {
        drawMediaPipeSkeleton(
          targetCanvas.getContext('2d'),
          targetCanvas.width,
          targetCanvas.height,
          det.rawHands,
          false,
          { showXai: true, xaiFingers: out.xai?.fingers || null }
        );
      }
      applyEvaluation(out, selectedLetter);
    } catch (err) {
      console.error(err);
      app.notify('Gagal memproses foto.');
    }
  }

  async function testSimulated(useTarget) {
    try {
      const payload = await apiTestSample(app.activeModel, useTarget ? selectedLetter : null, selectedLetter);
      applyEvaluation(payload.result, selectedLetter);
    } catch (_) {
      app.notify('Gagal memuat sampel uji.');
    }
  }
</script>

<div>
  <PageHeader
    title="Belajar & Kuis BISINDO"
    subtitle={`Latih ketepatan posisi tiap jari dengan Ghost Pose + pewarnaan XAI real-time, bedah pasangan huruf rawan tertukar, atau uji hafalan lewat kuis — ${app.mastered.length}/${classes.length || 11} huruf dikuasai.`}
    background="particles"
    titleEffect="split"
  >
    {#snippet actions()}
      <div class="tabs" role="tablist">
        <button class="tab-btn" class:active={mode === 'practice'} onclick={() => switchMode('practice')}>Latihan Terbimbing</button>
        <button class="tab-btn" class:active={mode === 'pairs'} onclick={() => switchMode('pairs')}>Fokus Rawan Tertukar</button>
        <button class="tab-btn" class:active={mode === 'quiz'} onclick={() => switchMode('quiz')}>Kuis &amp; Eja Kata</button>
        <button class="tab-btn" class:active={mode === 'speed'} onclick={() => switchMode('speed')}>Tebak Kilat 30s</button>
      </div>
    {/snippet}
  </PageHeader>

  <input bind:this={fileInputEl} type="file" accept="image/*" hidden onchange={handlePhotoUpload} />

  <!-- ==================== MODE TEBAK KILAT 30s ==================== -->
  {#if mode === 'speed'}
    <SpeedGuessGame onPracticeLetter={(ltr) => practiceLetterFromSummary(ltr)} />

  <!-- ==================== MODE KUIS: READY SCREEN ==================== -->
  {:else if mode === 'quiz' && quizPhase === 'ready'}
    <section class="rail-band" in:fade={{ duration: 150 }}>
      <ObsidianCard mode="interactive" prism={true} padding="56px 32px" className="quiz-center-card">
        <span class="label-xs" style="color:var(--accent-text);">Kuis Hafalan &amp; Eja Kata · VALID_WORDS</span>
        <h2 class="ready-title">
          <SplitText text="Uji ingatan BISINDO tanpa contekan." splitBy="words" delay={55} />
        </h2>
        <p class="ready-desc">
          Pilih kuis 5 huruf acak atau eja kata Bahasa Indonesia dari kamus BISINDO. Tahan tiap gestur di kamera selama 0.9s — pewarnaan jari XAI dan Ghost Pose siap membantu bila butuh petunjuk.
        </p>

        <div class="quiz-mode-picker">
          <button
            type="button"
            class="qm-pill"
            class:active={quizType === 'letters'}
            onclick={() => (quizType = 'letters')}
          >
            5 Huruf Acak (A–L)
          </button>
          <button
            type="button"
            class="qm-pill"
            class:active={quizType === 'word'}
            onclick={() => (quizType = 'word')}
          >
            Eja Kata ({wordBank.length} Kata)
          </button>
        </div>

        <div style="display:flex;gap:12px;justify-content:center;align-items:center;flex-wrap:wrap;">
          <StarBorder color="#10B981" speed="4.5s" onclick={() => startQuiz(quizType)}>
            <span>{quizType === 'word' ? 'Mulai Kuis Eja Kata' : 'Mulai Kuis 5 Huruf'}</span>
            <Icon name="arrow-right" size={14} />
          </StarBorder>
          <button class="btn" onclick={() => switchMode('practice')}>Pelajari Huruf Dulu</button>
        </div>
      </ObsidianCard>
    </section>

  <!-- ==================== MODE KUIS: SUMMARY SCORECARD ==================== -->
  {:else if mode === 'quiz' && quizPhase === 'summary'}
    {@const pct = Math.round((quizScore / Math.max(1, quizQuestions.length)) * 100)}
    <section class="rail-band" in:fade={{ duration: 160 }}>
      <ObsidianCard mode="interactive" padding="56px 32px" className="quiz-center-card">
        <span class="label-xs">
          {quizWord ? `Ringkasan Kuis Kata "${quizWord}"` : `Ringkasan Hasil Kuis (${quizQuestions.length} Soal)`}
        </span>
        <div class="summary-score tabular">{quizScore} / {quizQuestions.length} <span class="summary-pct">({pct}%)</span></div>
        <p class="summary-verdict">
          {#if quizScore === quizQuestions.length}
            Sempurna! Semua {quizQuestions.length} huruf berhasil diperagakan dengan tepat.
          {:else if quizScore >= Math.ceil(quizQuestions.length * 0.6)}
            Hasil bagus. Klik huruf yang masih meleset di bawah untuk melatihnya dengan Ghost Pose + XAI.
          {:else}
            Terus berlatih dengan panduan Ghost Pose dan pewarnaan jari XAI.
          {/if}
        </p>

        <div class="review-row">
          {#each quizResults as item}
            <button
              class="review-chip"
              class:pass={item.passed}
              class:fail={!item.passed}
              onclick={() => practiceLetterFromSummary(item.target)}
              title={`Klik untuk berlatih huruf ${item.target}`}
            >
              <strong>{item.target}</strong>
              <span>{item.passed ? '✓ Tepat' : item.skipped ? '— Dilewati' : `✗ Terbaca ${item.predicted}`}</span>
            </button>
          {/each}
        </div>

        <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap;">
          {#if quizMissed.length > 0}
            <button class="btn btn-ink" onclick={() => practiceLetterFromSummary(quizMissed[0])}>
              <span>Latih Huruf {quizMissed[0]} Sekarang</span>
              <Icon name="arrow-right" size={14} />
            </button>
          {/if}
          <button class="btn" class:btn-ink={quizMissed.length === 0} onclick={() => startQuiz(quizType)}>Ulangi Kuis Baru</button>
        </div>
      </ObsidianCard>
    </section>

  <!-- ==================== ACTIVE WORKSPACE (Practice OR Confusable Pairs OR Quiz Playing) ==================== -->
  {:else}
    {#if mode === 'pairs'}
      <div class="pairs-bar-wrap rail-band">
        <ObsidianCard mode="static" padding="14px 20px">
          <div class="pairs-bar-inner">
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
              <span class="label-xs">Pasangan Teratas dari Confusion Matrix OOF:</span>
              <div class="pair-pills">
                {#each confusedPairs as p, idx}
                  <button
                    type="button"
                    class="pair-pill mono"
                    class:active={selectedPairIdx === idx}
                    onclick={() => pickConfusedPair(idx)}
                  >
                    <span>{p.label}</span>
                    {#if p.errors > 0}
                      <small>{p.errors}× tertukar</small>
                    {/if}
                  </button>
                {/each}
              </div>
            </div>
            <span class="mono" style="font-size:11px;color:var(--ink-muted);">
              Otomatis bergantian setelah lulus 0.9s
            </span>
          </div>
        </ObsidianCard>
      </div>
    {/if}

    {#if mode === 'quiz' && quizPhase === 'playing'}
      <div class="quiz-bar-wrap rail-band">
        <ObsidianCard mode="static" padding="16px 22px 18px 22px">
          <div class="quiz-bar-top-clean">
            <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
              {#if quizWord}
                <span style="font-weight:700;">Kata:</span>
                <div class="word-progress-pills">
                  {#each quizQuestions as ch, idx}
                    <span
                      class="wp-char mono"
                      class:done={idx < quizResults.length && quizResults[idx].passed}
                      class:miss={idx < quizResults.length && !quizResults[idx].passed}
                      class:now={idx === quizIndex}
                    >
                      {ch}
                    </span>
                  {/each}
                </div>
              {:else}
                <span style="font-weight:600;">Soal {Math.min(quizIndex + 1, quizQuestions.length)} dari {quizQuestions.length}</span>
              {/if}
              <span class="tag tag-ok tabular">Skor: {quizScore} / {quizQuestions.length}</span>
            </div>
            <div style="display:flex;gap:8px;">
              <button class="btn btn-sm" onclick={skipQuizQuestion}>Lewati</button>
              <button class="btn btn-ghost btn-sm" onclick={() => startQuiz(quizType)}>Acak Baru</button>
            </div>
          </div>
          <div class="quiz-pips-clean">
            {#each quizQuestions as _, i}
              <span
                class="pip"
                class:pass={i < quizResults.length && quizResults[i].passed}
                class:fail={i < quizResults.length && !quizResults[i].passed}
                class:current={i === quizIndex}
              ></span>
            {/each}
          </div>
        </ObsidianCard>
      </div>
    {/if}

    <section class="trainer-split rail-band">
      <!-- Left: Target Guide (Practice) OR Side-by-Side Pair Comparison (Pairs) OR Exam Card (Quiz) -->
      <ObsidianCard mode="interactive" prism={mode === 'quiz' && quizPhase === 'playing'} padding="24px">
        {#if mode === 'pairs' && activePair && pairGuideA && pairGuideB}
          <div class="pane-head">
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
              <span class="pane-title">Bandingkan {activePair.label}</span>
              {#if activePair.errors > 0}
                <span class="tag tag-warn tabular">{activePair.errors}× error OOF</span>
              {/if}
            </div>
            <div class="tabs">
              <button type="button" class="tab-btn" class:active={pairSlot === 0} onclick={() => selectPairSide(0)}>
                Latih {pairGuideA.label}
              </button>
              <button type="button" class="tab-btn" class:active={pairSlot === 1} onclick={() => selectPairSide(1)}>
                Latih {pairGuideB.label}
              </button>
            </div>
          </div>

          <!-- Side-by-Side Medoid A vs Medoid B -->
          <div class="pair-compare-grid">
            <button
              type="button"
              class="pair-card"
              class:active={pairSlot === 0}
              onclick={() => selectPairSide(0)}
            >
              <div class="pair-card-head">
                <span class="pair-char">{pairGuideA.label}</span>
                <span class="tag {pairSlot === 0 ? 'tag-ok' : ''}" style="font-size:10.5px;">
                  {pairSlot === 0 ? 'Target Aktif' : `${pairGuideA.hands}T`}
                </span>
              </div>
              <div class="pair-thumb">
                <HandCanvas features={pairGuideA.medoid_features} width={300} height={220} />
              </div>
              <p class="pair-tip">{pairGuideA.tip}</p>
            </button>

            <button
              type="button"
              class="pair-card"
              class:active={pairSlot === 1}
              onclick={() => selectPairSide(1)}
            >
              <div class="pair-card-head">
                <span class="pair-char">{pairGuideB.label}</span>
                <span class="tag {pairSlot === 1 ? 'tag-ok' : ''}" style="font-size:10.5px;">
                  {pairSlot === 1 ? 'Target Aktif' : `${pairGuideB.hands}T`}
                </span>
              </div>
              <div class="pair-thumb">
                <HandCanvas features={pairGuideB.medoid_features} width={300} height={220} />
              </div>
              <p class="pair-tip">{pairGuideB.tip}</p>
            </button>
          </div>

          <!-- Highlighted Finger Differences -->
          <div class="pair-diff-box">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
              <span class="label-xs">Perbedaan Jari Kunci:</span>
              {#each activePair.diff_fingers || [] as df}
                <span class="tag tag-accent">{df}</span>
              {/each}
            </div>
            <p style="font-size:12.5px;color:var(--ink-secondary);line-height:1.5;">
              {activePair.diff_summary}
            </p>
          </div>
        {:else}
          {#if mode === 'quiz' && quizPhase === 'playing'}
            <div class="quiz-card-progress" aria-label="Progres Kuis">
              <div
                class="quiz-card-progress-fill"
                style="width:{Math.min(100, (quizResults.length / Math.max(1, quizQuestions.length)) * 100)}%"
              ></div>
            </div>
          {/if}

          <div class="pane-head">
            <div style="display:flex;align-items:center;gap:10px;">
              <span class="pane-title">Target Huruf: {selectedLetter}</span>
              {#if activeGuide}
                <span class="tag tag-accent">{activeGuide.hands} Tangan</span>
              {/if}
              {#if mode === 'practice' && app.mastered.includes(selectedLetter)}
                <span class="tag tag-ok">✓ Dikuasai</span>
              {/if}
            </div>
            {#if mode === 'quiz'}
              <button
                class="btn btn-ghost btn-sm"
                onclick={() => {
                  quizHintOpen = !quizHintOpen;
                  if (quizHintOpen) showGhostOverlay = true;
                }}
              >
                <Icon name="eye" size={13} />
                <span>{quizHintOpen ? 'Tutup Petunjuk' : 'Buka Petunjuk'}</span>
              </button>
            {/if}
          </div>

          {#if mode === 'quiz' && !quizHintOpen}
            {#key `${quizIndex}-${selectedLetter}`}
              <div class="quiz-prompt" in:fly={{ x: 24, duration: 200, easing: cubicOut }}>
                <span class="label-xs">
                  {quizWord ? `Eja Kata "${quizWord}" · Huruf #${quizIndex + 1}` : 'Peragakan Tanpa Contekan'}
                </span>
                <div class="prompt-glyph">{selectedLetter}</div>
                <p class="prompt-sub">
                  Gunakan <strong>{activeGuide?.hands || 1} tangan</strong>. Tunjukkan gestur huruf <strong>{selectedLetter}</strong> ke kamera selama 0.9s, atau unggah foto.
                </p>
                <button
                  class="btn btn-sm"
                  onclick={() => {
                    quizHintOpen = true;
                    showGhostOverlay = true;
                  }}
                >
                  Butuh Petunjuk &amp; Ghost Pose?
                </button>
              </div>
            {/key}
          {:else if activeGuide}
            {#key selectedLetter}
              <div in:fly={{ x: 16, duration: 200, easing: cubicOut }}>
                <div class="guide-frame">
                  <HandCanvas
                    features={activeGuide.medoid_features}
                    width={640}
                    height={400}
                    subtitle={`GEOMETRI IDEAL HURUF ${activeGuide.label} (${activeGuide.hands} TANGAN)`}
                  />
                </div>
                <div class="callout" style="margin-top:16px;">
                  <strong>Panduan Posisi:</strong> {activeGuide.tip}
                </div>
              </div>
            {/key}
          {/if}

          {#if mode === 'practice'}
            <div class="nav-row">
              <button class="btn btn-ghost btn-sm" onclick={() => stepLetter(-1)}>
                <Icon name="chevron-left" size={13} />
                <span>Sebelumnya</span>
              </button>
              <span class="mono" style="font-size:11.5px;color:var(--ink-muted);">{activeIndex + 1} / {guides.length || 11}</span>
              <button class="btn btn-ghost btn-sm" onclick={() => stepLetter(1)}>
                <span>Berikutnya</span>
                <Icon name="chevron-right" size={13} />
              </button>
            </div>
          {/if}
        {/if}
      </ObsidianCard>

      <!-- Right: Live Interactive Camera Trainer + Ghost Pose + Visual XAI Finger Coaching -->
      <ObsidianCard mode="static" padding="24px">
        <div class="pane-head">
          <span class="pane-title">
            {mode === 'quiz'
              ? 'Jawab Target Kuis'
              : mode === 'pairs'
                ? `Latih Target: Huruf ${selectedLetter}`
                : 'Peragakan & Uji Langsung'}
          </span>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <button
              type="button"
              class="coach-switch"
              class:on={showXaiOverlay}
              onclick={() => (showXaiOverlay = !showXaiOverlay)}
              title="Warnai rantai jari real-time sesuai ketepatan XAI"
            >
              <span class="cs-dot" class:on={showXaiOverlay}></span>
              <span>XAI Jari</span>
            </button>
            <button
              type="button"
              class="coach-switch"
              class:on={ghostAllowedNow}
              onclick={toggleQuizGhost}
              title="Tampilkan Ghost Pose centroid huruf target di kamera"
            >
              <span class="cs-dot cyan" class:on={ghostAllowedNow}></span>
              <span>Ghost Pose</span>
            </button>
            {#if evalResult}
              <span class="tag {evalResult.passed ? 'tag-ok' : 'tag-err'}">
                {evalResult.passed ? 'Tepat' : `Terbaca: ${evalResult.result.prediction}`}
              </span>
            {/if}
          </div>
        </div>

        <div class="cam-stage">
          <video bind:this={videoEl} playsinline muted></video>
          <canvas bind:this={canvasEl} width="640" height="400"></canvas>
          <div class="hold-bar"><div class="hold-fill" style="width:{holdPct}%"></div></div>

          {#if !cameraActive && !hasPreviewPhoto}
            <div class="cam-empty">
              <h3>Uji langsung dengan kamera</h3>
              <p>Ikuti panduan Ghost Pose dan pewarnaan jari XAI, lalu tahan gestur tepat 0.9s agar dinilai lulus.</p>
              <button class="pill-cta" onclick={startCamera}>
                <span class="pill-cta-badge"><Icon name="camera" size={12} /></span>
                <span>Aktifkan Kamera Latihan</span>
                <Icon name="chevron-right" size={14} />
              </button>
            </div>
          {/if}
        </div>

        {#if cameraActive}
          <div class="live-bar" class:ok={liveTone === 'ok'} class:warn={liveTone === 'warn'}>
            <span>{liveStatusText}</span>
            <div style="display:flex;gap:6px;flex-shrink:0;">
              <button class="btn btn-ink btn-sm" onclick={captureNow}>Periksa</button>
              <button class="btn btn-danger btn-sm" onclick={stopCamera}>Matikan</button>
            </div>
          </div>
        {/if}

        {#if liveFingers.length > 0}
          <div class="live-finger-strip" transition:fade={{ duration: 140 }}>
            {#each liveFingers as f}
              <span class="lf-chip {f.status}" title={f.tip}>
                <i class="lf-dot"></i>
                <span>{f.label}</span>
                <span class="mono">{Math.round(f.score)}%</span>
              </span>
            {/each}
          </div>
        {/if}

        <div class="method-row">
          {#if !cameraActive && hasPreviewPhoto}
            <button class="btn btn-ink btn-sm" onclick={startCamera}>
              <Icon name="camera" size={13} />
              <span>Buka Kamera</span>
            </button>
          {/if}
          <button class="btn btn-sm" onclick={() => fileInputEl?.click()}>
            <Icon name="upload" size={13} />
            <span>Unggah Foto</span>
          </button>
          {#if mode !== 'quiz'}
            <button class="btn btn-sm" onclick={() => testSimulated(true)}>Contoh Benar (Simulasi)</button>
          {/if}
          <button class="btn btn-sm" onclick={() => testSimulated(false)}>Uji Sampel Acak</button>
        </div>

        {#if evalResult}
          <div class="eval-card" class:pass={evalResult.passed} class:fail={!evalResult.passed} in:fade={{ duration: 140 }}>
            <div class="eval-card-top">
              <strong>
                {evalResult.passed
                  ? `Tepat! Huruf ${evalResult.target} dinilai benar.`
                  : `Belum tepat — target ${evalResult.target}, terbaca ${evalResult.result.prediction}.`}
              </strong>
              <span class="mono" style="font-size:12.5px;">{evalResult.result.confidence.toFixed(1)}%</span>
            </div>
            <p class="eval-tip">{evalResult.result.xai.coaching_tip}</p>
          </div>

          <div class="label-xs" style="margin-bottom:10px;">Kesesuaian Per Jari (XAI)</div>
          <div class="meter-list">
            {#each evalResult.result.xai.regions as r}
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
        {:else}
          <p style="font-size:13px;color:var(--ink-muted);">
            Aktifkan kamera latihan dengan Ghost Pose + Overlay XAI untuk melihat rantai jari berubah hijau secara langsung saat gestur tepat.
          </p>
        {/if}
      </ObsidianCard>
    </section>
  {/if}

  <!-- ==================== SYMMETRICAL 6×2 CATALOG (11 LETTERS + 12TH QUIZ/RESET UTILITY TILE) ==================== -->
  {#if mode === 'practice'}
    <section class="catalog rail-band">
      <div class="catalog-head">
        <span class="pane-title">Kamus Medoid 11 Abjad Statis (A–L)</span>
        <span class="mono" style="font-size:11.5px;color:var(--ink-muted);">
          {app.mastered.length}/{classes.length || 11} dikuasai · Klik huruf untuk berlatih
        </span>
      </div>
      <div class="catalog-grid">
        {#each guides as g, idx}
          {@const isMastered = app.mastered.includes(g.label)}
          <div use:reveal={{ delay: (idx % 6) * 45 }}>
            <TiltedCard
              rotateAmplitude={9}
              scaleOnHover={1.035}
              padding="14px"
              className="cat-card-obsidian {selectedLetter === g.label ? 'selected' : ''}"
              onclick={() => { selectLetter(g.label); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
            >
              {#if isMastered}
                <span class="mastered-dot" title="Sudah dikuasai">✓</span>
              {/if}
              <div class="cat-thumb">
                <HandCanvas features={g.medoid_features} width={220} height={165} />
              </div>
              <div class="cat-foot">
                <span class="cat-letter">{g.label}</span>
                <span class="tag {g.hands === 1 ? 'tag-ok' : ''}" style="font-size:10.5px;padding:2px 8px;">{g.hands}T</span>
              </div>
            </TiltedCard>
          </div>
        {/each}

        <!-- 12th Symmetrical Utility Tile (Quiz CTA + Inline Confirm Reset Progress) -->
        <div class="cat-utility-tile" use:reveal={{ delay: 220 }}>
          <div class="cat-util-top">
            <span class="label-xs">Evaluasi Hafalan</span>
            <span class="mono" style="font-size:11px;color:var(--ok);">{app.mastered.length}/11</span>
          </div>

          <button type="button" class="cat-util-cta" onclick={launchFullQuizFromGrid}>
            <span>Uji Kuis 11 Huruf</span>
            <Icon name="arrow-right" size={14} />
          </button>

          <div class="cat-util-reset">
            {#if confirmReset}
              <div class="reset-confirm-row">
                <span>Reset 0/11?</span>
                <button type="button" class="rc-yes" onclick={handleConfirmReset}>Ya</button>
                <button type="button" class="rc-no" onclick={() => (confirmReset = false)}>Batal</button>
              </div>
            {:else}
              <button
                type="button"
                class="reset-link"
                disabled={app.mastered.length === 0}
                onclick={() => (confirmReset = true)}
              >
                <Icon name="rotate-ccw" size={11} />
                <span>Reset Progres</span>
              </button>
            {/if}
          </div>
        </div>
      </div>
    </section>
  {/if}
</div>

<style>
  :global(.quiz-center-card) { text-align: center; }

  .pairs-bar-wrap { margin-bottom: 18px; }

  .pairs-bar-inner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
  }

  .pair-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .pair-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 12px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: border-color 140ms ease, color 140ms ease, background 140ms ease;
  }

  .pair-pill small {
    font-size: 10px;
    font-weight: 500;
    color: var(--accent-text);
  }

  .pair-pill.active {
    border-color: var(--accent);
    background: var(--accent-soft);
    color: var(--ink);
  }

  .pair-compare-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-bottom: 14px;
  }

  .pair-card {
    padding: 12px;
    border-radius: 12px;
    border: 1px solid var(--line);
    background: var(--bg-nested);
    text-align: left;
    color: var(--ink);
    cursor: pointer;
    transition: border-color 150ms ease, transform 150ms ease;
  }

  .pair-card:hover { border-color: var(--line-strong); transform: translateY(-1px); }
  .pair-card.active { border-color: var(--ok); background: rgba(16, 185, 129, 0.05); }

  .pair-card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
  }

  .pair-char {
    font-family: var(--font-display);
    font-size: 26px;
    font-weight: 800;
    line-height: 1;
  }

  .pair-thumb {
    aspect-ratio: 4 / 3;
    border-radius: 9px;
    border: 1px solid var(--line-subtle);
    background: var(--bg-stage);
    overflow: hidden;
    margin-bottom: 8px;
  }

  .pair-tip {
    font-size: 11.5px;
    line-height: 1.45;
    color: var(--ink-secondary);
  }

  .pair-diff-box {
    padding: 12px 14px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--accent-border);
  }

  .quiz-mode-picker {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line);
    margin-bottom: 22px;
  }

  .qm-pill {
    height: 32px;
    padding: 0 16px;
    border: none;
    border-radius: var(--radius-pill);
    background: transparent;
    color: var(--ink-secondary);
    font-size: 12.5px;
    font-weight: 500;
    cursor: pointer;
    transition: background 150ms ease, color 150ms ease;
  }

  .qm-pill.active {
    background: var(--action-bg);
    color: var(--action-ink);
    font-weight: 600;
  }

  .word-progress-pills { display: inline-flex; align-items: center; gap: 4px; }

  .wp-char {
    width: 26px;
    height: 26px;
    border-radius: 6px;
    display: inline-grid;
    place-items: center;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    font-size: 12px;
    font-weight: 700;
    color: var(--ink-muted);
  }

  .wp-char.now { border-color: var(--accent); color: var(--accent-text); background: var(--accent-soft); }
  .wp-char.done { border-color: var(--ok-border); color: var(--ok); background: var(--ok-bg); }
  .wp-char.miss { border-color: var(--err-border); color: var(--err); background: var(--err-bg); }

  .quiz-bar-wrap { margin-bottom: 18px; }

  .quiz-bar-top-clean {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 12px;
  }

  .quiz-pips-clean { display: flex; gap: 6px; }

  .pip {
    flex: 1;
    height: 6px;
    border-radius: var(--radius-pill);
    background: var(--track-bg);
    transition: background 240ms var(--ease);
  }

  .pip.current { background: var(--accent); }
  .pip.pass { background: var(--ok); }
  .pip.fail { background: var(--err); }

  .quiz-card-progress {
    width: 100%;
    height: 4px;
    border-radius: var(--radius-pill);
    background: var(--track-bg);
    overflow: hidden;
    margin-bottom: 16px;
  }

  .quiz-card-progress-fill {
    height: 100%;
    border-radius: var(--radius-pill);
    background: var(--ok);
    transition: width 360ms cubic-bezier(0.16, 1, 0.3, 1);
  }

  .trainer-split {
    display: grid;
    grid-template-columns: 1fr 1.08fr;
    gap: 20px;
  }

  .ready-title {
    font-family: var(--font-display);
    font-size: clamp(28px, 3.6vw, 40px);
    font-weight: 800;
    line-height: 1.08;
    letter-spacing: -0.035em;
    margin: 12px 0 12px 0;
    color: var(--ink);
  }

  .ready-desc {
    max-width: 500px;
    margin: 0 auto 22px auto;
    font-size: 14.5px;
    color: var(--ink-secondary);
    line-height: 1.6;
  }

  .summary-score {
    font-family: var(--font-display);
    font-size: 56px;
    font-weight: 800;
    letter-spacing: -0.035em;
    font-variant-numeric: tabular-nums;
    margin: 10px 0 10px 0;
    color: var(--ink);
  }

  .summary-pct { font-family: var(--font-sans); font-size: 24px; color: var(--ink-muted); }

  .summary-verdict {
    max-width: 460px;
    margin: 0 auto 24px auto;
    font-size: 14px;
    color: var(--ink-secondary);
  }

  .review-row {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 8px;
    margin-bottom: 28px;
  }

  .review-chip {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 8px 15px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--ink);
    cursor: pointer;
    transition: border-color var(--t-fast) var(--ease);
  }

  .review-chip:hover { border-color: var(--line-strong); }
  .review-chip.pass { background: var(--ok-bg); border-color: var(--ok-border); color: var(--ok); }
  .review-chip.fail { background: var(--err-bg); border-color: var(--err-border); color: var(--err); }

  .pane-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 16px;
  }

  .pane-title {
    font-size: 15px;
    font-weight: 600;
    letter-spacing: -0.01em;
    color: var(--ink);
  }

  .coach-switch {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 26px;
    padding: 0 10px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-size: 11px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color 150ms ease, color 150ms ease;
  }

  .coach-switch.on { border-color: var(--line-strong); color: var(--ink); }

  .cs-dot {
    width: 6.5px;
    height: 6.5px;
    border-radius: 50%;
    background: var(--neutral-bar);
  }

  .cs-dot.on { background: var(--ok); }
  .cs-dot.cyan.on { background: #38BDF8; }

  .guide-frame {
    aspect-ratio: 16 / 10;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: var(--bg-stage);
    overflow: hidden;
  }

  .quiz-prompt {
    aspect-ratio: 16 / 10;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: var(--bg-nested);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 28px;
    gap: 10px;
  }

  .prompt-glyph {
    font-family: var(--font-display);
    font-size: 86px;
    font-weight: 800;
    line-height: 0.92;
    letter-spacing: -0.04em;
    color: var(--ink);
  }

  .prompt-sub {
    max-width: 340px;
    font-size: 13px;
    color: var(--ink-secondary);
    line-height: 1.55;
  }

  .nav-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 16px;
  }

  /* Camera Stage */
  .cam-stage {
    position: relative;
    aspect-ratio: 16 / 10;
    background: var(--bg-stage);
    border: 1px solid var(--line);
    border-radius: 12px;
    overflow: hidden;
    display: grid;
    place-items: center;
    margin-bottom: 14px;
  }

  .cam-stage video { display: none; }
  .cam-stage canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
  }

  .hold-bar {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 4px;
    background: rgba(255, 255, 255, 0.1);
    z-index: 6;
  }

  .hold-fill {
    height: 100%;
    background: var(--ok);
    transition: width 120ms linear;
  }

  .cam-empty {
    position: relative;
    z-index: 3;
    text-align: center;
    max-width: 360px;
    padding: 24px;
  }

  .cam-empty h3 {
    font-family: var(--font-display);
    font-size: 22px;
    font-weight: 700;
    letter-spacing: -0.025em;
    color: #FAFAFA;
    margin-bottom: 6px;
  }

  .cam-empty p {
    font-size: 12.5px;
    color: rgba(244, 244, 245, 0.62);
    margin-bottom: 18px;
  }

  .live-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 14px;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    border-radius: var(--radius-nested);
    font-size: 12.5px;
    color: var(--ink-secondary);
    margin-bottom: 10px;
  }

  .live-bar.ok { background: var(--ok-bg); border-color: var(--ok-border); color: var(--ok); }
  .live-bar.warn { background: var(--warn-bg); border-color: var(--warn-border); color: var(--accent-text); }

  .live-finger-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-bottom: 12px;
  }

  .lf-chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 9px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    font-size: 11px;
    color: var(--ink-secondary);
  }

  .lf-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }

  .lf-chip.optimal { border-color: var(--ok-border); color: var(--ok); }
  .lf-chip.optimal .lf-dot { background: #10B981; }
  .lf-chip.warning { border-color: var(--warn-border); color: var(--accent-text); }
  .lf-chip.warning .lf-dot { background: #F59E0B; }
  .lf-chip.error { border-color: var(--err-border); color: var(--err); }
  .lf-chip.error .lf-dot { background: #EF4444; }

  .method-row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }

  .eval-card {
    padding: 14px 16px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: var(--bg-nested);
    margin-bottom: 16px;
  }

  .eval-card.pass { background: var(--ok-bg); border-color: var(--ok-border); }
  .eval-card.fail { background: var(--err-bg); border-color: var(--err-border); }

  .eval-card-top {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 5px;
    font-size: 13.5px;
  }

  .eval-tip { font-size: 12.5px; color: var(--ink-secondary); line-height: 1.5; }

  /* Symmetrical 6×2 Catalog Grid */
  .catalog { padding-bottom: 36px; }

  .catalog-head {
    padding: 6px 0 14px 0;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }

  .catalog-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 14px;
  }

  :global(.cat-card-obsidian) {
    width: 100%;
    text-align: left;
    cursor: pointer;
    transition: border-color var(--t-fast) var(--ease), transform var(--t-base) var(--ease);
  }

  :global(.cat-card-obsidian:hover) {
    transform: translateY(-2px);
    border-color: var(--line-strong);
  }

  :global(.cat-card-obsidian.selected) { border-color: var(--accent); }
  :global(.cat-card-obsidian.selected) .cat-letter { color: var(--accent-text); }

  .mastered-dot {
    position: absolute;
    top: 10px;
    right: 10px;
    width: 22px;
    height: 22px;
    border-radius: var(--radius-pill);
    display: grid;
    place-items: center;
    background: var(--ok);
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 600;
    z-index: 2;
  }

  .cat-thumb {
    aspect-ratio: 4 / 3;
    background: var(--bg-stage);
    border-radius: var(--radius-nested);
    border: 1px solid var(--line-subtle);
    overflow: hidden;
    margin-bottom: 12px;
  }

  .cat-foot { display: flex; align-items: baseline; justify-content: space-between; }

  .cat-letter {
    font-family: var(--font-display);
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.025em;
    line-height: 1;
    color: var(--ink);
  }

  /* 12th Symmetrical Utility Tile */
  .cat-utility-tile {
    padding: 16px;
    border-radius: var(--radius-card);
    background: var(--bg-surface);
    border: 1px dashed rgba(255, 255, 255, 0.14);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 12px;
    transition: border-color 160ms var(--ease);
  }

  :global([data-theme="light"]) .cat-utility-tile {
    border-color: rgba(9, 9, 11, 0.18);
  }

  .cat-utility-tile:hover { border-color: var(--line-strong); }

  .cat-util-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .cat-util-cta {
    width: 100%;
    padding: 12px 14px;
    border-radius: 12px;
    border: none;
    background: var(--action-bg);
    color: var(--action-ink);
    font-family: var(--font-display);
    font-size: 13px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    cursor: pointer;
    transition: background 150ms ease, transform 150ms ease;
  }

  .cat-util-cta:hover { background: var(--action-bg-hover); transform: translateY(-1px); }

  .cat-util-reset {
    display: flex;
    justify-content: center;
    padding-top: 4px;
    border-top: 1px solid var(--line-subtle);
  }

  .reset-link {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    border: none;
    background: transparent;
    color: var(--ink-muted);
    font-size: 11.5px;
    cursor: pointer;
    padding: 2px 6px;
    border-radius: 6px;
    transition: color 140ms ease;
  }

  .reset-link:hover:not(:disabled) { color: var(--err); }
  .reset-link:disabled { opacity: 0.35; cursor: not-allowed; }

  .reset-confirm-row {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    color: var(--ink-secondary);
  }

  .rc-yes,
  .rc-no {
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10.5px;
    font-weight: 600;
    cursor: pointer;
  }

  .rc-yes { background: var(--err-bg); border-color: var(--err-border); color: var(--err); }
  .rc-no { background: var(--bg-nested); color: var(--ink-secondary); }

  @media (max-width: 1200px) {
    .catalog-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  }

  @media (max-width: 1020px) {
    .trainer-split { grid-template-columns: 1fr; }
  }

  @media (max-width: 720px) {
    .catalog-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .pair-compare-grid { grid-template-columns: 1fr; }
  }
</style>
