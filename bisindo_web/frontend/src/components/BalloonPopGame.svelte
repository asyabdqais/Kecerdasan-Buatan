<script>
  import { onMount, onDestroy } from 'svelte';
  import { fade, scale } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import { playPopSound } from '../lib/audio.js';
  import HandCanvas from './HandCanvas.svelte';
  import CountUp from './CountUp.svelte';
  import DecryptedText from './DecryptedText.svelte';
  import Magnet from './Magnet.svelte';
  import Particles from './Particles.svelte';
  import Icon from './Icon.svelte';

  const BEST_KEY = 'isyarat_balloon_best_v1';
  const DURATION_SEC = 30;

  // Lush 3D glossy sphere palettes tuned for Obsidian Dark & Crisp Light modes
  const DARK_PALETTE = [
    { hi: '#D1FAE5', mid: '#10B981', deep: '#064E3B', rim: '#6EE7B7' }, // Emerald
    { hi: '#E0F2FE', mid: '#38BDF8', deep: '#0C4A6E', rim: '#7DD3FC' }, // Cyan
    { hi: '#F3E8FF', mid: '#A855F7', deep: '#4C1D95', rim: '#D8B4FE' }, // Violet
    { hi: '#FEF3C7', mid: '#F59E0B', deep: '#78350F', rim: '#FCD34D' }, // Amber
    { hi: '#FCE7F3', mid: '#EC4899', deep: '#831843', rim: '#F9A8D4' }, // Rose
    { hi: '#E0E7FF', mid: '#6366F1', deep: '#312E81', rim: '#A5B4FC' }, // Indigo
    { hi: '#F4F4F5', mid: '#71717A', deep: '#27272A', rim: '#E4E4E7' }, // Obsidian Pearl
  ];

  const LIGHT_PALETTE = [
    { hi: '#FFFFFF', mid: '#7DD3FC', deep: '#38BDF8', rim: '#BAE6FD' }, // Sky Cyan
    { hi: '#FFFFFF', mid: '#86EFAC', deep: '#34D399', rim: '#BBF7D0' }, // Soft Emerald
    { hi: '#FFFFFF', mid: '#D8B4FE', deep: '#A855F7', rim: '#E9D5FF' }, // Lavender
    { hi: '#FFFFFF', mid: '#FCD34D', deep: '#D97706', rim: '#FDE68A' }, // Warm Gold
    { hi: '#FFFFFF', mid: '#F9A8D4', deep: '#EC4899', rim: '#FBCFE8' }, // Soft Pink
    { hi: '#FFFFFF', mid: '#A5B4FC', deep: '#6366F1', rim: '#C7D2FE' }, // Periwinkle
    { hi: '#FFFFFF', mid: '#E4E4E7', deep: '#A1A1AA', rim: '#F4F4F5' }, // Pearl
  ];

  const OOD_STYLE = { hi: '#FEE2E2', mid: '#EF4444', deep: '#7F1D1D', rim: '#FCA5A5' };
  const BONUS_STYLE = { hi: '#FEF9C3', mid: '#F59E0B', deep: '#7C2D12', rim: '#38BDF8' };

  // Mode & Arcade State
  let playMode = $state('relax'); // 'relax' | 'challenge'
  let subObjective = $state('pose'); // 'pose' | 'word'
  let gameState = $state('idle'); // 'idle' | 'playing' | 'gameover'
  let muted = $state(false);
  let hasPoppedOnce = $state(false);

  // Relax Counter & Anatomy Flash
  let relaxPopped = $state(0);
  let tipFlash = $state(null);

  // Challenge 30s State
  let timeLeft = $state(DURATION_SEC);
  let score = $state(0);
  let bestScore = $state(loadBest());
  let isNewBest = $state(false);
  let streak = $state(0);
  let maxStreak = $state(0);
  let poppedTotal = $state(0);
  let correctPops = $state(0);

  // Target
  let targetLetter = $state('A');
  let targetWord = $state('BAIK');
  let wordIndex = $state(0);

  let sectionEl = $state(null);
  let stageEl = $state(null);
  let canvasEl = $state(null);

  // 60fps Ballpit Physics State
  let balls = [];
  let shockwaves = [];
  let shards = [];
  let popups = [];
  let nextId = 1;
  let rafId = 0;
  let lastFrame = 0;
  let tipTimer = 0;
  let stageW = 1200;
  let stageH = 340;
  let dpr = 1;
  let inViewport = false;
  let reduceMotion = false;

  let cursor = { x: -9999, y: -9999, vx: 0, vy: 0, active: false };
  let hoveredId = -1;

  const isDark = $derived(app.theme === 'dark');
  const classes = $derived(app.bootstrap?.classes || ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'K', 'L']);
  const guides = $derived(app.bootstrap?.guides || []);
  const guideMap = $derived(Object.fromEntries(guides.map((g) => [g.label, g])));
  const wordBank = $derived(app.bootstrap?.word_bank || ['BAIK', 'ADIK', 'BACA', 'HADIAH', 'HALAL', 'KABEL']);
  const oneHandSet = $derived(new Set(app.bootstrap?.one_hand_classes || ['C', 'E', 'I', 'L']));

  const activeTargetGuide = $derived(guideMap[targetLetter] || guides[0] || null);
  const combo = $derived(streak >= 10 ? 4 : streak >= 6 ? 3 : streak >= 3 ? 2 : 1);
  const feverActive = $derived(playMode === 'challenge' && gameState === 'playing' && streak >= 3);
  const timePct = $derived(Math.max(0, Math.min(100, (timeLeft / DURATION_SEC) * 100)));
  const timeTone = $derived(timeLeft <= 5 ? 'err' : timeLeft <= 10 ? 'warn' : 'ok');

  const rankTitle = $derived(
    score >= 1800
      ? 'Master Balon BISINDO'
      : score >= 800
        ? 'Penangkap Isyarat'
        : 'Pemecah Santai'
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

  function flashTip(title, body, tone = 'ok', ms = 2400) {
    clearTimeout(tipTimer);
    tipFlash = { title, body, tone };
    tipTimer = window.setTimeout(() => {
      tipFlash = null;
    }, ms);
  }

  function desiredBallCount() {
    if (stageW < 520) return 22;
    if (stageW < 920) return 34;
    return 48;
  }

  function createBall({ dropFromTop = false, forcedKind = null, forcedLetter = null, spreadIndex = -1, totalSpread = 1 } = {}) {
    const isChallenge = playMode === 'challenge' && gameState === 'playing';
    // Varied lush sizes just like the reference ballpit (slightly bigger in challenge for crisp letters)
    const minR = isChallenge ? 30 : 24;
    const maxR = isChallenge ? 46 : 50;
    const r = minR + Math.random() * (maxR - minR);

    let x;
    if (spreadIndex >= 0) {
      const frac = (spreadIndex + 0.5) / Math.max(1, totalSpread);
      x = r + frac * Math.max(40, stageW - r * 2) + (Math.random() - 0.5) * 42;
      x = Math.max(r, Math.min(stageW - r, x));
    } else {
      x = r + Math.random() * Math.max(40, stageW - r * 2);
    }

    const y = dropFromTop
      ? -r - Math.random() * 90
      : stageH - r - Math.random() * Math.min(180, stageH * 0.52);

    let kind = forcedKind || 'letter';
    if (!forcedKind && isChallenge) {
      const rnd = Math.random();
      if (rnd < 0.08) kind = 'bonus';
      else if (rnd < 0.19) kind = 'ood';
    }

    let letter = forcedLetter;
    if (!letter) {
      if (kind === 'bonus') letter = '+3s';
      else if (kind === 'ood') letter = 'OOD';
      else letter = classes[Math.floor(Math.random() * classes.length)] || 'A';
    }

    return {
      id: nextId++,
      kind,
      letter,
      hands: kind === 'letter' ? (oneHandSet.has(letter) ? 1 : 2) : 0,
      x,
      y,
      vx: (Math.random() - 0.5) * 55,
      vy: dropFromTop ? 60 + Math.random() * 80 : (Math.random() - 0.5) * 30,
      r,
      scale: 1,
      paletteIdx: Math.floor(Math.random() * DARK_PALETTE.length),
      phase: Math.random() * Math.PI * 2,
      zOrder: Math.random(), // subtle depth variance for rich overlapping stack
    };
  }

  function seedBallpit() {
    const count = desiredBallCount();
    balls = [];
    for (let i = 0; i < count; i++) {
      balls.push(createBall({ dropFromTop: false, spreadIndex: i, totalSpread: count }));
    }
    balls.sort((a, b) => a.zOrder - b.zOrder);
    // Run a few fast settle iterations so spheres start cleanly piled at the bottom edge
    for (let step = 0; step < 14; step++) {
      resolveCollisions(0.85);
      for (const b of balls) {
        b.y = Math.min(stageH - b.r + 6, b.y + 4);
        b.x = Math.max(b.r - 12, Math.min(stageW - b.r + 12, b.x));
      }
    }
  }

  function shakeBallpit() {
    for (const b of balls) {
      b.vy -= 260 + Math.random() * 240;
      b.vx += (Math.random() - 0.5) * 240;
    }
    if (!muted) playPopSound('normal', 2);
  }

  function pickNextTarget(exclude = null) {
    if (subObjective === 'word' && wordBank.length > 0) {
      const pool = wordBank.filter((w) => w.length >= 3 && w.length <= 6 && w !== targetWord);
      const chosen = (pool.length ? pool : wordBank)[Math.floor(Math.random() * (pool.length || wordBank.length))];
      targetWord = chosen;
      wordIndex = 0;
      targetLetter = chosen[0];
    } else {
      const pool = exclude ? classes.filter((c) => c !== exclude) : classes;
      targetLetter = pool[Math.floor(Math.random() * pool.length)] || 'A';
    }
  }

  function ensureTargetBalls() {
    if (playMode !== 'challenge' || gameState !== 'playing') return;
    const matching = balls.filter((b) => b.kind === 'letter' && b.letter === targetLetter);
    const needed = Math.max(0, 3 - matching.length);
    for (let i = 0; i < needed; i++) {
      // Promote an existing random distractor OR drop a fresh target ball from top
      if (balls.length >= desiredBallCount()) {
        const candidate = balls.find((b) => b.kind === 'letter' && b.letter !== targetLetter);
        if (candidate) {
          candidate.letter = targetLetter;
          candidate.hands = oneHandSet.has(targetLetter) ? 1 : 2;
          candidate.vy -= 140; // subtle hop so user spots fresh target
          continue;
        }
      }
      balls.push(createBall({ dropFromTop: true, forcedKind: 'letter', forcedLetter: targetLetter }));
    }
  }

  function switchToRelax() {
    playMode = 'relax';
    gameState = 'idle';
    streak = 0;
    tipFlash = null;
    // Convert any OOD/bonus balls back into clean letter balls
    for (const b of balls) {
      if (b.kind !== 'letter') {
        b.kind = 'letter';
        b.letter = classes[Math.floor(Math.random() * classes.length)] || 'A';
        b.hands = oneHandSet.has(b.letter) ? 1 : 2;
      }
    }
  }

  function startChallenge(objective = subObjective) {
    playMode = 'challenge';
    subObjective = objective;
    score = 0;
    streak = 0;
    maxStreak = 0;
    poppedTotal = 0;
    correctPops = 0;
    isNewBest = false;
    timeLeft = DURATION_SEC;
    tipFlash = null;
    gameState = 'playing';

    pickNextTarget();
    // Re-seed pile with challenge balls (includes Bonus +3s & OOD spheres)
    const count = Math.min(34, desiredBallCount());
    balls = [];
    for (let i = 0; i < count; i++) {
      balls.push(createBall({ dropFromTop: true, spreadIndex: i, totalSpread: count }));
    }
    ensureTargetBalls();
    if (!muted) playPopSound('bonus');
  }

  function endChallenge() {
    gameState = 'gameover';
    if (score > bestScore) {
      bestScore = score;
      saveBest(score);
      isNewBest = true;
    }
  }

  function spawnPopFX(x, y, color, labelText, textColor, isPrism = false) {
    shockwaves.push({ x, y, color, t: 0, dur: 0.28, r0: 16, r1: 72 });
    const count = reduceMotion ? 4 : isPrism ? 14 : 10;
    const prism = ['#4F46E5', '#9333EA', '#F59E0B', '#38BDF8', '#10B981'];
    for (let i = 0; i < count; i++) {
      const ang = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.35;
      const spd = 95 + Math.random() * 145;
      shards.push({
        x,
        y,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - 45,
        r: 2.2 + Math.random() * 2.5,
        color: isPrism ? prism[i % prism.length] : color,
        t: 0,
        dur: 0.52 + Math.random() * 0.14,
      });
    }
    if (labelText) {
      popups.push({ x, y: y - 12, text: labelText, color: textColor || color, t: 0, dur: 0.85 });
    }
  }

  function popBall(idx) {
    const b = balls[idx];
    if (!b) return;
    const pal = isDark ? DARK_PALETTE : LIGHT_PALETTE;
    const col = b.kind === 'ood' ? OOD_STYLE.mid : b.kind === 'bonus' ? BONUS_STYLE.rim : pal[b.paletteIdx % pal.length].mid;

    // Gentle shockwave impulse to nearby spheres in the ballpit!
    for (const other of balls) {
      if (other.id === b.id) continue;
      const dx = other.x - b.x;
      const dy = other.y - b.y;
      const dist = Math.hypot(dx, dy);
      if (dist > 1 && dist < 150) {
        const imp = (1 - dist / 150) * 210;
        other.vx += (dx / dist) * imp;
        other.vy += (dy / dist) * imp - 60;
      }
    }

    balls.splice(idx, 1);
    hasPoppedOnce = true;

    // Drop a replacement glossy ball gracefully from above so the pile stays lush!
    balls.push(createBall({ dropFromTop: true }));

    // 1. RELAX BALLPIT MODE
    if (playMode === 'relax' || gameState !== 'playing') {
      relaxPopped += 1;
      if (!muted) playPopSound('normal', relaxPopped % 6);
      spawnPopFX(b.x, b.y, col, b.letter, col, false);
      const g = guideMap[b.letter];
      if (g) {
        flashTip(`Huruf ${g.label} · ${g.hands} Tangan`, g.tip, 'ok', 2800);
      }
      return;
    }

    // 2. CHALLENGE 30s MODE
    poppedTotal += 1;

    if (b.kind === 'bonus') {
      timeLeft = Math.min(DURATION_SEC + 9, timeLeft + 3);
      score += 250;
      if (!muted) playPopSound('bonus');
      spawnPopFX(b.x, b.y, '#38BDF8', '+3s  +250', '#FBBF24', true);
      flashTip('Bonus Prism!', '+3 detik & +250 poin bonus.', 'ok', 1500);
      return;
    }

    if (b.kind === 'ood') {
      streak = 0;
      timeLeft = Math.max(0, timeLeft - 3);
      if (!muted) playPopSound('ood');
      spawnPopFX(b.x, b.y, '#EF4444', 'OOD -3s', '#EF4444');
      flashTip('Balon OOD (Anomali)!', 'Hindari balon merah di luar distribusi A–L (-3s).', 'err', 1700);
      if (timeLeft <= 0) endChallenge();
      return;
    }

    if (b.letter === targetLetter) {
      streak += 1;
      if (streak > maxStreak) maxStreak = streak;
      correctPops += 1;
      const mult = streak >= 10 ? 4 : streak >= 6 ? 3 : streak >= 3 ? 2 : 1;
      const pts = 100 * mult;
      score += pts;
      if (!muted) playPopSound('correct', streak);
      spawnPopFX(b.x, b.y, '#10B981', mult > 1 ? `+${pts} ×${mult}` : `+${pts}`, '#10B981', mult >= 3);

      if (subObjective === 'word') {
        if (wordIndex + 1 < targetWord.length) {
          wordIndex += 1;
          targetLetter = targetWord[wordIndex];
        } else {
          score += 200;
          flashTip(`Kata "${targetWord}" Selesai!`, '+200 poin bonus rangkaian kata.', 'ok', 1500);
          pickNextTarget();
        }
      } else {
        pickNextTarget(b.letter);
      }
      ensureTargetBalls();
    } else {
      streak = 0;
      timeLeft = Math.max(0, timeLeft - 1.5);
      if (!muted) playPopSound('wrong');
      spawnPopFX(b.x, b.y, '#EF4444', `${b.letter} -1.5s`, '#EF4444');
      flashTip(
        `Itu huruf ${b.letter}`,
        subObjective === 'word'
          ? `Cari balon "${targetLetter}" untuk melengkapi "${targetWord}".`
          : 'Amati pose tangan pada target di atas.',
        'warn',
        1250
      );
      if (timeLeft <= 0) endChallenge();
    }
  }

  function resolveCollisions(stiffness = 0.65) {
    const n = balls.length;
    for (let i = 0; i < n; i++) {
      const a = balls[i];
      for (let j = i + 1; j < n; j++) {
        const b = balls[j];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const minDist = (a.r + b.r) * 0.92; // slight cozy overlap for lush 3D pile depth
        const distSq = dx * dx + dy * dy;
        if (distSq < minDist * minDist && distSq > 0.0001) {
          const dist = Math.sqrt(distSq);
          const overlap = (minDist - dist) * 0.5 * stiffness;
          const nx = dx / dist;
          const ny = dy / dist;

          a.x -= nx * overlap;
          a.y -= ny * overlap;
          b.x += nx * overlap;
          b.y += ny * overlap;

          // Elastic impulse transfer along normal
          const rvx = b.vx - a.vx;
          const rvy = b.vy - a.vy;
          const velAlongNormal = rvx * nx + rvy * ny;
          if (velAlongNormal < 0) {
            const restitution = 0.28;
            const jImp = -(1 + restitution) * velAlongNormal * 0.5;
            a.vx -= jImp * nx;
            a.vy -= jImp * ny;
            b.vx += jImp * nx;
            b.vy += jImp * ny;
          }
        }
      }
    }
  }

  function handlePointerDown(e) {
    if (!canvasEl || gameState === 'gameover') return;
    const rect = canvasEl.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;

    for (let i = balls.length - 1; i >= 0; i--) {
      const b = balls[i];
      const dx = px - b.x;
      const dy = py - b.y;
      const hitR = b.r * b.scale + 6;
      if (dx * dx + dy * dy <= hitR * hitR) {
        popBall(i);
        return;
      }
    }
  }

  function handlePointerMove(e) {
    if (!canvasEl) return;
    const rect = canvasEl.getBoundingClientRect();
    const nx = e.clientX - rect.left;
    const ny = e.clientY - rect.top;
    if (cursor.active) {
      cursor.vx = nx - cursor.x;
      cursor.vy = ny - cursor.y;
    }
    cursor.x = nx;
    cursor.y = ny;
    cursor.active = true;
  }

  function handlePointerLeave() {
    cursor.active = false;
    cursor.vx = 0;
    cursor.vy = 0;
    hoveredId = -1;
  }

  function drawGlossySphere(ctx, b, nowSec, dark) {
    const pal = dark ? DARK_PALETTE : LIGHT_PALETTE;
    const st =
      b.kind === 'ood'
        ? OOD_STYLE
        : b.kind === 'bonus'
          ? BONUS_STYLE
          : pal[b.paletteIdx % pal.length];

    const r = b.r * b.scale;
    ctx.save();
    ctx.translate(b.x, b.y);

    // 1. Soft 3D drop shadow onto balls behind/below
    ctx.save();
    ctx.shadowColor = dark ? 'rgba(0, 0, 0, 0.58)' : 'rgba(15, 23, 42, 0.18)';
    ctx.shadowBlur = dark ? 18 : 16;
    ctx.shadowOffsetY = 6;

    // Main 3D spherical lighting gradient (top-left light source)
    const grad = ctx.createRadialGradient(-r * 0.34, -r * 0.36, r * 0.08, 0, 0, r * 1.05);
    grad.addColorStop(0, st.hi);
    grad.addColorStop(0.36, st.mid);
    grad.addColorStop(0.86, st.deep);
    grad.addColorStop(1, st.rim);

    ctx.beginPath();
    ctx.arc(0, 0, r, 0, Math.PI * 2);
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.restore();

    // 2. Subtle inner bounce light crescent at bottom-right (gives genuine 3D ballpit volume)
    ctx.save();
    ctx.beginPath();
    ctx.arc(0, 0, r - 0.5, 0, Math.PI * 2);
    ctx.clip();

    const bounce = ctx.createRadialGradient(r * 0.42, r * 0.45, r * 0.05, r * 0.35, r * 0.4, r * 0.72);
    bounce.addColorStop(0, dark ? 'rgba(255, 255, 255, 0.24)' : 'rgba(255, 255, 255, 0.48)');
    bounce.addColorStop(1, 'transparent');
    ctx.fillStyle = bounce;
    ctx.fillRect(-r, -r, r * 2, r * 2);

    // Glossy specular top-left highlight (matching glossy glass/vinyl balls in screenshot)
    ctx.beginPath();
    ctx.ellipse(-r * 0.32, -r * 0.36, r * 0.26, r * 0.14, -0.58, 0, Math.PI * 2);
    ctx.fillStyle = dark ? 'rgba(255, 255, 255, 0.42)' : 'rgba(255, 255, 255, 0.72)';
    ctx.fill();

    ctx.beginPath();
    ctx.arc(-r * 0.46, -r * 0.18, Math.max(1.8, r * 0.065), 0, Math.PI * 2);
    ctx.fillStyle = dark ? 'rgba(255, 255, 255, 0.32)' : 'rgba(255, 255, 255, 0.58)';
    ctx.fill();
    ctx.restore();

    // 3. Special Rim Accent (Bonus Prism / OOD Danger / Hover Ring)
    if (b.kind === 'bonus') {
      const pGrad = ctx.createLinearGradient(-r, -r, r, r);
      pGrad.addColorStop(0, '#4F46E5');
      pGrad.addColorStop(0.35, '#9333EA');
      pGrad.addColorStop(0.68, '#F59E0B');
      pGrad.addColorStop(1, '#38BDF8');
      ctx.beginPath();
      ctx.arc(0, 0, r, 0, Math.PI * 2);
      ctx.strokeStyle = pGrad;
      ctx.lineWidth = 2.6;
      ctx.stroke();
    } else if (b.kind === 'ood') {
      ctx.beginPath();
      ctx.arc(0, 0, r - 1, 0, Math.PI * 2);
      ctx.setLineDash([5, 3]);
      ctx.strokeStyle = '#FCA5A5';
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.setLineDash([]);
    } else if (b.id === hoveredId) {
      ctx.beginPath();
      ctx.arc(0, 0, r, 0, Math.PI * 2);
      ctx.strokeStyle = dark ? 'rgba(255, 255, 255, 0.65)' : 'rgba(9, 9, 11, 0.45)';
      ctx.lineWidth = 1.6;
      ctx.stroke();
    }

    // 4. Letter Emboss — subtle & refined in Relax mode, crisp & bold in Challenge mode
    const showBold = playMode === 'challenge' && gameState === 'playing';
    if (showBold || r >= 30 || b.id === hoveredId) {
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      if (b.kind === 'bonus') {
        ctx.fillStyle = '#FFFFFF';
        ctx.font = `800 ${Math.round(r * 0.46)}px "Plus Jakarta Sans", "Inter", sans-serif`;
        ctx.fillText('+3s', 0, 1);
      } else if (b.kind === 'ood') {
        ctx.fillStyle = '#FFFFFF';
        ctx.font = `800 ${Math.round(r * 0.42)}px "Plus Jakarta Sans", "Inter", sans-serif`;
        ctx.fillText('OOD', 0, 1);
      } else {
        ctx.fillStyle = showBold
          ? '#FFFFFF'
          : dark
            ? 'rgba(255, 255, 255, 0.74)'
            : 'rgba(9, 9, 11, 0.56)';
        ctx.font = `800 ${Math.round(r * (showBold ? 0.64 : 0.5))}px "Plus Jakarta Sans", "Inter", sans-serif`;
        ctx.fillText(b.letter, 0, 1);
      }
    }

    ctx.restore();
  }

  function stepAndRender(now) {
    rafId = 0;
    if (!inViewport || !canvasEl) return;

    const dt = Math.min(0.035, Math.max(0.001, (now - lastFrame) / 1000));
    lastFrame = now;
    const nowSec = now / 1000;

    // 1. Challenge timer
    if (playMode === 'challenge' && gameState === 'playing') {
      timeLeft = Math.max(0, timeLeft - dt);
      if (timeLeft <= 0) {
        endChallenge();
      }
    }

    // 2. Gravity & Interactive Cursor Scattering Physics
    const gravity = reduceMotion ? 260 : 760;
    const damping = Math.pow(0.96, dt * 60);

    hoveredId = -1;
    if (cursor.active && gameState !== 'gameover') {
      for (let i = balls.length - 1; i >= 0; i--) {
        const b = balls[i];
        const dx = cursor.x - b.x;
        const dy = cursor.y - b.y;
        if (dx * dx + dy * dy <= (b.r + 4) * (b.r + 4)) {
          hoveredId = b.id;
          break;
        }
      }
    }

    for (const b of balls) {
      b.vy += gravity * dt;

      // Gentle cursor collider pushes & ripples nearby balls (React Bits Ballpit feel!)
      if (cursor.active && !reduceMotion && gameState !== 'gameover') {
        const dx = b.x - cursor.x;
        const dy = b.y - cursor.y;
        const dist = Math.hypot(dx, dy);
        const pushRad = b.r + 54;
        if (dist > 1 && dist < pushRad) {
          const strength = (1 - dist / pushRad);
          const cursorSpeed = Math.min(28, Math.hypot(cursor.vx, cursor.vy));
          const pushForce = (280 + cursorSpeed * 26) * strength * dt;
          b.vx += (dx / dist) * pushForce;
          b.vy += (dy / dist) * pushForce - 65 * strength * dt;
        }
      }

      b.vx *= damping;
      b.vy *= damping;
      b.x += b.vx * dt;
      b.y += b.vy * dt;

      // Floor & side walls (flush along very bottom edge of the page, slight bleed on left/right like reference!)
      const floorY = stageH - b.r + 8;
      if (b.y > floorY) {
        b.y = floorY;
        if (Math.abs(b.vy) > 40) b.vy = -b.vy * 0.28;
        else b.vy = 0;
        b.vx *= 0.92;
      }
      if (b.x < b.r - 14) {
        b.x = b.r - 14;
        b.vx = Math.abs(b.vx) * 0.45;
      } else if (b.x > stageW - b.r + 14) {
        b.x = stageW - b.r + 14;
        b.vx = -Math.abs(b.vx) * 0.45;
      }

      const targetScale = b.id === hoveredId ? 1.07 : 1;
      b.scale += (targetScale - b.scale) * Math.min(1, dt * 14);
    }

    // Smooth cursor velocity decay
    cursor.vx *= 0.7;
    cursor.vy *= 0.7;

    // 2 iterations of sphere-sphere stacking collision resolution
    resolveCollisions(0.7);
    resolveCollisions(0.5);

    // 3. Render HiDPI Canvas
    const ctx = canvasEl.getContext('2d');
    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, stageW, stageH);

    for (const b of balls) {
      drawGlossySphere(ctx, b, nowSec, isDark);
    }

    // Pop shockwaves
    for (let i = shockwaves.length - 1; i >= 0; i--) {
      const sw = shockwaves[i];
      sw.t += dt;
      if (sw.t >= sw.dur) {
        shockwaves.splice(i, 1);
        continue;
      }
      const p = sw.t / sw.dur;
      const rad = sw.r0 + (sw.r1 - sw.r0) * (1 - Math.pow(1 - p, 2));
      ctx.save();
      ctx.beginPath();
      ctx.arc(sw.x, sw.y, rad, 0, Math.PI * 2);
      ctx.strokeStyle = sw.color;
      ctx.globalAlpha = (1 - p) * 0.85;
      ctx.lineWidth = 2.4 * (1 - p * 0.5);
      ctx.stroke();
      ctx.restore();
    }

    // Popped shard droplets
    for (let i = shards.length - 1; i >= 0; i--) {
      const sh = shards[i];
      sh.t += dt;
      if (sh.t >= sh.dur) {
        shards.splice(i, 1);
        continue;
      }
      sh.vy += 320 * dt;
      sh.x += sh.vx * dt;
      sh.y += sh.vy * dt;
      const alpha = 1 - sh.t / sh.dur;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.fillStyle = sh.color;
      ctx.beginPath();
      ctx.arc(sh.x, sh.y, sh.r * (0.4 + 0.6 * alpha), 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    // Floating score popups
    for (let i = popups.length - 1; i >= 0; i--) {
      const pu = popups[i];
      pu.t += dt;
      if (pu.t >= pu.dur) {
        popups.splice(i, 1);
        continue;
      }
      const p = pu.t / pu.dur;
      ctx.save();
      ctx.globalAlpha = 1 - Math.pow(p, 1.7);
      ctx.font = '800 16px "Plus Jakarta Sans", "Inter", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = pu.color;
      ctx.fillText(pu.text, pu.x, pu.y - p * 44);
      ctx.restore();
    }

    ctx.restore();
    canvasEl.style.cursor = hoveredId !== -1 ? 'pointer' : 'grab';
    rafId = requestAnimationFrame(stepAndRender);
  }

  function startLoop() {
    if (rafId || !inViewport) return;
    lastFrame = performance.now();
    rafId = requestAnimationFrame(stepAndRender);
  }

  function stopLoop() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
  }

  onMount(() => {
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    reduceMotion = Boolean(mq?.matches);
    const onMotion = () => { reduceMotion = Boolean(mq?.matches); };
    mq?.addEventListener('change', onMotion);

    const syncSize = () => {
      if (!stageEl || !canvasEl) return;
      const rect = stageEl.getBoundingClientRect();
      stageW = Math.max(300, Math.round(rect.width));
      stageH = Math.max(260, Math.round(rect.height));
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvasEl.width = Math.round(stageW * dpr);
      canvasEl.height = Math.round(stageH * dpr);
      canvasEl.style.width = `${stageW}px`;
      canvasEl.style.height = `${stageH}px`;
      if (balls.length === 0) seedBallpit();
    };

    const ro = new ResizeObserver(syncSize);
    if (stageEl) ro.observe(stageEl);

    const io = new IntersectionObserver(
      (entries) => {
        const visible = entries.some((e) => e.isIntersecting);
        inViewport = visible;
        if (visible) {
          syncSize();
          startLoop();
        } else {
          stopLoop();
        }
      },
      { threshold: 0.05 }
    );
    if (sectionEl) io.observe(sectionEl);

    const onVis = () => {
      if (document.hidden) stopLoop();
      else if (inViewport) startLoop();
    };

    document.addEventListener('visibilitychange', onVis);
    syncSize();

    return () => {
      clearTimeout(tipTimer);
      stopLoop();
      ro.disconnect();
      io.disconnect();
      mq?.removeEventListener('change', onMotion);
      document.removeEventListener('visibilitychange', onVis);
    };
  });

  onDestroy(() => {
    clearTimeout(tipTimer);
    stopLoop();
  });
</script>

<!-- Full-Bleed Footer Ballpit — flush along the very bottom edge of the page -->
<section bind:this={sectionEl} id="balloon-game" class="ballpit-footer" class:fever={feverActive} aria-label="Pecahkan Balon BISINDO">
  <!-- Minimal Floating Control Strip (zero heavy card frame) -->
  <div class="bp-controls-bar">
    <div class="bp-ctrl-left">
      {#if playMode === 'relax'}
        <span class="bp-label">Pecahkan Balon BISINDO</span>
        <span class="mono bp-stat">Pecah: <strong><CountUp to={relaxPopped} decimals={0} delay={0} duration={240} /></strong></span>
        {#if !hasPoppedOnce}
          <span class="hand-note bp-hint">geser kursor atau klik bola di bawah!</span>
        {/if}
      {:else}
        <span class="mono bp-stat">Skor: <strong><CountUp to={score} decimals={0} delay={0} duration={220} /></strong></span>
        <span class="mono bp-stat muted">Rekor: <strong>{bestScore}</strong></span>
        <span class="mono bp-stat" class:ok={combo >= 2} class:amber={combo >= 3}>×{combo} ({streak})</span>
        <span class="mono bp-stat {timeTone}"><strong>{timeLeft.toFixed(1)}s</strong></span>
        {#if feverActive}
          <span class="tag tag-accent">FEVER ×{combo}</span>
        {/if}
      {/if}
    </div>

    <div class="bp-ctrl-right">
      {#if playMode === 'challenge'}
        <div class="sub-seg" role="group" aria-label="Target Tantangan">
          <button
            type="button"
            class="sub-seg-btn"
            class:active={subObjective === 'pose'}
            onclick={() => startChallenge('pose')}
          >
            Tebak Pose
          </button>
          <button
            type="button"
            class="sub-seg-btn"
            class:active={subObjective === 'word'}
            onclick={() => startChallenge('word')}
          >
            Eja Kata
          </button>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" onclick={switchToRelax}>Mode Santai</button>
      {:else}
        <button type="button" class="btn btn-ghost btn-sm" onclick={shakeBallpit} title="Lontarkan semua bola ke atas">
          <Icon name="sparkles" size={12} />
          <span>Kocok</span>
        </button>
        <Magnet padding={24} strength={5}>
          <button type="button" class="btn btn-ink btn-sm" onclick={() => startChallenge('pose')}>
            <span>Tantangan 30s</span>
            <Icon name="arrow-right" size={12} />
          </button>
        </Magnet>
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
    </div>
  </div>

  {#if playMode === 'challenge' && gameState === 'playing'}
    <div class="bp-timer-track">
      <div class="bp-timer-fill {timeTone}" style="width:{timePct}%"></div>
    </div>
  {/if}

  <!-- Full-Width Edge-to-Edge Interactive Ballpit Canvas -->
  <div bind:this={stageEl} class="bp-stage" class:challenge-tall={playMode === 'challenge'}>
    <canvas
      bind:this={canvasEl}
      class="bp-canvas"
      onpointerdown={handlePointerDown}
      onpointermove={handlePointerMove}
      onpointerleave={handlePointerLeave}
    ></canvas>

    <!-- Floating Target HUD during 30s Challenge -->
    {#if playMode === 'challenge' && gameState === 'playing'}
      <div class="bp-target-hud" transition:fade={{ duration: 150 }}>
        {#if subObjective === 'pose' && activeTargetGuide}
          <div class="bp-target-skel">
            <HandCanvas features={activeTargetGuide.medoid_features} width={140} height={96} light={!isDark} />
          </div>
          <div>
            <span class="label-xs">Pecahkan bola huruf ini</span>
            <div style="display:flex;align-items:center;gap:6px;margin-top:4px;">
              <span class="tag tag-accent">{activeTargetGuide.hands} Tangan</span>
              <span class="mono" style="font-size:10.5px;color:var(--ink-muted);">Hindari OOD</span>
            </div>
          </div>
        {:else}
          <div class="bp-word-hud">
            <span class="label-xs">Eja Kata BISINDO</span>
            <div class="bp-word-tiles">
              {#each targetWord.split('') as ch, idx}
                <span class="wt-cell mono" class:done={idx < wordIndex} class:now={idx === wordIndex}>{ch}</span>
              {/each}
            </div>
          </div>
        {/if}
      </div>
    {/if}

    <!-- Subtle Floating Anatomy Tip Pill on Pop -->
    {#if tipFlash}
      <div class="bp-tip-toast {tipFlash.tone}" transition:fade={{ duration: 140 }}>
        <strong>{tipFlash.title}</strong>
        <span>— {tipFlash.body}</span>
      </div>
    {/if}

    <!-- Game Over Overlay -->
    {#if playMode === 'challenge' && gameState === 'gameover'}
      <div class="bp-gameover" transition:fade={{ duration: 160 }}>
        {#if isNewBest}
          <div class="go-particles" aria-hidden="true">
            <Particles count={42} color="rgba(16, 185, 129, 0.78)" linkColor="rgba(56, 189, 248, 0.22)" speed={0.5} />
          </div>
        {/if}
        <div class="go-card" in:scale={{ start: 0.95, duration: 180 }}>
          {#if isNewBest}
            <span class="tag tag-ok" style="margin-bottom:8px;">Rekor Pribadi Baru!</span>
          {/if}
          <h3 class="go-rank"><DecryptedText text={rankTitle} speed={26} /></h3>
          <div class="go-score tabular"><CountUp to={score} decimals={0} delay={70} /></div>
          <div class="go-stats mono">
            <span>Pecah: <strong>{poppedTotal}</strong></span>
            <span>·</span>
            <span>Tepat: <strong style="color:var(--ok);">{correctPops}</strong></span>
            <span>·</span>
            <span>Max Streak: <strong style="color:var(--accent-text);">{maxStreak}</strong></span>
          </div>
          <div class="go-actions">
            <button type="button" class="btn btn-ink btn-sm" onclick={() => startChallenge(subObjective)}>Main Lagi</button>
            <button type="button" class="btn btn-sm" onclick={switchToRelax}>Kembali Santai</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick={() => app.navigate('academy', { mode: 'quiz', autoStartQuiz: true })}>
              Lanjut ke Kuis →
            </button>
          </div>
        </div>
      </div>
    {/if}
  </div>
</section>

<style>
  .ballpit-footer {
    position: relative;
    width: 100%;
    margin-top: 8px;
    overflow: hidden;
    background: var(--bg-canvas);
  }

  .ballpit-footer.fever {
    box-shadow: inset 0 2px 0 0 #10B981;
  }

  .bp-controls-bar {
    max-width: var(--container-max);
    margin: 0 auto;
    padding: 8px 28px 4px 28px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }

  .bp-ctrl-left,
  .bp-ctrl-right {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
  }

  .bp-label {
    font-family: var(--font-display);
    font-size: 13px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--ink);
  }

  .bp-stat {
    font-size: 12px;
    color: var(--ink-secondary);
  }

  .bp-stat strong { color: var(--ink); }
  .bp-stat.muted { color: var(--ink-muted); }
  .bp-stat.ok { color: var(--ok); }
  .bp-stat.warn, .bp-stat.amber { color: var(--accent-text); }
  .bp-stat.err { color: var(--err); }

  .bp-hint {
    font-size: 17px;
    color: var(--ink-muted);
  }

  .sub-seg {
    display: inline-flex;
    padding: 2px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
    gap: 2px;
  }

  .sub-seg-btn {
    height: 24px;
    padding: 0 10px;
    border: none;
    border-radius: var(--radius-pill);
    background: transparent;
    color: var(--ink-muted);
    font-size: 11px;
    font-weight: 500;
    cursor: pointer;
  }

  .sub-seg-btn.active {
    background: var(--action-bg);
    color: var(--action-ink);
    font-weight: 600;
  }

  .bp-timer-track {
    max-width: var(--container-max);
    margin: 4px auto 0 auto;
    padding: 0 28px;
  }

  .bp-timer-fill {
    height: 3px;
    border-radius: var(--radius-pill);
    background: var(--ok);
    transition: width 80ms linear, background 200ms ease;
  }

  .bp-timer-fill.warn { background: var(--warn); }
  .bp-timer-fill.err { background: var(--err); }

  /* Full-Bleed Edge-to-Edge Ballpit Canvas Flush at Bottom of Page */
  .bp-stage {
    position: relative;
    width: 100%;
    height: 290px;
    overflow: hidden;
    user-select: none;
    -webkit-user-select: none;
    touch-action: manipulation;
    transition: height 280ms var(--ease);
  }

  .bp-stage.challenge-tall {
    height: 390px;
  }

  .bp-canvas {
    position: absolute;
    inset: 0;
    display: block;
    z-index: 2;
  }

  /* Floating Glass Target HUD (Top-Center above the stacked spheres) */
  .bp-target-hud {
    position: absolute;
    top: 10px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 8;
    pointer-events: none;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 8px 14px;
    border-radius: 14px;
    background: rgba(18, 18, 21, 0.86);
    border: 1px solid rgba(255, 255, 255, 0.14);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
    box-shadow: 0 16px 36px -14px rgba(0, 0, 0, 0.85);
  }

  :global([data-theme="light"]) .bp-target-hud {
    background: rgba(255, 255, 255, 0.92);
    border-color: rgba(9, 9, 11, 0.14);
    box-shadow: var(--shadow-card);
  }

  .bp-target-skel {
    width: 96px;
    height: 66px;
    border-radius: 8px;
    overflow: hidden;
    border: 1px solid var(--line);
    background: var(--bg-stage);
    flex-shrink: 0;
  }

  .bp-word-hud {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
    padding: 2px 6px;
  }

  .bp-word-tiles { display: flex; gap: 6px; }

  .wt-cell {
    width: 28px;
    height: 28px;
    border-radius: 7px;
    display: grid;
    place-items: center;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    font-size: 13px;
    font-weight: 700;
    color: var(--ink-muted);
  }

  .wt-cell.done { border-color: var(--ok-border); background: var(--ok-bg); color: var(--ok); }
  .wt-cell.now { border-color: var(--accent); background: var(--accent-soft); color: var(--accent-text); }

  /* Floating Anatomy Tip Pill */
  .bp-tip-toast {
    position: absolute;
    top: 10px;
    left: 24px;
    z-index: 8;
    pointer-events: none;
    max-width: min(560px, calc(100% - 48px));
    padding: 7px 13px;
    border-radius: var(--radius-pill);
    background: rgba(9, 9, 11, 0.85);
    backdrop-filter: blur(8px);
    border: 1px solid var(--ok-border);
    font-size: 12px;
    color: #F4F4F5;
    display: inline-flex;
    flex-wrap: wrap;
    gap: 5px;
  }

  .bp-tip-toast strong { color: #34D399; }
  .bp-tip-toast.warn { border-color: var(--warn-border); }
  .bp-tip-toast.warn strong { color: #FBBF24; }
  .bp-tip-toast.err { border-color: var(--err-border); }
  .bp-tip-toast.err strong { color: #FCA5A5; }

  :global([data-theme="light"]) .bp-tip-toast {
    background: rgba(255, 255, 255, 0.92);
    color: #18181B;
  }

  /* Game Over Overlay */
  .bp-gameover {
    position: absolute;
    inset: 0;
    z-index: 12;
    background: rgba(9, 9, 11, 0.72);
    backdrop-filter: blur(8px);
    display: grid;
    place-items: center;
    padding: 16px;
  }

  :global([data-theme="light"]) .bp-gameover {
    background: rgba(250, 250, 250, 0.78);
  }

  .go-particles { position: absolute; inset: 0; pointer-events: none; }

  .go-card {
    position: relative;
    z-index: 2;
    width: 100%;
    max-width: 440px;
    padding: 22px 24px;
    border-radius: 16px;
    background: var(--bg-surface);
    border: 1px solid var(--line-strong);
    text-align: center;
    box-shadow: 0 24px 54px -18px rgba(0, 0, 0, 0.9);
  }

  .go-rank {
    font-family: var(--font-display);
    font-size: 22px;
    font-weight: 800;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .go-score {
    font-family: var(--font-display);
    font-size: 46px;
    font-weight: 800;
    letter-spacing: -0.04em;
    color: var(--ok);
    line-height: 1.05;
    margin: 6px 0 10px 0;
  }

  .go-stats {
    display: inline-flex;
    align-items: center;
    flex-wrap: wrap;
    justify-content: center;
    gap: 8px;
    font-size: 12px;
    color: var(--ink-secondary);
    margin-bottom: 16px;
  }

  .go-actions {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    gap: 8px;
  }

  @media (max-width: 680px) {
    .bp-controls-bar,
    .bp-timer-track { padding-left: 16px; padding-right: 16px; }
    .bp-stage { height: 240px; }
    .bp-stage.challenge-tall { height: 340px; }
    .bp-tip-toast { left: 12px; right: 12px; max-width: calc(100% - 24px); }
  }
</style>
