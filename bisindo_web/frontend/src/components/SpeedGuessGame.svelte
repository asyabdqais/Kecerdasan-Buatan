<script>
  import { onDestroy } from 'svelte';
  import { fade } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import { playPopSound } from '../lib/audio.js';
  import HandCanvas from './HandCanvas.svelte';
  import ObsidianCard from './ObsidianCard.svelte';
  import ClickSpark from './ClickSpark.svelte';
  import CountUp from './CountUp.svelte';
  import DecryptedText from './DecryptedText.svelte';
  import Magnet from './Magnet.svelte';
  import Particles from './Particles.svelte';
  import Icon from './Icon.svelte';

  const BEST_KEY = 'isyarat_tebak_kilat_best_v1';
  const DURATION_SEC = 30;

  let { onPracticeLetter = () => {} } = $props();

  let phase = $state('ready'); // 'ready' | 'playing' | 'gameover'
  let timeLeft = $state(DURATION_SEC);
  let score = $state(0);
  let streak = $state(0);
  let maxStreak = $state(0);
  let correctCount = $state(0);
  let totalAnswered = $state(0);
  let bestScore = $state(loadBest());
  let isNewBest = $state(false);
  let muted = $state(false);

  let targetGuide = $state(null);
  let options = $state([]);
  let feedback = $state(null); // { letter, correct, answer }
  let missedLetters = $state([]);

  let timerId = 0;
  let lastTick = 0;

  const guides = $derived(app.bootstrap?.guides || []);
  const combo = $derived(streak >= 10 ? 4 : streak >= 6 ? 3 : streak >= 3 ? 2 : 1);
  const feverActive = $derived(phase === 'playing' && streak >= 3);
  const timePct = $derived(Math.max(0, Math.min(100, (timeLeft / DURATION_SEC) * 100)));
  const timeTone = $derived(timeLeft <= 5 ? 'err' : timeLeft <= 10 ? 'warn' : 'ok');
  const accuracyPct = $derived(totalAnswered > 0 ? Math.round((correctCount / totalAnswered) * 100) : 0);

  const rankTitle = $derived(
    score >= 1600
      ? 'Master Geometri BISINDO'
      : score >= 800
        ? 'Pembaca Isyarat Kilat'
        : 'Penjelajah Abjad BISINDO'
  );

  function loadBest() {
    try {
      return Math.max(0, Number(localStorage.getItem(BEST_KEY) || 0));
    } catch (_) {
      return 0;
    }
  }

  function saveBest(val) {
    try {
      localStorage.setItem(BEST_KEY, String(val));
    } catch (_) {}
  }

  function nextQuestion(excludeLabel = null) {
    if (guides.length < 4) return;
    const pool = excludeLabel ? guides.filter((g) => g.label !== excludeLabel) : guides;
    const chosen = pool[Math.floor(Math.random() * pool.length)] || guides[0];
    const distractors = guides
      .filter((g) => g.label !== chosen.label)
      .sort(() => Math.random() - 0.5)
      .slice(0, 3)
      .map((g) => g.label);
    targetGuide = chosen;
    options = [chosen.label, ...distractors].sort(() => Math.random() - 0.5);
  }

  function startGame() {
    if (guides.length < 4) {
      app.notify('Data panduan 128-D belum termuat.');
      return;
    }
    clearInterval(timerId);
    score = 0;
    streak = 0;
    maxStreak = 0;
    correctCount = 0;
    totalAnswered = 0;
    missedLetters = [];
    isNewBest = false;
    feedback = null;
    timeLeft = DURATION_SEC;
    phase = 'playing';
    nextQuestion();

    lastTick = performance.now();
    timerId = window.setInterval(() => {
      const now = performance.now();
      const dt = (now - lastTick) / 1000;
      lastTick = now;
      timeLeft = Math.max(0, timeLeft - dt);
      if (timeLeft <= 0) {
        finishGame();
      }
    }, 50);
  }

  function finishGame() {
    clearInterval(timerId);
    timerId = 0;
    phase = 'gameover';
    if (score > bestScore) {
      bestScore = score;
      saveBest(score);
      isNewBest = true;
    }
  }

  function pickOption(letter) {
    if (phase !== 'playing' || !targetGuide) return;
    totalAnswered += 1;
    const answer = targetGuide.label;
    const ok = letter === answer;

    if (ok) {
      streak += 1;
      if (streak > maxStreak) maxStreak = streak;
      correctCount += 1;
      const mult = streak >= 10 ? 4 : streak >= 6 ? 3 : streak >= 3 ? 2 : 1;
      score += 100 * mult;
      if (!muted) playPopSound('correct', streak);
    } else {
      streak = 0;
      timeLeft = Math.max(0, timeLeft - 1.5);
      if (!missedLetters.includes(answer)) missedLetters = [...missedLetters, answer];
      if (!muted) playPopSound('wrong');
    }

    feedback = { letter, correct: ok, answer };
    const prev = answer;
    window.setTimeout(() => {
      if (phase === 'playing') {
        feedback = null;
        nextQuestion(prev);
      }
    }, ok ? 200 : 420);
  }

  function handleKeydown(e) {
    if (phase !== 'playing') return;
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA') return;
    const idx = Number(e.key) - 1;
    if (idx >= 0 && idx < options.length) {
      e.preventDefault();
      pickOption(options[idx]);
    }
  }

  onDestroy(() => {
    clearInterval(timerId);
  });
</script>

<svelte:window onkeydown={handleKeydown} />

<section class="rail-band speed-wrap" in:fade={{ duration: 150 }}>
  <ObsidianCard mode="static" prism={feverActive} padding="26px 28px" className="speed-card">
    <!-- Top Arcade HUD Bar -->
    <div class="speed-hud">
      <div class="hud-stats">
        <div class="hud-stat">
          <span class="label-xs">Skor</span>
          <strong class="mono hud-val">{score}</strong>
        </div>
        <div class="hud-stat">
          <span class="label-xs">Rekor</span>
          <strong class="mono hud-val muted">{bestScore}</strong>
        </div>
        <div class="hud-stat">
          <span class="label-xs">Combo</span>
          <strong class="mono hud-val" class:ok={combo >= 2} class:amber={combo >= 3}>
            ×{combo} <small>({streak})</small>
          </strong>
        </div>
        <div class="hud-stat">
          <span class="label-xs">Waktu</span>
          <strong class="mono hud-val {timeTone}">{timeLeft.toFixed(1)}s</strong>
        </div>
      </div>

      <div style="display:flex;align-items:center;gap:8px;">
        {#if feverActive}
          <span class="tag tag-accent">FEVER ×{combo}</span>
        {/if}
        <button
          type="button"
          class="btn btn-ghost btn-sm"
          onclick={() => (muted = !muted)}
          aria-label={muted ? 'Aktifkan suara' : 'Bisukan suara'}
          title={muted ? 'Aktifkan suara' : 'Bisukan suara'}
        >
          <Icon name={muted ? 'volume-x' : 'volume'} size={13} />
        </button>
        {#if phase === 'playing'}
          <button type="button" class="btn btn-sm" onclick={startGame}>Ulangi</button>
        {/if}
      </div>
    </div>

    <!-- Countdown Progress Track -->
    <div class="time-track" aria-label="Sisa waktu">
      <div class="time-fill {timeTone}" style="width:{timePct}%"></div>
    </div>

    {#if phase === 'ready'}
      <div class="speed-center">
        <h2 class="speed-title">Tebak Kilat 30 Detik</h2>
        <p class="speed-desc">
          Amati kerangka 128-D tangan BISINDO yang muncul lalu pilih 1 dari 4 huruf secepat mungkin. Bangun streak beruntun hingga <strong>×4 Combo</strong> — gunakan klik atau tombol keyboard <code>1–4</code>.
        </p>
        <Magnet padding={36} strength={5.5}>
          <button type="button" class="btn btn-ink" onclick={startGame}>
            <Icon name="zap" size={14} />
            <span>Mulai Tebak Kilat 30s</span>
            <Icon name="arrow-right" size={14} />
          </button>
        </Magnet>
      </div>

    {:else if phase === 'playing' && targetGuide}
      <div class="speed-arena">
        <div class="speed-canvas-box">
          <HandCanvas
            features={targetGuide.medoid_features}
            width={640}
            height={400}
            subtitle={`TEBAK HURUF INI (${targetGuide.hands} TANGAN)`}
            light={app.theme === 'light'}
          />
          {#if feedback}
            <div class="speed-flash" class:ok={feedback.correct} class:err={!feedback.correct} transition:fade={{ duration: 100 }}>
              {feedback.correct ? `✓ Tepat! Huruf ${feedback.answer}` : `✗ Itu huruf ${feedback.answer} (-1.5s)`}
            </div>
          {/if}
        </div>

        <div class="speed-right">
          <div class="label-xs" style="margin-bottom:10px;">Pilih Huruf (atau tekan 1–4)</div>
          <div class="opt-grid">
            {#each options as opt, i}
              <ClickSpark
                sparkColor={feedback && opt === feedback.answer ? '#10B981' : '#F4F4F5'}
                sparkRadius={20}
                className="opt-spark"
              >
                <button
                  type="button"
                  class="opt-btn"
                  class:is-ok={feedback && opt === feedback.answer}
                  class:is-err={feedback && !feedback.correct && opt === feedback.letter}
                  disabled={Boolean(feedback)}
                  onclick={() => pickOption(opt)}
                >
                  <span class="opt-key mono">{i + 1}</span>
                  <span class="opt-char">{opt}</span>
                </button>
              </ClickSpark>
            {/each}
          </div>
          <p class="mono" style="font-size:11px;color:var(--ink-muted);margin-top:14px;">
            Benar: +100 × Combo · Salah: -1.5s &amp; reset streak
          </p>
        </div>
      </div>

    {:else if phase === 'gameover'}
      <div class="speed-gameover">
        {#if isNewBest}
          <div class="go-particles" aria-hidden="true">
            <Particles count={36} color="rgba(16, 185, 129, 0.7)" linkColor="rgba(56, 189, 248, 0.2)" speed={0.5} />
          </div>
        {/if}

        <div class="go-inner">
          {#if isNewBest}
            <span class="tag tag-ok" style="margin-bottom:10px;">Rekor Pribadi Baru!</span>
          {/if}
          <h2 class="go-rank">
            <DecryptedText text={rankTitle} speed={26} />
          </h2>
          <div class="go-score tabular">
            <CountUp to={score} decimals={0} delay={80} />
          </div>
          <div class="go-metrics mono">
            <span>Tepat: <strong>{correctCount}/{totalAnswered}</strong> ({accuracyPct}%)</span>
            <span>·</span>
            <span>Max Streak: <strong>{maxStreak}</strong></span>
            <span>·</span>
            <span>Rekor: <strong>{bestScore}</strong></span>
          </div>

          {#if missedLetters.length > 0}
            <div class="go-missed">
              <span class="label-xs">Perlu Dilatih:</span>
              {#each missedLetters.slice(0, 5) as ml}
                <button type="button" class="btn btn-sm mono" onclick={() => onPracticeLetter(ml)}>
                  Latih {ml} →
                </button>
              {/each}
            </div>
          {/if}

          <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin-top:20px;">
            <Magnet padding={30} strength={5.5}>
              <button type="button" class="btn btn-ink" onclick={startGame}>
                <span>Main Lagi</span>
              </button>
            </Magnet>
          </div>
        </div>
      </div>
    {/if}
  </ObsidianCard>
</section>

<style>
  .speed-wrap { padding-bottom: 36px; }

  .speed-hud {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 14px;
    margin-bottom: 14px;
  }

  .hud-stats {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 20px;
  }

  .hud-stat {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .hud-val {
    font-size: 18px;
    font-weight: 700;
    color: var(--ink);
  }

  .hud-val small { font-size: 11px; color: var(--ink-muted); font-weight: 500; }
  .hud-val.muted { color: var(--ink-secondary); }
  .hud-val.ok { color: var(--ok); }
  .hud-val.warn, .hud-val.amber { color: var(--accent-text); }
  .hud-val.err { color: var(--err); }

  .time-track {
    width: 100%;
    height: 5px;
    border-radius: var(--radius-pill);
    background: var(--track-bg);
    overflow: hidden;
    margin-bottom: 22px;
  }

  .time-fill {
    height: 100%;
    border-radius: var(--radius-pill);
    background: var(--ok);
    transition: width 70ms linear, background 200ms ease;
  }

  .time-fill.warn { background: var(--warn); }
  .time-fill.err { background: var(--err); }

  .speed-center {
    text-align: center;
    padding: 40px 16px;
  }

  .speed-title {
    font-family: var(--font-display);
    font-size: clamp(26px, 3vw, 34px);
    font-weight: 800;
    letter-spacing: -0.03em;
    color: var(--ink);
    margin-bottom: 10px;
  }

  .speed-desc {
    max-width: 520px;
    margin: 0 auto 24px auto;
    font-size: 14px;
    line-height: 1.6;
    color: var(--ink-secondary);
  }

  .speed-arena {
    display: grid;
    grid-template-columns: 1.15fr 0.85fr;
    gap: 24px;
    align-items: center;
  }

  .speed-canvas-box {
    position: relative;
    aspect-ratio: 16 / 10;
    border-radius: 12px;
    border: 1px solid var(--line);
    background: var(--bg-stage);
    overflow: hidden;
  }

  .speed-flash {
    position: absolute;
    bottom: 12px;
    left: 50%;
    transform: translateX(-50%);
    padding: 6px 14px;
    border-radius: var(--radius-pill);
    font-size: 12px;
    font-weight: 600;
    white-space: nowrap;
    background: rgba(9, 9, 11, 0.88);
    border: 1px solid var(--line);
  }

  .speed-flash.ok { border-color: var(--ok-border); color: var(--ok); }
  .speed-flash.err { border-color: var(--err-border); color: var(--err); }

  .opt-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
  }

  :global(.opt-spark) {
    width: 100%;
    display: block !important;
  }

  .opt-btn {
    position: relative;
    width: 100%;
    height: 92px;
    border-radius: 14px;
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink);
    display: grid;
    place-items: center;
    cursor: pointer;
    transition: border-color 140ms ease, background 140ms ease, transform 150ms var(--ease);
  }

  .opt-btn:hover:not(:disabled) {
    border-color: var(--line-strong);
    background: var(--bg-hover);
    transform: translateY(-2px);
  }

  .opt-btn:active:not(:disabled) { transform: scale(0.97); }
  .opt-btn.is-ok { border-color: var(--ok); background: var(--ok-bg); color: var(--ok); }
  .opt-btn.is-err { border-color: var(--err); background: var(--err-bg); color: var(--err); }

  .opt-key {
    position: absolute;
    top: 10px;
    left: 12px;
    font-size: 11px;
    color: var(--ink-muted);
  }

  .opt-char {
    font-family: var(--font-display);
    font-size: 36px;
    font-weight: 800;
    letter-spacing: -0.03em;
  }

  .speed-gameover {
    position: relative;
    overflow: hidden;
    border-radius: 12px;
    padding: 40px 20px;
    text-align: center;
  }

  .go-particles {
    position: absolute;
    inset: 0;
    pointer-events: none;
    z-index: 0;
  }

  .go-inner {
    position: relative;
    z-index: 2;
  }

  .go-rank {
    font-family: var(--font-display);
    font-size: clamp(24px, 3vw, 32px);
    font-weight: 800;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .go-score {
    font-family: var(--font-display);
    font-size: 56px;
    font-weight: 800;
    letter-spacing: -0.04em;
    color: var(--ok);
    margin: 8px 0;
  }

  .go-metrics {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    gap: 10px;
    font-size: 12.5px;
    color: var(--ink-secondary);
  }

  .go-missed {
    margin-top: 18px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    gap: 8px;
  }

  @media (max-width: 900px) {
    .speed-arena { grid-template-columns: 1fr; }
  }
</style>
