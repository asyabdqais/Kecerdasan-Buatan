<script>
  import { onMount } from 'svelte';
  import { fade } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import Icon from '../components/Icon.svelte';
  import Squares from '../components/Squares.svelte';
  import SpotlightCard from '../components/SpotlightCard.svelte';
  import BlurText from '../components/BlurText.svelte';
  import CountUp from '../components/CountUp.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import LetterPhotoGuide from '../components/LetterPhotoGuide.svelte';
  import BalloonPopGame from '../components/BalloonPopGame.svelte';
  import ContributorsSection from '../components/ContributorsSection.svelte';
  import { reveal } from '../lib/reveal.js';

  let selectedLetter = $state('A');
  let commandText = $state('');
  let heroMounted = $state(false);
  let heroEl = $state(null);
  let allowParallax = false;
  let heroRect = null;
  let pxPending = 0;
  let pyPending = 0;
  let parallaxRaf = 0;

  const isDark = $derived(app.theme === 'dark');
  const guides = $derived(app.bootstrap?.guides || []);
  const classes = $derived(app.bootstrap?.classes || ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'K', 'L']);
  const activeGuide = $derived(guides.find((g) => g.label === selectedLetter) || guides[0] || null);
  const ev = $derived(app.bootstrap?.evaluation || null);
  const cvProto = $derived(ev?.cv_protocol || app.bootstrap?.cv_protocol || null);
  const totalSamples = $derived(ev?.dataset?.total_samples ?? cvProto?.n_samples ?? 0);

  const primaryKey = $derived(ev?.primary_model || 'SVM');
  const primaryModel = $derived(ev?.models?.[primaryKey] || ev?.models?.SVM || null);
  const primaryModelName = $derived(primaryModel?.name || 'SVM Linear');
  const primaryAcc = $derived(primaryModel?.oof_accuracy ?? primaryModel?.test_accuracy ?? 0);
  const primaryCorrect = $derived(cvProto?.oof_correct ?? primaryModel?.oof_correct ?? 0);
  const primaryTotal = $derived(cvProto?.oof_total ?? primaryModel?.oof_total ?? 0);
  const cvBadge = $derived(cvProto?.loso_active ? 'LOSO + 5-Fold' : (cvProto?.short_badge || '5-Fold OOF'));
  const cvModeSub = $derived(
    cvProto?.loso_active
      ? `${cvProto.n_subjects} subjek · LOSO & 5-Fold`
      : cvProto
        ? '5-Fold & LOSO'
        : ''
  );

  const rankedModels = $derived.by(() => {
    const models = ev?.models;
    if (!models) return [];
    const meta = {
      SVM: { short: 'S', name: 'SVM Linear', avatarBg: '#10B981', darkText: false },
      KNN: { short: 'K', name: 'KNN (K=1)', avatarBg: '#38BDF8', darkText: true },
    };
    return ['SVM', 'KNN']
      .filter((k) => models[k])
      .map((k) => ({ id: k, ...meta[k], acc: models[k].oof_accuracy ?? models[k].test_accuracy }))
      .sort((a, b) => b.acc - a.acc);
  });

  const f1Breakdown = $derived.by(() => {
    const b = ev?.stability_buckets?.[primaryKey] || ev?.stability_buckets?.SVM;
    if (b) {
      return {
        strong: b.optimal?.pct ?? 0,
        mid: b.stabil?.pct ?? 0,
        low: b.perlu_latih?.pct ?? 0,
        strongCount: b.optimal?.count ?? 0,
        midCount: b.stabil?.count ?? 0,
        lowCount: b.perlu_latih?.count ?? 0,
        total: b.total_classes ?? 11,
      };
    }
    const map = ev?.per_class_f1?.[primaryKey] || ev?.per_class_f1?.SVM;
    if (!map) {
      return { strong: 0, mid: 0, low: 0, strongCount: 0, midCount: 0, lowCount: 0, total: 11 };
    }
    const vals = Object.values(map);
    const total = Math.max(1, vals.length);
    const strongCount = vals.filter((v) => v >= 90).length;
    const midCount = vals.filter((v) => v >= 75 && v < 90).length;
    const lowCount = vals.filter((v) => v < 75).length;
    const strong = Math.round((strongCount / total) * 100);
    const mid = Math.round((midCount / total) * 100);
    const low = Math.max(0, 100 - strong - mid);
    return { strong, mid, low, strongCount, midCount, lowCount, total };
  });

  const PILLARS = [
    {
      num: '01',
      title: 'Penerjemah',
      desc: 'Baca isyarat lewat kamera, rangkai kata, lalu ucapkan.',
      cta: 'Buka Penerjemah',
      action: () => app.navigate('studio'),
    },
    {
      num: '02',
      title: 'Belajar & Kuis',
      desc: 'Latih posisi jari dengan Ghost Pose dan kuis cepat.',
      cta: 'Mulai Kuis 5 Soal',
      action: () => app.navigate('academy', { mode: 'quiz', autoStartQuiz: true }),
    },
    {
      num: '03',
      title: 'Uji Massal',
      desc: 'Evaluasi banyak foto sekaligus dan unduh laporan CSV.',
      cta: 'Buka Uji Massal',
      action: () => app.navigate('batch'),
    },
    {
      num: '04',
      title: 'Evaluasi & PCA',
      desc: 'Pantau klaster 2D dan performa KNN & SVM Linear.',
      cta: 'Lihat Evaluasi',
      action: () => app.navigate('evaluation'),
    },
  ];

  onMount(() => {
    const mqMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const mqDesktop = window.matchMedia('(min-width: 1080px) and (pointer: fine)');

    const resetParallax = () => {
      if (heroEl) {
        heroEl.style.setProperty('--px', '0');
        heroEl.style.setProperty('--py', '0');
      }
    };

    const syncParallax = () => {
      allowParallax = !mqMotion.matches && mqDesktop.matches;
      heroRect = null;
      if (!allowParallax) resetParallax();
    };

    const invalidateRect = () => { heroRect = null; };

    syncParallax();
    mqMotion.addEventListener('change', syncParallax);
    mqDesktop.addEventListener('change', syncParallax);
    window.addEventListener('resize', invalidateRect, { passive: true });
    window.addEventListener('scroll', invalidateRect, { passive: true });
    heroEl?.addEventListener('pointermove', handleHeroPointerMove, { passive: true });
    heroEl?.addEventListener('pointerleave', handleHeroPointerLeave, { passive: true });

    const frame = requestAnimationFrame(() => {
      heroMounted = true;
    });

    return () => {
      cancelAnimationFrame(frame);
      if (parallaxRaf) cancelAnimationFrame(parallaxRaf);
      mqMotion.removeEventListener('change', syncParallax);
      mqDesktop.removeEventListener('change', syncParallax);
      window.removeEventListener('resize', invalidateRect);
      window.removeEventListener('scroll', invalidateRect);
      heroEl?.removeEventListener('pointermove', handleHeroPointerMove);
      heroEl?.removeEventListener('pointerleave', handleHeroPointerLeave);
    };
  });

  function flushHeroParallax() {
    parallaxRaf = 0;
    if (!heroEl) return;
    heroEl.style.setProperty('--px', pxPending.toFixed(3));
    heroEl.style.setProperty('--py', pyPending.toFixed(3));
  }

  function handleHeroPointerMove(e) {
    if (!allowParallax || !heroEl || e.pointerType === 'touch') return;
    if (!heroRect) heroRect = heroEl.getBoundingClientRect();
    const nx = ((e.clientX - heroRect.left) / Math.max(1, heroRect.width) - 0.5) * 2;
    const ny = ((e.clientY - heroRect.top) / Math.max(1, heroRect.height) - 0.5) * 2;
    pxPending = Math.max(-1, Math.min(1, nx));
    pyPending = Math.max(-1, Math.min(1, ny));
    if (!parallaxRaf) {
      parallaxRaf = requestAnimationFrame(flushHeroParallax);
    }
  }

  function handleHeroPointerLeave() {
    heroRect = null;
    pxPending = 0;
    pyPending = 0;
    if (!parallaxRaf) {
      parallaxRaf = requestAnimationFrame(flushHeroParallax);
    }
  }

  function decimalPlaces(val) {
    const str = String(val);
    const dot = str.indexOf('.');
    if (dot === -1) return 1;
    return Math.min(2, str.length - dot - 1);
  }

  function handleHeroCommand(e) {
    e.preventDefault();
    const q = commandText.trim();
    if (!q) {
      app.navigate('studio', { action: 'camera' });
      return;
    }
    const upper = q.toUpperCase();
    const letterMatch = upper.match(/^(?:HURUF\s+)?([A-L])$/);
    if (letterMatch && classes.includes(letterMatch[1])) {
      selectedLetter = letterMatch[1];
      app.navigate('academy', { mode: 'practice', letter: selectedLetter });
      return;
    }
    const lower = q.toLowerCase();
    if (lower.includes('kuis') || lower.includes('quiz')) {
      app.navigate('academy', { mode: 'quiz', autoStartQuiz: true });
    } else if (lower.includes('trend') || lower.includes('luka') || lower.includes('tiktok')) {
      app.navigate('studio', { action: 'trendcam' });
    } else if (lower.includes('latih') || lower.includes('akademi')) {
      app.navigate('academy', { mode: 'practice', letter: selectedLetter });
    } else if (lower.includes('balon') || lower.includes('game') || lower.includes('main')) {
      document.getElementById('balloon-game')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (lower.includes('teks') || lower.includes('tulis') || lower.includes('sign')) {
      app.navigate('studio', { action: 'text2sign' });
    } else if (lower.includes('simulasi') || lower.includes('sim')) {
      app.navigate('studio', { action: 'sim' });
    } else if (lower.includes('batch') || lower.includes('massal')) {
      app.navigate('batch');
    } else if (lower.includes('pca')) {
      app.navigate('pca');
    } else if (lower.includes('eval') || lower.includes('matrix') || lower.includes('benchmark')) {
      app.navigate('evaluation');
    } else if (lower.includes('tim') || lower.includes('kontributor') || lower.includes('team')) {
      document.getElementById('tim-kontributor')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else {
      app.navigate('studio', { action: 'camera' });
    }
  }
</script>

<div in:fade={{ duration: 180 }}>
  <!-- ==================== OBSIDIAN MOTION HERO ==================== -->
  <section
    bind:this={heroEl}
    aria-label="Hero Isyarat BISINDO"
    class="hero-stage"
    class:hero-mounted={heroMounted}
  >
    <!-- Layer 1: React Bits <Squares /> + Breathing Ambient Radial Glow + Open Vignette + Bottom Fade -->
    <div class="squares-backdrop" aria-hidden="true">
      <div class="squares-tilt">
        <Squares
          direction="diagonal"
          speed={0.5}
          squareSize={54}
          borderColor={isDark ? 'rgba(255, 255, 255, 0.11)' : 'rgba(9, 9, 11, 0.09)'}
          hoverFillColor={isDark ? 'rgba(255, 255, 255, 0.09)' : 'rgba(9, 9, 11, 0.07)'}
          hoverStrokeColor={isDark ? 'rgba(255, 255, 255, 0.24)' : 'rgba(9, 9, 11, 0.22)'}
        />
      </div>
      <div class="ambient-glow"></div>
      <div class="squares-vignette"></div>
      <div class="hero-bottom-fade"></div>
    </div>

    <!-- Layer 2: Hero Layout (pointer-events: none on empty wrappers so cursor hits <Squares />) -->
    <div class="hero-container">
      <div class="hero-layout">
        <!-- LEFT FLANKING 3D SPOTLIGHT WIDGETS -->
        <div class="widget-col widget-col-left">
          <!-- Widget 1: KPI Metric Card + Anchored Hand-Drawn Callout -->
          <div class="card-entrance enter-tl">
            <div class="sketch-callout sc-tl" aria-hidden="true">
              <span class="hand-note sketch-label">Akurasi Real-time</span>
              <svg class="sketch-svg" width="76" height="34" viewBox="0 0 76 34" fill="none">
                <path
                  class="sketch-path sp-1"
                  d="M70 6 C 48 4, 26 10, 10 28"
                  stroke="var(--callout-stroke)"
                  stroke-width="1.35"
                  stroke-linecap="round"
                />
                <path
                  class="sketch-head sp-1"
                  d="M17 27 L9 29 L11 21"
                  stroke="var(--callout-stroke)"
                  stroke-width="1.35"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </div>
            <div class="card-parallax" style="--dx:-14px; --dy:-10px;">
              <div class="card-float float-a">
                <SpotlightCard
                  spotlightColor={isDark ? 'rgba(255, 255, 255, 0.07)' : 'rgba(9, 9, 11, 0.045)'}
                  borderGlowColor={isDark ? 'rgba(255, 255, 255, 0.24)' : 'rgba(9, 9, 11, 0.2)'}
                  className="hero-widget-card hero-tilt-left"
                >
                  <div class="w-head">
                    <div class="w-source">
                      <span class="w-source-icon" aria-hidden="true">
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                          <circle cx="12" cy="12" r="8" />
                          <path d="M12 4v16M4 12h16" opacity="0.55" />
                        </svg>
                      </span>
                      <span class="w-title">{primaryModelName}</span>
                    </div>
                    <span class="tag tag-ok">{cvBadge}</span>
                  </div>

                  <div class="w-kpi tabular">
                    {#if ev}
                      <CountUp to={primaryAcc} decimals={decimalPlaces(primaryAcc)} suffix="%" delay={380} />
                    {:else}
                      —
                    {/if}
                  </div>
                  <p class="w-sub tabular">
                    {#if ev}
                      {primaryCorrect}/{primaryTotal} sampel OOF tepat · {cvModeSub}
                    {:else}
                      Memuat evaluasi lintas-validasi...
                    {/if}
                  </p>

                  <div class="meter-track" style="margin-top:16px;">
                    <div
                      class="meter-fill ok bar-grow"
                      style="width:{Math.min(100, primaryAcc)}%; --bar-delay: 520ms;"
                    ></div>
                  </div>
                </SpotlightCard>
              </div>
            </div>
          </div>

          <!-- Widget 2: Competitive Model Rank Card -->
          <div class="card-entrance enter-bl">
            <div class="card-parallax" style="--dx:-10px; --dy:12px;">
              <div class="card-float float-b">
                <SpotlightCard
                  spotlightColor={isDark ? 'rgba(255, 255, 255, 0.07)' : 'rgba(9, 9, 11, 0.045)'}
                  borderGlowColor={isDark ? 'rgba(255, 255, 255, 0.24)' : 'rgba(9, 9, 11, 0.2)'}
                  className="hero-widget-card hero-tilt-left"
                >
                  <div class="w-head">
                    <span class="w-title">Benchmark Model</span>
                    <span class="w-meta tabular">{cvBadge}</span>
                  </div>

                  <div class="rank-list">
                    {#each rankedModels as m, i}
                      <div class="rank-row">
                        <span class="rank-pill" class:rank-first={i === 0}>#{i + 1}</span>
                        <span
                          class="rank-avatar"
                          style="background:{m.avatarBg};color:{m.darkText ? '#09090B' : '#FFFFFF'};"
                        >
                          {m.short}
                        </span>
                        <span class="rank-name" class:highlight={i === 0}>{m.name}</span>
                        <div class="rank-track">
                          <div
                            class="rank-fill bar-grow"
                            class:amber={i === 0}
                            style="width:{Math.min(100, m.acc)}%; --bar-delay: {580 + i * 90}ms;"
                          ></div>
                        </div>
                        <span class="rank-val tabular" class:highlight={i === 0}>
                          <CountUp to={m.acc} decimals={decimalPlaces(m.acc)} suffix="%" delay={460 + i * 90} />
                        </span>
                      </div>
                    {/each}
                  </div>
                </SpotlightCard>
              </div>
            </div>
          </div>
        </div>

        <!-- CENTER MODERN BOLD GROTESQUE HERO STACK -->
        <div class="hero-center">
          <!-- Bold Tight-Tracked Plus Jakarta Sans H1 with Word-by-Word Masked Blur Reveal -->
          <h1 class="hero-headline">
            <BlurText text="Pahami isyarat BISINDO" animateBy="words" direction="bottom" delay={60} startDelay={70} />
            <BlurText text="dalam sekejap" animateBy="words" direction="bottom" delay={60} startDelay={240} />
          </h1>

          <!-- Subtitle -->
          <p class="hero-lead enter-subtitle">
            Terjemahkan isyarat BISINDO real-time dengan koreksi jari XAI.
          </p>

          <!-- Animated Prism Gradient Command Bar -->
          <div class="command-enter">
            <form class="command-shell" onsubmit={handleHeroCommand}>
              <div class="command-inner">
                <input
                  bind:value={commandText}
                  type="text"
                  class="command-input"
                  placeholder="Ketik A–L, 'kuis', 'pca', atau mulai..."
                  aria-label="Perintah cepat BISINDO"
                />
                <button type="submit" class="command-submit">
                  {#if commandText.trim()}
                    <span>Analisis</span>
                  {:else}
                    <span class="cta-full">Mulai Kamera</span>
                    <span class="cta-short">Mulai</span>
                  {/if}
                  <span class="cta-arrow" aria-hidden="true">→</span>
                </button>
              </div>
            </form>
          </div>

          <!-- Staggered Quick Action Chips -->
          <div class="hero-quick-links">
            <button
              class="quick-pill chip-enter"
              style="--chip-delay: 540ms;"
              onclick={() => app.navigate('studio', { action: 'trendcam' })}
            >
              Trend Cam
            </button>
            <button
              class="quick-pill chip-enter"
              style="--chip-delay: 590ms;"
              onclick={() => app.navigate('academy', { mode: 'quiz', autoStartQuiz: true })}
            >
              Kuis 5 Soal
            </button>
            <button
              class="quick-pill chip-enter"
              style="--chip-delay: 640ms;"
              onclick={() => app.navigate('studio', { action: 'text2sign' })}
            >
              Teks → Isyarat
            </button>
            <button
              class="quick-pill chip-enter"
              style="--chip-delay: 690ms;"
              onclick={() => app.navigate('pca')}
            >
              Peta PCA 2D
            </button>
          </div>
        </div>

        <!-- RIGHT FLANKING 3D SPOTLIGHT WIDGETS -->
        <div class="widget-col widget-col-right">
          <!-- Widget 3: Segmented F1 / Health Breakdown Card + Anchored Callout -->
          <div class="card-entrance enter-tr">
            <div class="sketch-callout sc-tr" aria-hidden="true">
              <span class="hand-note sketch-label">Stabilitas F1</span>
              <svg class="sketch-svg" width="76" height="34" viewBox="0 0 76 34" fill="none">
                <path
                  class="sketch-path sp-2"
                  d="M6 6 C 28 4, 50 10, 66 28"
                  stroke="var(--callout-stroke)"
                  stroke-width="1.35"
                  stroke-linecap="round"
                />
                <path
                  class="sketch-head sp-2"
                  d="M59 27 L67 29 L65 21"
                  stroke="var(--callout-stroke)"
                  stroke-width="1.35"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </div>
            <div class="card-parallax" style="--dx:15px; --dy:-11px;">
              <div class="card-float float-c">
                <SpotlightCard
                  spotlightColor={isDark ? 'rgba(255, 255, 255, 0.07)' : 'rgba(9, 9, 11, 0.045)'}
                  borderGlowColor={isDark ? 'rgba(255, 255, 255, 0.24)' : 'rgba(9, 9, 11, 0.2)'}
                  className="hero-widget-card hero-tilt-right"
                >
                  <div class="w-head">
                    <span class="w-title">Stabilitas Kelas</span>
                    <span class="w-meta tabular">{totalSamples} sampel</span>
                  </div>

                  <div class="sent-headline">
                    <span class="w-kpi-md tabular">
                      <CountUp to={f1Breakdown.strong} decimals={0} suffix="%" delay={430} />
                    </span>
                    <span class="sent-label">kelas F1 ≥ 90%</span>
                  </div>

                  <div class="seg-track" aria-label="Distribusi F1 per kelas">
                    {#if f1Breakdown.strong > 0}
                      <div
                        class="seg-bar seg-ok bar-grow"
                        style="width:{f1Breakdown.strong}%; --bar-delay: 540ms;"
                      ></div>
                    {/if}
                    {#if f1Breakdown.mid > 0}
                      <div
                        class="seg-bar seg-neutral bar-grow"
                        style="width:{f1Breakdown.mid}%; --bar-delay: 640ms;"
                      ></div>
                    {/if}
                    {#if f1Breakdown.low > 0}
                      <div
                        class="seg-bar seg-err bar-grow"
                        style="width:{f1Breakdown.low}%; --bar-delay: 720ms;"
                      ></div>
                    {/if}
                  </div>

                  <dl class="sent-legend">
                    <div class="sent-row">
                      <dt><span class="dot-sm dot-ok"></span>Optimal (≥90%)</dt>
                      <dd class="tabular">{f1Breakdown.strong}%</dd>
                    </div>
                    <div class="sent-row">
                      <dt><span class="dot-sm dot-neutral"></span>Stabil (75–89%)</dt>
                      <dd class="tabular">{f1Breakdown.mid}%</dd>
                    </div>
                    <div class="sent-row">
                      <dt><span class="dot-sm dot-err"></span>Perlu Latih (&lt;75%)</dt>
                      <dd class="tabular">{f1Breakdown.low}%</dd>
                    </div>
                  </dl>
                </SpotlightCard>
              </div>
            </div>
          </div>

          <!-- Widget 4: Quoted XAI Citation Card + Anchored Callout -->
          <div class="card-entrance enter-br">
            <div class="card-parallax" style="--dx:11px; --dy:14px;">
              <div class="card-float float-d">
                <SpotlightCard
                  spotlightColor={isDark ? 'rgba(255, 255, 255, 0.07)' : 'rgba(9, 9, 11, 0.045)'}
                  borderGlowColor={isDark ? 'rgba(255, 255, 255, 0.24)' : 'rgba(9, 9, 11, 0.2)'}
                  className="hero-widget-card hero-tilt-right"
                >
                  <p class="quote-query">
                    “panduan geometri huruf {selectedLetter} ({activeGuide?.hands || 2} tangan)”
                  </p>

                  <div class="platform-row" aria-hidden="true">
                    <span class="plat-icon" title="MediaPipe 21-Sendi">◎</span>
                    <span class="plat-icon active" title="XAI Anatomi Jari">✳</span>
                    <span class="plat-icon" title="SVM Linear">✦</span>
                    <span class="plat-icon" title="KNN (K=1 Manhattan)">✹</span>
                    <span class="plat-icon" title="OOD Anomaly Guard">◈</span>
                  </div>

                  <div class="quote-nested">
                    <div class="quote-chip">
                      <span class="quote-chip-dot">✳</span>
                      <span>XAI Coach</span>
                    </div>
                    <p class="quote-excerpt">
                      <mark class="brand-mark-hl">Huruf {selectedLetter}</mark>
                      {activeGuide
                        ? ` — ${activeGuide.tip}`
                        : ' — Posisikan landmark tangan sejajar kamera untuk klasifikasi 128-D presisi.'}
                    </p>
                    <div class="quote-foot">
                      <span class="tabular" style="color:var(--ink-muted);">{activeGuide?.hands || 1}T</span>
                      <span style="color:var(--ok);font-weight:500;">Valid OOD</span>
                    </div>
                  </div>
                </SpotlightCard>
              </div>
            </div>
            <div class="sketch-callout sc-br" aria-hidden="true">
              <span class="hand-note sketch-label">Koreksi Jari XAI</span>
              <svg class="sketch-svg" width="58" height="32" viewBox="0 0 58 32" fill="none">
                <path
                  class="sketch-path sp-3"
                  d="M6 26 C 24 26, 40 19, 48 6"
                  stroke="var(--callout-stroke)"
                  stroke-width="1.35"
                  stroke-linecap="round"
                />
                <path
                  class="sketch-head sp-3"
                  d="M41 9 L49 5 L50 13"
                  stroke="var(--callout-stroke)"
                  stroke-width="1.35"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- ==================== 4-CARD SPOTLIGHT CAPABILITY STRIP ==================== -->
  <section class="section-wrap" aria-label="Fitur Utama">
    <div class="pillars-grid">
      {#each PILLARS as item, idx}
        <div use:reveal={{ delay: idx * 60 }}>
          <SpotlightCard
            as="button"
            onclick={item.action}
            spotlightColor={isDark ? 'rgba(255, 255, 255, 0.07)' : 'rgba(9, 9, 11, 0.045)'}
            borderGlowColor={isDark ? 'rgba(255, 255, 255, 0.2)' : 'rgba(9, 9, 11, 0.16)'}
            className="pillar-spotlight"
          >
            <div>
              <span class="pillar-num mono">{item.num}</span>
              <h2 class="pillar-title">{item.title}</h2>
              <p class="pillar-desc">{item.desc}</p>
            </div>
            <span class="pillar-link">
              <span>{item.cta}</span>
              <Icon name="arrow-right" size={13} />
            </span>
          </SpotlightCard>
        </div>
      {/each}
    </div>
  </section>

  <!-- ==================== 11 ABJAD STATIS BISINDO (PHOTO-FIRST) ==================== -->
  {#if activeGuide}
    <section class="section-wrap alphabet-showcase" aria-label="11 Abjad Statis BISINDO" use:reveal={{ delay: 50 }}>
      <div class="alpha-head">
        <h2 class="alpha-title">11 Abjad Statis BISINDO</h2>
        <div class="alpha-pills no-scrollbar" role="tablist" aria-label="Pilih huruf BISINDO">
          {#each classes as c}
            <button
              type="button"
              role="tab"
              aria-selected={selectedLetter === c}
              class="alpha-pill mono"
              class:active={selectedLetter === c}
              onclick={() => (selectedLetter = c)}
            >
              {c}
            </button>
          {/each}
        </div>
      </div>

      <ObsidianCard mode="interactive" padding="22px">
        <div class="alpha-grid">
          <LetterPhotoGuide guide={activeGuide} aspect="4/3" />

          <div class="alpha-info">
            <div>
              <div class="alpha-info-top">
                <h3 class="alpha-letter">Huruf {activeGuide.label}</h3>
                <div class="alpha-badges">
                  <span class="tag tag-accent">{activeGuide.hands} Tangan</span>
                  {#if activeGuide.oof_f1 != null}
                    <span class="tag tag-ok tabular">F1 {activeGuide.oof_f1}%</span>
                  {/if}
                </div>
              </div>

              <p class="alpha-tip">{activeGuide.tip}</p>

              {#if activeGuide.key_fingers?.length}
                <div class="alpha-meta-row">
                  <span class="label-xs">Fokus Jari Utama</span>
                  <div class="alpha-chip-list">
                    {#each activeGuide.key_fingers as fg}
                      <span class="alpha-chip">{fg}</span>
                    {/each}
                  </div>
                </div>
              {/if}

              <div class="alpha-meta-row">
                <span class="label-xs">Rawan Tertukar</span>
                <div class="alpha-chip-list">
                  {#if activeGuide.confused_with?.length}
                    {#each activeGuide.confused_with as cw}
                      <span class="tag tag-warn tabular">Huruf {cw.label} ({cw.count}×)</span>
                    {/each}
                  {:else}
                    <span class="tag tag-ok">Akurasi Sempurna (100%)</span>
                  {/if}
                </div>
              </div>
            </div>

            <div class="alpha-actions">
              <button
                type="button"
                class="btn btn-ink"
                onclick={() => app.navigate('academy', { mode: 'practice', letter: activeGuide.label })}
              >
                <span>Latih Huruf {activeGuide.label}</span>
                <Icon name="arrow-right" size={14} />
              </button>
              <button
                type="button"
                class="btn"
                onclick={() => app.navigate('studio', { action: 'text2sign' })}
              >
                Teks → Isyarat
              </button>
            </div>
          </div>
        </div>
      </ObsidianCard>
    </section>
  {/if}

  <!-- ==================== TIM & KONTRIBUTOR (PULLABLE LANYARD CARDS) ==================== -->
  <div id="tim-kontributor">
    <ContributorsSection showHeader={true} />
  </div>

  <!-- ==================== QUIET FOOTER ==================== -->
  <footer class="home-foot">
    <span class="tabular">
      {app.bootstrap?.team?.course || 'UAS Kecerdasan Buatan — 2026'} · {app.bootstrap?.team?.institution || 'Teknik Informatika UIN SUSKA Riau'}
    </span>
    <span class="tabular">
      11 Huruf Statis (A–L) · MediaPipe 21-Sendi · KNN &amp; SVM Linear
    </span>
  </footer>

  <!-- ==================== FULL-BLEED FOOTER BALLPIT — PECAHKAN BALON BISINDO ==================== -->
  <BalloonPopGame />
</div>

<style>
  @property --prism-angle {
    syntax: '<angle>';
    inherits: false;
    initial-value: 90deg;
  }

  /* ==========================================================================
     True Full-Viewport Hero Stage + Boosted Animated Squares Background
     ========================================================================== */
  .hero-stage {
    position: relative;
    display: flex;
    flex-direction: column;
    justify-content: center;
    overflow: hidden;
    background: var(--bg-canvas);
    border-bottom: 1px solid var(--line-subtle);
  }

  @media (min-width: 1024px) {
    .hero-stage {
      min-height: calc(100dvh - var(--header-h));
    }
  }

  .squares-backdrop {
    position: absolute;
    inset: 0;
    overflow: hidden;
    z-index: 0;
    pointer-events: auto;
  }

  .squares-tilt {
    width: 100%;
    height: 100%;
    transform: scale(1.18) rotate(-6deg);
    transform-origin: center center;
    pointer-events: auto;
  }

  /* Faint Breathing Ambient Radial Glow Centered Behind Headline */
  .ambient-glow {
    position: absolute;
    inset: 0;
    pointer-events: none;
    background: radial-gradient(
      ellipse 46% 42% at 50% 44%,
      rgba(165, 180, 252, 0.95) 0%,
      rgba(147, 51, 234, 0.35) 36%,
      transparent 72%
    );
    opacity: 0.06;
    animation: ambient-breathe 8s ease-in-out infinite;
    will-change: opacity;
  }

  @keyframes ambient-breathe {
    0%, 100% { opacity: 0.06; }
    50% { opacity: 0.11; }
  }

  /* Opened-up radial vignette so center and mid-edge grid lines stay unmistakably crisp */
  .squares-vignette {
    position: absolute;
    inset: 0;
    pointer-events: none;
    background: radial-gradient(
      ellipse 80% 75% at 50% 48%,
      transparent 45%,
      rgba(9, 9, 11, 0.55) 78%,
      #09090B 98%
    );
  }

  :global([data-theme="light"]) .squares-vignette {
    background: radial-gradient(
      ellipse 80% 75% at 50% 48%,
      transparent 45%,
      rgba(250, 250, 250, 0.55) 78%,
      var(--bg-canvas) 98%
    );
  }

  /* Smooth 80px bottom-edge transition into the next section on scroll */
  .hero-bottom-fade {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 80px;
    pointer-events: none;
    z-index: 1;
    background: linear-gradient(to top, var(--bg-canvas) 0%, transparent 100%);
  }

  .hero-container {
    position: relative;
    z-index: 2;
    pointer-events: none;
    width: 100%;
    max-width: 1360px;
    margin: 0 auto;
    padding: 64px 24px 68px 24px;
  }

  .hero-layout {
    pointer-events: none;
    display: grid;
    grid-template-columns: 260px minmax(0, 1fr) 260px;
    align-items: center;
    gap: 24px;
  }

  @media (min-width: 1280px) {
    .hero-layout {
      grid-template-columns: 276px minmax(0, 1fr) 276px;
      gap: 36px;
    }
  }

  /* ==========================================================================
     Curved Hand-Drawn SVG Callout Annotations (Anchored to Columns on >= 1280px)
     ========================================================================== */
  .sketch-callout {
    display: none;
  }

  @media (min-width: 1280px) {
    .sketch-callout {
      position: absolute;
      display: flex;
      align-items: center;
      gap: 2px;
      pointer-events: none;
      z-index: 4;
      color: var(--ink-muted);
      opacity: 0;
      transition: opacity 600ms ease-out 850ms;
    }

    .hero-mounted .sketch-callout {
      opacity: 0.92;
    }
  }

  /* Symmetrical top callouts anchored directly above Meta-Ensemble (left) & Stabilitas Kelas (right) */
  .sc-tl {
    top: -48px;
    left: calc(100% - 46px);
    flex-direction: column;
    align-items: flex-end;
  }

  .sc-tr {
    top: -48px;
    right: calc(100% - 46px);
    flex-direction: column;
    align-items: flex-start;
  }

  /* Cleanly positioned below lower-left of XAI Coach, well clear of center quick chips */
  .sc-br {
    top: calc(100% + 4px);
    left: -18px;
    align-items: flex-end;
    gap: 4px;
  }

  .sketch-label {
    font-size: 17px;
    line-height: 1;
    color: var(--ink-muted);
    letter-spacing: 0.01em;
    white-space: nowrap;
  }

  .sketch-svg {
    overflow: visible;
  }

  .sketch-path {
    stroke-dasharray: 120;
    stroke-dashoffset: 120;
    transition: stroke-dashoffset 1200ms ease-in-out;
  }

  .sketch-head {
    stroke-dasharray: 32;
    stroke-dashoffset: 32;
    transition: stroke-dashoffset 450ms ease-out;
  }

  .hero-mounted .sp-1 {
    stroke-dashoffset: 0;
    transition-delay: 900ms;
  }

  .hero-mounted .sketch-head.sp-1 {
    transition-delay: 1750ms;
  }

  .hero-mounted .sp-2 {
    stroke-dashoffset: 0;
    transition-delay: 1050ms;
  }

  .hero-mounted .sketch-head.sp-2 {
    transition-delay: 1900ms;
  }

  .hero-mounted .sp-3 {
    stroke-dashoffset: 0;
    transition-delay: 1200ms;
  }

  .hero-mounted .sketch-head.sp-3 {
    transition-delay: 2050ms;
  }

  /* ==========================================================================
     Center Modern Bold Grotesque Hero Stack + Choreographed Entrance
     ========================================================================== */
  .hero-center {
    pointer-events: none;
    align-self: center;
    width: 100%;
    max-width: 768px;
    margin: 0 auto;
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
  }

  .hero-headline {
    margin-top: 0;
    width: 100%;
    font-family: var(--font-display);
    font-size: clamp(36px, 3.5vw, 56px);
    font-weight: 800;
    line-height: 1.06;
    letter-spacing: -0.035em;
    color: var(--ink);
  }

  @media (min-width: 1280px) {
    .hero-headline {
      font-size: clamp(44px, 3.65vw, 60px);
    }
    .hero-headline :global(.blur-text-line) {
      flex-wrap: nowrap;
      white-space: nowrap;
    }
  }

  .hero-lead {
    margin: 16px auto 0 auto;
    max-width: 505px;
    font-size: 15px;
    line-height: 1.58;
    color: var(--ink-secondary);
  }

  .enter-subtitle {
    opacity: 0;
    transform: translateY(14px);
    transition:
      opacity 520ms ease-out 350ms,
      transform 560ms cubic-bezier(0.16, 1, 0.3, 1) 350ms;
  }

  .hero-mounted .enter-subtitle {
    opacity: 1;
    transform: translateY(0);
  }

  /* ==========================================================================
     Animated 1.5px Flowing Prism Command Bar + Micro-Interactions
     ========================================================================== */
  .command-enter {
    pointer-events: none;
    margin-top: 26px;
    width: 100%;
    max-width: 560px;
    opacity: 0;
    transform: translateY(12px) scale(0.95);
    transition:
      opacity 480ms ease-out 450ms,
      transform 600ms cubic-bezier(0.22, 1.12, 0.36, 1) 450ms;
  }

  .hero-mounted .command-enter {
    opacity: 1;
    transform: translateY(0) scale(1);
  }

  .command-shell {
    pointer-events: auto;
    width: 100%;
    padding: 1.5px;
    border-radius: var(--radius-pill);
    background: linear-gradient(
      var(--prism-angle),
      #4F46E5 0%,
      #9333EA 26%,
      #F59E0B 52%,
      #38BDF8 78%,
      #4F46E5 100%
    );
    background-size: 220% 220%;
    animation: prism-spin 6s linear infinite;
    transition: box-shadow 220ms var(--ease), filter 220ms var(--ease);
  }

  @keyframes prism-spin {
    0% {
      --prism-angle: 0deg;
      background-position: 0% 50%;
    }
    50% {
      background-position: 100% 50%;
    }
    100% {
      --prism-angle: 360deg;
      background-position: 0% 50%;
    }
  }

  .command-shell:focus-within {
    filter: saturate(1.18) brightness(1.06);
    box-shadow:
      0 0 0 3px rgba(79, 70, 229, 0.18),
      0 18px 38px -14px rgba(0, 0, 0, 0.85);
  }

  .command-inner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    height: 60px;
    padding: 6px 6px 6px 24px;
    border-radius: var(--radius-pill);
    background: var(--bg-input);
  }

  .command-input {
    flex: 1;
    min-width: 0;
    border: none;
    outline: none;
    background: transparent;
    color: var(--ink);
    font-size: 14.5px;
  }

  .command-input:focus-visible {
    box-shadow: none;
  }

  .command-input::placeholder {
    color: var(--ink-muted);
  }

  .command-submit {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    height: 48px;
    padding: 0 22px;
    border: none;
    border-radius: var(--radius-pill);
    background: var(--action-bg);
    color: var(--action-ink);
    font-size: 13.5px;
    font-weight: 700;
    letter-spacing: -0.01em;
    cursor: pointer;
    flex-shrink: 0;
    transition:
      background 160ms var(--ease),
      transform 220ms cubic-bezier(0.22, 1.25, 0.36, 1);
  }

  .command-submit:hover {
    background: var(--action-bg-hover);
    transform: scale(1.03);
  }

  .command-submit:active {
    transform: scale(0.97);
  }

  .cta-arrow {
    display: inline-block;
    transition: transform 200ms cubic-bezier(0.22, 1.2, 0.36, 1);
  }

  .command-submit:hover .cta-arrow {
    transform: translateX(4px);
  }

  /* Staggered Quick Action Chips (wrapper passes pointer events to <Squares />, pills capture clicks) */
  .hero-quick-links {
    pointer-events: none;
    margin-top: 14px;
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 8px;
  }

  .quick-pill {
    pointer-events: auto;
    padding: 6px 14px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition:
      border-color 160ms var(--ease),
      color 160ms var(--ease),
      background 160ms var(--ease),
      transform 200ms cubic-bezier(0.22, 1.2, 0.36, 1);
  }

  .quick-pill:hover {
    border-color: var(--line-strong);
    color: var(--ink);
    background: var(--bg-hover);
    transform: translateY(-2px);
  }

  .quick-pill:active {
    transform: scale(0.97);
  }

  .chip-enter {
    opacity: 0;
    transform: translateY(10px);
  }

  .hero-mounted .chip-enter {
    opacity: 1;
    transform: translateY(0);
    transition:
      opacity 420ms ease-out var(--chip-delay, 550ms),
      transform 460ms cubic-bezier(0.16, 1, 0.3, 1) var(--chip-delay, 550ms),
      border-color 160ms var(--ease) 0ms,
      color 160ms var(--ease) 0ms,
      background 160ms var(--ease) 0ms;
  }

  .hero-mounted .chip-enter:hover {
    transform: translateY(-2px);
    transition-delay: 0ms;
  }

  .hero-mounted .chip-enter:active {
    transform: scale(0.97);
    transition-delay: 0ms;
  }

  /* ==========================================================================
     4 Floating Analytics Cards: Entrance + Parallax + Async Float + 3D Hover
     ========================================================================== */
  .widget-col {
    pointer-events: none;
    width: 100%;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 20px;
  }

  /* Layer A: Spring Corner Entrance */
  .card-entrance {
    position: relative;
    pointer-events: none;
    opacity: 0;
    will-change: transform, opacity;
  }

  .enter-tl {
    transform: translate3d(-44px, -24px, 0) scale(0.95);
    transition:
      opacity 540ms ease-out 180ms,
      transform 760ms cubic-bezier(0.22, 1.12, 0.36, 1) 180ms;
  }

  .enter-bl {
    transform: translate3d(-44px, 28px, 0) scale(0.95);
    transition:
      opacity 540ms ease-out 280ms,
      transform 760ms cubic-bezier(0.22, 1.12, 0.36, 1) 280ms;
  }

  .enter-tr {
    transform: translate3d(44px, -24px, 0) scale(0.95);
    transition:
      opacity 540ms ease-out 380ms,
      transform 760ms cubic-bezier(0.22, 1.12, 0.36, 1) 380ms;
  }

  .enter-br {
    transform: translate3d(44px, 28px, 0) scale(0.95);
    transition:
      opacity 540ms ease-out 480ms,
      transform 760ms cubic-bezier(0.22, 1.12, 0.36, 1) 480ms;
  }

  .hero-mounted .card-entrance {
    opacity: 1;
    transform: translate3d(0, 0, 0) scale(1);
  }

  /* Layer B: Zero-Re-Render CSS Mouse Parallax Wrapper */
  .card-parallax {
    pointer-events: none;
    will-change: transform;
    transform: translate3d(
      calc(var(--px, 0) * var(--dx, 0px)),
      calc(var(--py, 0) * var(--dy, 0px)),
      0
    );
    transition: transform 320ms cubic-bezier(0.16, 1, 0.3, 1);
  }

  /* Layer C: Continuous Asynchronous Ambient Float (Desktop >= 1080px) */
  .card-float {
    pointer-events: none;
    will-change: transform;
  }

  @media (min-width: 1080px) {
    .float-a { animation: float-left 5.5s ease-in-out infinite; }
    .float-b { animation: float-left 6.8s ease-in-out -1.7s infinite; }
    .float-c { animation: float-right 6.2s ease-in-out -0.9s infinite; }
    .float-d { animation: float-right 7.4s ease-in-out -2.8s infinite; }
  }

  @keyframes float-left {
    0%, 100% { transform: translate3d(0, 0, 0) rotate(0deg); }
    50% { transform: translate3d(0, -8px, 0) rotate(0.8deg); }
  }

  @keyframes float-right {
    0%, 100% { transform: translate3d(0, 0, 0) rotate(0deg); }
    50% { transform: translate3d(0, -8px, 0) rotate(-0.8deg); }
  }

  /* Layer D: SpotlightCard Tilt + Hover Straighten & Spring Scale */
  :global(.hero-widget-card) {
    pointer-events: auto;
    padding: 16px;
    transition:
      transform 280ms cubic-bezier(0.22, 1.2, 0.36, 1),
      border-color 180ms ease-out,
      box-shadow 240ms ease-out;
  }

  :global(.hero-widget-card:hover) {
    border-color: rgba(255, 255, 255, 0.18);
    box-shadow: var(--shadow-card-hover);
  }

  @media (min-width: 1080px) {
    :global(.hero-tilt-left) {
      transform: perspective(1000px) rotateY(10deg) rotateX(2deg) rotateZ(-1.2deg);
    }
    :global(.hero-tilt-left:hover) {
      transform: perspective(1000px) rotateY(0deg) rotateX(0deg) rotateZ(0deg) scale(1.03);
    }
    :global(.hero-tilt-right) {
      transform: perspective(1000px) rotateY(-10deg) rotateX(2deg) rotateZ(1.2deg);
    }
    :global(.hero-tilt-right:hover) {
      transform: perspective(1000px) rotateY(0deg) rotateX(0deg) rotateZ(0deg) scale(1.03);
    }
  }

  /* GPU-Composited Progress Bar Reveal */
  .bar-grow {
    transform-origin: left center;
    transform: scaleX(0);
    transition: transform 900ms cubic-bezier(0.16, 1, 0.3, 1) var(--bar-delay, 500ms);
  }

  .hero-mounted .bar-grow {
    transform: scaleX(1);
  }

  /* Widget Interior Styles */
  .w-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .w-source {
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }

  .w-source-icon {
    width: 22px;
    height: 22px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line);
    display: grid;
    place-items: center;
    color: var(--ink);
  }

  .w-title {
    font-size: 13px;
    font-weight: 600;
    letter-spacing: -0.01em;
    color: var(--ink);
  }

  .w-meta {
    font-size: 11.5px;
    color: var(--ink-muted);
  }

  .w-kpi {
    margin-top: 12px;
    font-size: 30px;
    font-weight: 700;
    line-height: 1;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .w-kpi-md {
    font-size: 28px;
    font-weight: 700;
    line-height: 1;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .w-sub {
    margin-top: 6px;
    font-size: 12px;
    color: var(--ink-muted);
  }

  /* Leaderboard / Rank Card */
  .rank-list {
    margin-top: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .rank-row {
    display: grid;
    grid-template-columns: 26px 18px minmax(0, 1fr) 32px 44px;
    align-items: center;
    gap: 6px;
  }

  .rank-pill {
    height: 22px;
    border-radius: 6px;
    background: var(--action-bg);
    color: var(--action-ink);
    font-size: 11px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    display: grid;
    place-items: center;
  }

  .rank-pill.rank-first {
    background: var(--accent-soft);
    color: var(--accent-text);
  }

  .rank-avatar {
    width: 18px;
    height: 18px;
    border-radius: var(--radius-pill);
    font-size: 10.5px;
    font-weight: 700;
    display: grid;
    place-items: center;
  }

  .rank-name {
    font-size: 12px;
    color: var(--ink-secondary);
    white-space: nowrap;
  }

  .rank-name.highlight,
  .rank-val.highlight {
    color: var(--ink);
    font-weight: 600;
  }

  .rank-track {
    height: 5px;
    border-radius: var(--radius-pill);
    background: var(--track-bg);
    overflow: hidden;
  }

  .rank-fill {
    height: 100%;
    border-radius: var(--radius-pill);
    background: var(--neutral-bar);
  }

  .rank-fill.amber {
    background: var(--accent);
  }

  .rank-val {
    text-align: right;
    font-size: 11.5px;
    color: var(--ink-secondary);
  }

  /* Sentiment / Breakdown Card */
  .sent-headline {
    margin-top: 10px;
    display: flex;
    align-items: baseline;
    gap: 7px;
  }

  .sent-label {
    font-size: 12.5px;
    color: var(--ink-secondary);
  }

  .seg-track {
    margin-top: 13px;
    height: 6px;
    display: flex;
    gap: 3px;
  }

  .seg-bar {
    height: 100%;
    border-radius: var(--radius-pill);
  }

  .seg-ok { background: var(--ok); }
  .seg-neutral { background: var(--neutral-bar); }
  .seg-err { background: var(--err); }

  .sent-legend {
    margin-top: 13px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 12px;
  }

  .sent-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .sent-row dt {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    color: var(--ink-secondary);
  }

  .sent-row dd {
    color: var(--ink);
    font-weight: 500;
  }

  .dot-sm {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    display: inline-block;
  }

  .dot-ok { background: var(--ok); }
  .dot-neutral { background: var(--neutral-bar); }
  .dot-err { background: var(--err); }

  /* Quoted Citation Card */
  .quote-query {
    font-size: 13px;
    font-weight: 600;
    line-height: 1.4;
    letter-spacing: -0.01em;
    color: var(--ink);
  }

  .platform-row {
    margin-top: 11px;
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .plat-icon {
    width: 24px;
    height: 24px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line);
    color: var(--ink-muted);
    font-size: 11px;
    display: grid;
    place-items: center;
  }

  .plat-icon.active {
    color: #38BDF8;
    border-color: var(--line-strong);
  }

  .quote-nested {
    margin-top: 10px;
    padding: 10px 11px;
    border-radius: var(--radius-nested);
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .quote-chip {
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

  .quote-chip-dot {
    color: #38BDF8;
  }

  .quote-excerpt {
    margin-top: 7px;
    font-size: 12px;
    line-height: 1.48;
    color: var(--ink-secondary);
  }

  .brand-mark-hl {
    background: var(--accent-soft);
    color: var(--accent-text);
    padding: 1px 5px;
    border-radius: 4px;
    font-weight: 600;
  }

  .quote-foot {
    margin-top: 7px;
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    font-size: 11.5px;
  }

  /* Lower Sections */
  .section-wrap {
    max-width: var(--container-max);
    margin: 0 auto;
    padding: 28px 28px 0 28px;
  }

  .pillars-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
  }

  :global(.pillar-spotlight) {
    width: 100%;
    padding: 24px;
    color: var(--ink);
    text-align: left;
    cursor: pointer;
    transition: transform var(--t-base) var(--ease), border-color var(--t-fast) var(--ease);
  }

  :global(.pillar-spotlight:hover) {
    transform: translateY(-2px);
    border-color: var(--line-strong);
  }

  .pillar-num {
    display: block;
    font-size: 11.5px;
    color: var(--accent-text);
    margin-bottom: 12px;
  }

  .pillar-title {
    font-size: 15.5px;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin-bottom: 8px;
    color: var(--ink);
  }

  .pillar-desc {
    font-size: 13px;
    color: var(--ink-secondary);
    line-height: 1.55;
    margin-bottom: 22px;
  }

  .pillar-link {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    font-weight: 600;
    color: var(--ink);
  }

  /* 11 Abjad Statis BISINDO Showcase */
  .alphabet-showcase {
    padding-top: 34px;
  }

  .alpha-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 14px;
    margin-bottom: 14px;
  }

  .alpha-title {
    font-family: var(--font-display);
    font-size: clamp(22px, 2.4vw, 28px);
    font-weight: 800;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .alpha-pills {
    display: flex;
    align-items: center;
    gap: 6px;
    overflow-x: auto;
    max-width: 100%;
    padding-bottom: 2px;
  }

  .alpha-pill {
    flex-shrink: 0;
    width: 38px;
    height: 36px;
    border-radius: 9px;
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    display: grid;
    place-items: center;
    transition: border-color 140ms ease, background 140ms ease, color 140ms ease;
  }

  .alpha-pill:hover {
    border-color: var(--line-strong);
    color: var(--ink);
  }

  .alpha-pill.active {
    background: var(--action-bg);
    border-color: transparent;
    color: var(--action-ink);
  }

  .alpha-grid {
    display: grid;
    grid-template-columns: 1.06fr 0.94fr;
    gap: 24px;
    align-items: stretch;
  }

  .alpha-info {
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 20px;
  }

  .alpha-info-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 10px;
  }

  .alpha-letter {
    font-family: var(--font-display);
    font-size: 26px;
    font-weight: 800;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .alpha-badges {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .alpha-tip {
    font-size: 14px;
    line-height: 1.55;
    color: var(--ink-secondary);
    margin-bottom: 18px;
  }

  .alpha-meta-row {
    display: flex;
    flex-direction: column;
    gap: 7px;
    margin-bottom: 14px;
  }

  .alpha-chip-list {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .alpha-chip {
    display: inline-flex;
    align-items: center;
    padding: 4px 10px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink);
    font-size: 12px;
    font-weight: 500;
  }

  .alpha-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    padding-top: 12px;
    border-top: 1px solid var(--line-subtle);
  }

  .home-foot {
    max-width: var(--container-max);
    margin: 28px auto 0 auto;
    padding: 20px 28px 12px 28px;
    border-top: 1px solid var(--line-subtle);
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    font-size: 12px;
    color: var(--ink-muted);
  }

  /* ==========================================================================
     Reduced-Motion Accessibility Guardrail
     ========================================================================== */
  @media (prefers-reduced-motion: reduce) {
    .ambient-glow,
    .command-shell,
    .card-float {
      animation: none !important;
    }
    .enter-subtitle,
    .command-enter,
    .chip-enter,
    .card-entrance,
    .sketch-callout {
      opacity: 1 !important;
      transform: none !important;
      transition: none !important;
    }
    .bar-grow {
      transform: scaleX(1) !important;
      transition: none !important;
    }
    .sketch-path,
    .sketch-head {
      stroke-dashoffset: 0 !important;
      transition: none !important;
    }
  }

  .cta-short {
    display: none;
  }

  /* ==========================================================================
     Responsive Stack (< 1080px disables heavy 3D tilt & parallax cleanly)
     ========================================================================== */
  @media (max-width: 1079px) {
    .hero-stage {
      min-height: calc(100dvh - var(--header-h));
    }
    .hero-layout {
      grid-template-columns: 1fr;
      gap: 24px;
    }
    .hero-center {
      order: 1;
    }
    .sketch-callout {
      display: none !important;
    }
    .card-float {
      animation: none !important;
    }
    :global(.hero-tilt-left),
    :global(.hero-tilt-right) {
      transform: none !important;
    }
    .widget-col-left {
      order: 2;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      width: 100%;
    }
    .widget-col-right {
      order: 3;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      width: 100%;
    }
    .pillars-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .alpha-grid {
      grid-template-columns: 1fr;
      gap: 18px;
    }
  }

  @media (max-width: 680px) {
    .hero-container {
      padding: 32px 16px 42px 16px;
    }
    .hero-headline {
      font-size: clamp(34px, 9.2vw, 46px);
      line-height: 1.06;
    }
    .command-inner {
      height: 54px;
      padding: 5px 5px 5px 14px;
      gap: 8px;
    }
    .command-input {
      font-size: 16px;
    }
    .command-submit {
      height: 44px;
      padding: 0 15px;
      font-size: 13px;
    }
    .quick-pill {
      min-height: 40px;
      padding: 0 14px;
    }
    .widget-col-left,
    .widget-col-right,
    .pillars-grid {
      grid-template-columns: 1fr;
      gap: 12px;
    }
    .section-wrap {
      padding: 20px 16px 0 16px;
    }
    .alpha-pill {
      min-width: 42px;
      height: 40px;
    }
    .alpha-actions {
      flex-direction: column;
    }
    .alpha-actions .btn {
      width: 100%;
      justify-content: center;
    }
    .home-foot {
      padding: 18px 16px 24px 16px;
    }
  }

  @media (max-width: 420px) {
    .cta-full {
      display: none;
    }
    .cta-short {
      display: inline;
    }
  }
</style>
