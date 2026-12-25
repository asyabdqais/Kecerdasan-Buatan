<script>
  import { onDestroy } from 'svelte';
  import { app } from '../lib/store.svelte.js';
  import { apiPredict } from '../lib/api.js';
  import {
    HAND_CONNECTIONS,
    ensureMediaPipe,
    detectHandsForVideo,
    extractFeatures128,
  } from '../lib/mediapipe.js';
  import ObsidianCard from './ObsidianCard.svelte';
  import Icon from './Icon.svelte';

  const TRIGGER_SLOTS = [
    { id: 0, badge: '0 Jari', short: 'Kepalan', letters: ['A', 'E'] },
    { id: 1, badge: '1 Jari', short: 'Telunjuk', letters: ['D', 'I'] },
    { id: 2, badge: '2 Jari', short: 'Peace / V', letters: ['K', 'L'] },
    { id: 3, badge: '3 Jari', short: 'Tiga Jari', letters: ['F', 'G'] },
    { id: 4, badge: '4 Jari', short: 'Empat Jari', letters: ['B', 'H'] },
    { id: 5, badge: '5 Jari', short: 'Terbuka', letters: ['C'] },
    { id: 6, badge: '2 Tangan', short: 'Dekat / Hati', letters: [] },
  ];

  const PRESETS = {
    luka_hati: {
      name: 'Luka Hati',
      lines: [
        'Diam-diam aku masih mengingatmu...',
        'Satu luka yang tak pernah benar-benar pergi.',
        'Dua hati pernah searah, lalu memilih sunyi.',
        'Tiga hal tersisa: rindu, jarak, dan kenangan.',
        'Berkali-kali mencoba lupa, tetap namamu yang pulang.',
        'Akhirnya kulepas perlahan, tanpa menyalahkan siapa pun.',
        'Semoga bahagiamu utuh, meski bukan denganku.',
      ],
    },
    galau_tenang: {
      name: 'Galau Tenang',
      lines: [
        'Malam terlalu jujur pada isi kepala.',
        'Satu pesan tak terkirim, cukup jadi cerita.',
        'Kita belajar dewasa dari hal yang tak selesai.',
        'Pelan-pelan, langkah ini mulai terasa ringan.',
        'Tak semua yang indah harus dimiliki selamanya.',
        'Kini aku berdamai dengan sepi dan waktu.',
        'Terima kasih pernah singgah dan mengajarkan arti hangat.',
      ],
    },
    edukasi_bisindo: {
      name: 'Edukasi BISINDO',
      lines: [
        'BISINDO adalah bahasa isyarat alami komunitas Tuli Indonesia.',
        'Satu gerakan tangan membawa makna yang setara dengan suara.',
        'Dua puluh satu sendi dibaca presisi dalam ruang 128-D.',
        'Komunikasi inklusif dimulai dari kemauan untuk memahami.',
        'Belajar abjad isyarat membuka ruang interaksi tanpa batas.',
        'Setiap jari berbicara dengan ketulusan yang nyata.',
        'Teknologi hadir untuk menjembatani, bukan menggantikan rasa.',
      ],
    },
  };

  const COLOR_THEMES = {
    luka_hati: {
      label: 'Luka Hati',
      bone: '#F43F5E',
      glow: 'rgba(244, 63, 94, 0.72)',
      tip: '#FFF1F2',
      trail: [244, 63, 94],
      tint: 'rgba(24, 6, 12, 0.14)',
      accentText: '#FB7185',
    },
    obsidian: {
      label: 'Obsidian',
      bone: '#FAFAFA',
      glow: 'rgba(250, 250, 250, 0.62)',
      tip: '#FFFFFF',
      trail: [244, 244, 245],
      tint: 'rgba(9, 9, 11, 0.12)',
      accentText: '#FAFAFA',
    },
    emerald: {
      label: 'Emerald',
      bone: '#10B981',
      glow: 'rgba(16, 185, 129, 0.68)',
      tip: '#ECFDF5',
      trail: [16, 185, 129],
      tint: 'rgba(4, 22, 16, 0.12)',
      accentText: '#34D399',
    },
    cyan: {
      label: 'Cyan',
      bone: '#38BDF8',
      glow: 'rgba(56, 189, 248, 0.7)',
      tip: '#F0F9FF',
      trail: [56, 189, 248],
      tint: 'rgba(6, 18, 28, 0.12)',
      accentText: '#38BDF8',
    },
  };

  const MAX_PARTICLES = 45;
  const TRAIL_LEN = 16;
  const DEBOUNCE_MS = 250;

  let triggerEngine = $state('finger'); // 'finger' | 'bisindo'
  let aspectMode = $state('9:16'); // '9:16' | '16:9'
  let colorTheme = $state('luka_hati');
  let lyricPos = $state('bottom'); // 'bottom' | 'hand'
  let showTrails = $state(true);
  let showSkeleton = $state(true);

  let presetKey = $state('luka_hati');
  let lyrics = $state([...PRESETS.luka_hati.lines]);

  let cameraActive = $state(false);
  let facingMode = $state('user'); // 'user' | 'environment'
  let videoDevices = $state([]);
  let selectedDeviceId = $state('');
  let activeSlot = $state(-1);
  let detectedBadge = $state('Siap');
  let bisindoLetter = $state('');

  // Recording state
  let isRecording = $state(false);
  let recordSeconds = $state(0);

  // Optional local audio state
  let audioName = $state('');
  let audioPlaying = $state(false);

  let videoEl = $state(null);
  let canvasEl = $state(null);
  let audioFileEl = $state(null);

  // Plain non-reactive JS state for zero-lag 60fps canvas loop
  let stream = null;
  let rafId = 0;
  let lastFrameMs = 0;
  let landmarkerRef = null;

  // Debounce & temporal smoothing
  let candidateSlot = -1;
  let candidateSince = 0;
  let committedSlot = -1;
  let inferInFlight = false;
  let lastInferMs = 0;
  let bisindoWindow = [];
  let currentBisindoLetter = '';

  // Canvas lyric animation & hand anchor
  let lyricText = '';
  let lyricChangedAt = 0;
  let smoothHandX = 0.5;
  let smoothHandY = 0.45;
  let handVisible = false;

  // Fingertip 16-frame ring buffers & micro-particles (strict cap <= 45)
  const tipTrails = new Map(); // key: `${handIdx}-${tipIdx}` -> Array<{x, y}>
  const particles = [];

  // Recorder & Web Audio pipeline
  let recCanvas = null;
  let mediaRecorder = null;
  let recordedChunks = [];
  let recTimerId = 0;
  let audioEl = null;
  let audioObjectUrl = '';
  let audioCtx = null;
  let audioSourceNode = null;
  let audioDestNode = null;

  const formattedTimer = $derived.by(() => {
    const m = String(Math.floor(recordSeconds / 60)).padStart(2, '0');
    const s = String(recordSeconds % 60).padStart(2, '0');
    return `${m}:${s}`;
  });

  onDestroy(() => {
    stopRecording(true);
    stopCamera();
    clearAudio();
  });

  function applyPreset(key) {
    presetKey = key;
    lyrics = [...PRESETS[key].lines];
    if (committedSlot >= 0 && lyrics[committedSlot]) {
      setActiveLyric(committedSlot, lyrics[committedSlot]);
    }
  }

  function updateLine(idx, val) {
    lyrics = lyrics.map((line, i) => (i === idx ? val : line));
    if (committedSlot === idx) {
      lyricText = val;
    }
  }

  function previewSlot(idx) {
    committedSlot = idx;
    activeSlot = idx;
    detectedBadge = TRIGGER_SLOTS[idx].badge;
    setActiveLyric(idx, lyrics[idx] || '');
    if (idx === 6 && canvasEl) {
      spawnClimaxBurst(canvasEl.width * 0.5, canvasEl.height * 0.45);
    }
  }

  function setActiveLyric(slotIdx, text) {
    if (lyricText !== text) {
      lyricText = text;
      lyricChangedAt = performance.now();
    }
    if (activeSlot !== slotIdx) {
      activeSlot = slotIdx;
    }
  }

  function getCanvasDims() {
    const dprCap = Math.min(window.devicePixelRatio || 1, 1.5);
    if (aspectMode === '9:16') {
      const w = Math.round(480 * Math.min(dprCap, 1.25));
      return { w, h: Math.round((w * 16) / 9) };
    }
    const w = Math.round(800 * Math.min(dprCap, 1.25));
    return { w, h: Math.round((w * 9) / 16) };
  }

  function syncCanvasSize() {
    if (!canvasEl) return;
    const { w, h } = getCanvasDims();
    if (canvasEl.width !== w || canvasEl.height !== h) {
      canvasEl.width = w;
      canvasEl.height = h;
      tipTrails.clear();
      particles.length = 0;
    }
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

  function dist2D(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  /**
   * Akurat & orientation-invariant: menghitung jari terangkat (0..5)
   * dari 21 landmark MediaPipe + mendeteksi pose 2 Tangan Dekat / Hati (slot 6).
   */
  function detectFingerSlot(hands) {
    if (!hands || hands.length === 0) return -1;

    if (hands.length >= 2) {
      const h1 = hands[0];
      const h2 = hands[1];
      const scale1 = Math.max(0.05, dist2D(h1[0], h1[9]));
      const scale2 = Math.max(0.05, dist2D(h2[0], h2[9]));
      const avgS = (scale1 + scale2) / 2;
      const idxTipGap = dist2D(h1[8], h2[8]);
      const thumbTipGap = dist2D(h1[4], h2[4]);
      const palmGap = dist2D(h1[9], h2[9]);

      // Pose Hati (ujung telunjuk & ibu jari bertemu) atau dua tangan dirapatkan
      if ((idxTipGap < avgS * 0.95 && thumbTipGap < avgS * 1.05) || palmGap < avgS * 1.45) {
        return 6;
      }
    }

    // Hitung jumlah jari terangkat pada tangan utama (ambil nilai tertinggi jika 2 tangan berjauhan)
    let bestCount = 0;
    for (const lm of hands) {
      let count = 0;
      const wrist = lm[0];

      // 4 jari panjang: Telunjuk (5-8), Tengah (9-12), Manis (13-16), Kelingking (17-20)
      const fingerSets = [
        [5, 6, 8],
        [9, 10, 12],
        [13, 14, 16],
        [17, 18, 20],
      ];
      for (const [mcp, pip, tip] of fingerSets) {
        const dTip = dist2D(wrist, lm[tip]);
        const dPip = dist2D(wrist, lm[pip]);
        const segTip = dist2D(lm[mcp], lm[tip]);
        const segPip = dist2D(lm[mcp], lm[pip]);
        if (dTip > dPip * 1.12 && segTip > segPip * 1.35) {
          count += 1;
        }
      }

      // Ibu jari: bandingkan jarak dari sendi kelingking (17) & telunjuk (5) agar invarian cermin/tangan kiri-kanan
      const dPinkyTip = dist2D(lm[17], lm[4]);
      const dPinkyIp = dist2D(lm[17], lm[3]);
      const dIndexTip = dist2D(lm[5], lm[4]);
      const dIndexIp = dist2D(lm[5], lm[3]);
      const dWristTip = dist2D(wrist, lm[4]);
      const dWristMcp = dist2D(wrist, lm[2]);
      if (dPinkyTip > dPinkyIp * 1.1 && dIndexTip > dIndexIp * 1.02 && dWristTip > dWristMcp * 1.12) {
        count += 1;
      }

      if (count > bestCount) bestCount = count;
    }

    return Math.max(0, Math.min(5, bestCount));
  }

  function mapBisindoToSlot(letter) {
    const idx = TRIGGER_SLOTS.findIndex((s) => s.letters.includes(letter));
    return idx >= 0 ? idx : 0;
  }

  function spawnMicroParticle(x, y, theme, burst = false) {
    if (particles.length >= MAX_PARTICLES) {
      particles.shift();
    }
    const angle = burst ? Math.random() * Math.PI * 2 : -Math.PI / 2 + (Math.random() - 0.5) * 1.4;
    const speed = burst ? 1.4 + Math.random() * 2.8 : 0.4 + Math.random() * 1.1;
    particles.push({
      x,
      y,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - (burst ? 0.5 : 0.3),
      r: burst ? 2.2 + Math.random() * 2.6 : 1.3 + Math.random() * 1.8,
      alpha: burst ? 0.95 : 0.72,
      decay: burst ? 0.018 + Math.random() * 0.012 : 0.022 + Math.random() * 0.016,
      rgb: burst && colorTheme === 'luka_hati' ? [251, 113, 133] : theme.trail,
    });
  }

  function spawnClimaxBurst(cx, cy) {
    const theme = COLOR_THEMES[colorTheme] || COLOR_THEMES.luka_hati;
    const count = Math.min(20, MAX_PARTICLES - Math.floor(particles.length * 0.4));
    for (let i = 0; i < count; i++) {
      spawnMicroParticle(cx, cy, theme, true);
    }
  }

  function mapLandmarkToCover(lm, vw, vh, cw, ch, mirrored) {
    // Sesuaikan koordinat normalisasi MediaPipe ke transformasi center-crop cover canvas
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

  function drawMoodyGrade(ctx, cw, ch, theme) {
    // Subtle cinematic tint that preserves natural face/hand lighting
    ctx.save();
    ctx.fillStyle = theme.tint;
    ctx.fillRect(0, 0, cw, ch);

    // Radial vignette framing edges cleanly without darkening subject center
    const grad = ctx.createRadialGradient(
      cw * 0.5,
      ch * 0.45,
      Math.min(cw, ch) * 0.26,
      cw * 0.5,
      ch * 0.5,
      Math.max(cw, ch) * 0.76
    );
    grad.addColorStop(0, 'rgba(9, 9, 11, 0)');
    grad.addColorStop(0.7, 'rgba(9, 9, 11, 0.22)');
    grad.addColorStop(1, 'rgba(9, 9, 11, 0.68)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, cw, ch);
    ctx.restore();
  }

  function drawHandFX(ctx, hands, vw, vh, cw, ch, mirrored, theme) {
    const activeKeys = new Set();

    hands.forEach((landmarks, hIdx) => {
      const pts = landmarks.map((lm) => mapLandmarkToCover(lm, vw, vh, cw, ch, mirrored));

      // Update ring buffer on index (8) and middle (12) fingertips
      if (showTrails) {
        for (const tipIdx of [8, 12]) {
          const key = `${hIdx}-${tipIdx}`;
          activeKeys.add(key);
          let buf = tipTrails.get(key);
          if (!buf) {
            buf = [];
            tipTrails.set(key, buf);
          }
          const pt = pts[tipIdx];
          buf.push({ x: pt.x, y: pt.y });
          while (buf.length > TRAIL_LEN) buf.shift();

          // Paint tapering neon trail
          if (buf.length >= 2) {
            ctx.save();
            ctx.lineCap = 'round';
            const [r, g, b] = theme.trail;
            for (let i = 1; i < buf.length; i++) {
              const t = i / buf.length;
              ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${(t * 0.85).toFixed(3)})`;
              ctx.lineWidth = Math.max(1.2, t * 6.2);
              ctx.beginPath();
              ctx.moveTo(buf[i - 1].x, buf[i - 1].y);
              ctx.lineTo(buf[i].x, buf[i].y);
              ctx.stroke();
            }
            ctx.restore();
          }

          // Emit occasional subtle micro-particle when moving
          if (buf.length >= 2 && Math.random() < 0.28) {
            const prev = buf[buf.length - 2];
            if (Math.hypot(pt.x - prev.x, pt.y - prev.y) > 2.5) {
              spawnMicroParticle(pt.x, pt.y, theme, false);
            }
          }
        }
      }

      // Draw glowing hand skeleton
      if (showSkeleton) {
        ctx.save();
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.shadowColor = theme.glow;
        ctx.shadowBlur = 12;
        ctx.strokeStyle = theme.bone;
        ctx.lineWidth = Math.max(2, cw / 230);

        for (const [a, b] of HAND_CONNECTIONS) {
          ctx.beginPath();
          ctx.moveTo(pts[a].x, pts[a].y);
          ctx.lineTo(pts[b].x, pts[b].y);
          ctx.stroke();
        }

        // Crisp luminous tips & joints
        pts.forEach((p, idx) => {
          const isTip = idx === 4 || idx === 8 || idx === 12 || idx === 16 || idx === 20;
          const r = isTip ? 4.4 : idx === 0 ? 4.8 : 2.3;
          ctx.beginPath();
          ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
          ctx.fillStyle = isTip ? theme.tip : theme.bone;
          ctx.fill();
        });
        ctx.restore();
      }
    });

    // Decay trails for absent hands cleanly
    for (const [k, buf] of tipTrails.entries()) {
      if (!activeKeys.has(k)) {
        buf.shift();
        if (buf.length === 0) tipTrails.delete(k);
      }
    }
  }

  function updateAndDrawParticles(ctx, dtScale) {
    if (particles.length === 0) return;
    ctx.save();
    for (let i = particles.length - 1; i >= 0; i--) {
      const p = particles[i];
      p.x += p.vx * dtScale;
      p.y += p.vy * dtScale;
      p.alpha -= p.decay * dtScale;
      if (p.alpha <= 0.02) {
        particles.splice(i, 1);
        continue;
      }
      const [r, g, b] = p.rgb;
      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${p.alpha.toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  function wrapCanvasText(ctx, text, maxWidth) {
    const words = text.split(/\s+/).filter(Boolean);
    const lines = [];
    let current = '';
    for (const w of words) {
      const candidate = current ? `${current} ${w}` : w;
      if (ctx.measureText(candidate).width <= maxWidth) {
        current = candidate;
      } else {
        if (current) lines.push(current);
        current = w;
      }
    }
    if (current) lines.push(current);
    return lines;
  }

  function drawKineticLyric(ctx, cw, ch, now, theme) {
    // Top-left live BISINDO floating badge when in BISINDO mode
    if (triggerEngine === 'bisindo' && currentBisindoLetter) {
      ctx.save();
      const bx = 18;
      const by = 18;
      ctx.fillStyle = 'rgba(9, 9, 11, 0.72)';
      ctx.strokeStyle = theme.bone;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.roundRect(bx, by, 54, 54, 14);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = '#FAFAFA';
      ctx.font = '800 28px "Plus Jakarta Sans", Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(currentBisindoLetter, bx + 27, by + 28);
      ctx.restore();
    }

    if (!lyricText) return;

    const elapsed = Math.max(0, now - lyricChangedAt);
    const fadeProgress = Math.min(1, elapsed / 280);
    const ease = 1 - Math.pow(1 - fadeProgress, 3);
    const yLift = (1 - ease) * 16;

    // Smooth typewriter reveal (completes within ~550-900ms depending on length)
    const charsPerSec = Math.max(28, lyricText.length * 1.45);
    const visibleChars = Math.min(lyricText.length, Math.max(1, Math.floor((elapsed / 1000) * charsPerSec)));
    const revealed = lyricText.slice(0, visibleChars);

    ctx.save();
    const fontSize = aspectMode === '9:16'
      ? Math.round(Math.max(20, cw * 0.05))
      : Math.round(Math.max(22, cw * 0.032));
    ctx.font = `700 ${fontSize}px "Plus Jakarta Sans", Inter, sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    const maxW = cw * (lyricPos === 'hand' && handVisible ? 0.72 : 0.84);
    const lines = wrapCanvasText(ctx, revealed, maxW);
    const lineHeight = fontSize * 1.32;
    const totalH = lines.length * lineHeight;

    let anchorX = cw * 0.5;
    let anchorY = ch - (aspectMode === '9:16' ? ch * 0.16 : ch * 0.15) - totalH / 2;

    if (lyricPos === 'hand' && handVisible) {
      anchorX = Math.max(cw * 0.22, Math.min(cw * 0.78, smoothHandX * cw));
      anchorY = Math.max(totalH * 0.6 + 44, Math.min(ch - totalH - 36, smoothHandY * ch - totalH - 48));
    }

    ctx.globalAlpha = ease;

    // Soft bottom shadow backdrop in cinematic bottom mode for legibility
    if (lyricPos === 'bottom') {
      const bgGrad = ctx.createLinearGradient(0, anchorY - 40, 0, ch);
      bgGrad.addColorStop(0, 'rgba(9, 9, 11, 0)');
      bgGrad.addColorStop(1, 'rgba(9, 9, 11, 0.72)');
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, anchorY - 40, cw, ch - (anchorY - 40));
    }

    ctx.shadowColor = 'rgba(0, 0, 0, 0.85)';
    ctx.shadowBlur = 16;
    ctx.shadowOffsetY = 2;
    ctx.fillStyle = '#FAFAFA';

    lines.forEach((line, idx) => {
      const y = anchorY + idx * lineHeight + yLift;
      ctx.fillText(line, anchorX, y);
    });

    // Subtle accent bar beneath lyric
    const barW = Math.min(52, cw * 0.12) * ease;
    ctx.shadowBlur = 8;
    ctx.shadowColor = theme.glow;
    ctx.fillStyle = theme.bone;
    ctx.beginPath();
    ctx.roundRect(anchorX - barW / 2, anchorY + (lines.length - 0.5) * lineHeight + 10 + yLift, barW, 2.5, 99);
    ctx.fill();

    // Subtle bottom-right watermark
    ctx.shadowBlur = 0;
    ctx.globalAlpha = 0.42;
    ctx.font = '600 11px "Geist Mono", monospace';
    ctx.textAlign = 'right';
    ctx.fillStyle = '#E4E4E7';
    ctx.fillText('ISYARAT · BISINDO', cw - 16, ch - 14);
    ctx.restore();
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
    stopCamera();
    const nextFacing = typeof opts === 'string' ? opts : (opts?.facing || facingMode);
    const nextDeviceId = typeof opts === 'object' && opts && 'deviceId' in opts ? opts.deviceId : selectedDeviceId;
    facingMode = nextFacing;
    try {
      const videoConstraints = nextDeviceId
        ? { deviceId: { exact: nextDeviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
        : { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: { ideal: facingMode } };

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
      candidateSlot = -1;
      bisindoWindow = [];
      detectedBadge = landmarkerRef ? 'Siap' : 'Memuat AI...';

      // Muat MediaPipe secara asinkron tanpa memblokir preview kamera
      ensureMediaPipe('VIDEO', (msg) => app.notify(msg))
        .then((lm) => {
          landmarkerRef = lm;
          if (stream && detectedBadge === 'Memuat AI...') {
            detectedBadge = 'Siap';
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

        const dt = Math.min(48, Math.max(8, now - lastFrameMs));
        lastFrameMs = now;
        const dtScale = dt / 16.667;

        syncCanvasSize();
        const cw = canvasEl.width;
        const ch = canvasEl.height;
        const ctx = canvasEl.getContext('2d');
        const mirrored = facingMode === 'user';
        const theme = COLOR_THEMES[colorTheme] || COLOR_THEMES.luka_hati;

        // Bersihkan canvas FX transparan — <video> hardware-native tampil 100% langsung di belakangnya
        ctx.clearRect(0, 0, cw, ch);

        const videoReady = videoEl.readyState >= 2 && videoEl.videoWidth > 0 && videoEl.videoHeight > 0;
        if (!videoReady) return;

        // 1. Apply moody cinematic grade + radial vignette di atas video transparan
        drawMoodyGrade(ctx, cw, ch, theme);

        // 2. Detect MediaPipe landmarks secara aman (monotonic timestamp + try/catch)
        const res = landmarkerRef ? detectHandsForVideo(landmarkerRef, videoEl, now) : { landmarks: [] };
        const hands = res.landmarks || [];
        const vw = videoEl.videoWidth;
        const vh = videoEl.videoHeight;

        if (hands.length > 0) {
          handVisible = true;
          const anchorLm = hands[0][9]; // middle MCP center of hand
          const mapped = mapLandmarkToCover(anchorLm, vw, vh, cw, ch, mirrored);
          smoothHandX += (mapped.x / cw - smoothHandX) * 0.18;
          smoothHandY += (mapped.y / ch - smoothHandY) * 0.18;

          // Draw trails + glowing skeleton
          drawHandFX(ctx, hands, vw, vh, cw, ch, mirrored, theme);

          if (triggerEngine === 'finger') {
            const rawSlot = detectFingerSlot(hands);
            if (rawSlot === candidateSlot) {
              if (rawSlot >= 0 && now - candidateSince >= DEBOUNCE_MS && rawSlot !== committedSlot) {
                committedSlot = rawSlot;
                const slotMeta = TRIGGER_SLOTS[rawSlot];
                detectedBadge = `${slotMeta.badge} · ${slotMeta.short}`;
                setActiveLyric(rawSlot, lyrics[rawSlot] || '');
                if (rawSlot === 6) {
                  spawnClimaxBurst(smoothHandX * cw, smoothHandY * ch);
                }
              }
            } else {
              candidateSlot = rawSlot;
              candidateSince = now;
            }
          } else if (!inferInFlight && now - lastInferMs >= 180) {
            lastInferMs = now;
            inferInFlight = true;
            const feat128 = extractFeatures128(hands);
            apiPredict(feat128, hands.length, app.activeModel)
              .then((out) => {
                if (!stream || triggerEngine !== 'bisindo') return;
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
                    const slotIdx = mapBisindoToSlot(bestLetter);
                    committedSlot = slotIdx;
                    detectedBadge = `BISINDO ${bestLetter} (${out.confidence.toFixed(0)}%)`;
                    setActiveLyric(slotIdx, lyrics[slotIdx] || '');
                  }
                }
              })
              .catch(() => {})
              .finally(() => {
                inferInFlight = false;
              });
          }
        } else {
          handVisible = false;
          candidateSlot = -1;
          for (const [k, buf] of tipTrails.entries()) {
            buf.shift();
            if (buf.length === 0) tipTrails.delete(k);
          }
        }

        // 3. Floating micro-particles
        updateAndDrawParticles(ctx, dtScale);

        // 4. Kinetic lyric overlay drawn directly onto FX canvas
        drawKineticLyric(ctx, cw, ch, now, theme);

        // 5. Saat merekam klip, gabungkan video + FX canvas ke offscreen recCanvas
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

  function stopCamera() {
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
    tipTrails.clear();
    particles.length = 0;
    if (cameraActive) {
      cameraActive = false;
      app.cameraActive = false;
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

  // ==================== OPTIONAL LOCAL AUDIO PIPELINE ====================
  function handleAudioUpload(e) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    clearAudio();

    audioObjectUrl = URL.createObjectURL(file);
    audioName = file.name;
    audioEl = new Audio(audioObjectUrl);
    audioEl.crossOrigin = 'anonymous';
    audioEl.loop = true;
    audioEl.onplay = () => { audioPlaying = true; };
    audioEl.onpause = () => { audioPlaying = false; };
    app.notify(`Audio siap: ${file.name}`);
  }

  function ensureAudioRouting() {
    if (!audioEl) return null;
    if (!audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      audioCtx = new AC();
      audioSourceNode = audioCtx.createMediaElementSource(audioEl);
      audioDestNode = audioCtx.createMediaStreamDestination();
      audioSourceNode.connect(audioCtx.destination);
      audioSourceNode.connect(audioDestNode);
    }
    if (audioCtx.state === 'suspended') {
      audioCtx.resume().catch(() => {});
    }
    return audioDestNode?.stream || null;
  }

  function toggleAudioPlayback() {
    if (!audioEl) return;
    ensureAudioRouting();
    if (audioEl.paused) {
      audioEl.play().catch(() => {});
    } else {
      audioEl.pause();
    }
  }

  function clearAudio() {
    if (audioEl) {
      audioEl.pause();
      audioEl.src = '';
      audioEl = null;
    }
    if (audioSourceNode) {
      try { audioSourceNode.disconnect(); } catch (_) {}
      audioSourceNode = null;
    }
    audioDestNode = null;
    if (audioCtx) {
      audioCtx.close().catch(() => {});
      audioCtx = null;
    }
    if (audioObjectUrl) {
      URL.revokeObjectURL(audioObjectUrl);
      audioObjectUrl = '';
    }
    audioName = '';
    audioPlaying = false;
  }

  // ==================== BUILT-IN CLIP RECORDER ====================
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

    if (!recCanvas) {
      recCanvas = document.createElement('canvas');
    }
    recCanvas.width = canvasEl.width;
    recCanvas.height = canvasEl.height;
    const rCtx = recCanvas.getContext('2d');
    if (videoEl && videoEl.readyState >= 2) {
      drawCoverVideo(rCtx, videoEl, recCanvas.width, recCanvas.height, facingMode === 'user');
    }
    rCtx.drawImage(canvasEl, 0, 0);

    const canvasStream = recCanvas.captureStream(30);
    const tracks = [...canvasStream.getVideoTracks()];

    // Gabungkan audio lokal ke klip jika pengguna memuat lagu
    if (audioEl) {
      const aStream = ensureAudioRouting();
      if (aStream) {
        tracks.push(...aStream.getAudioTracks());
      }
      if (audioEl.paused) {
        audioEl.currentTime = 0;
        audioEl.play().catch(() => {});
      }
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
      a.download = `isyarat-trend-${stamp}.${ext}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 4000);
      app.notify(`Klip tersimpan (.${ext}).`);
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
  <!-- Left: 60fps Composite Studio Canvas -->
  <ObsidianCard mode="static" prism={cameraActive} padding="18px 20px">
    <div class="tc-stage-col">
      <!-- Top Bar: Mode Engine & Camera Controls -->
      <div class="tc-bar">
        <div class="tc-engine-tabs" role="tablist" aria-label="Pemicu Gestur">
          <button
            type="button"
            role="tab"
            aria-selected={triggerEngine === 'finger'}
            class="tc-seg-btn"
            class:active={triggerEngine === 'finger'}
            onclick={() => { triggerEngine = 'finger'; bisindoLetter = ''; currentBisindoLetter = ''; }}
          >
            Gestur Jari (TikTok)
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
            <button type="button" class="btn btn-danger btn-sm" onclick={stopCamera}>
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

      <!-- FX Strip: Ratio, Color Theme, Trails/Skeleton, Lyric Position -->
      <div class="tc-fx-strip">
        <div class="tc-fx-group">
          <button
            type="button"
            class="tc-pill"
            class:on={aspectMode === '9:16'}
            onclick={() => switchAspect('9:16')}
          >
            9:16
          </button>
          <button
            type="button"
            class="tc-pill"
            class:on={aspectMode === '16:9'}
            onclick={() => switchAspect('16:9')}
          >
            16:9
          </button>
        </div>

        <div class="tc-fx-group" aria-label="Tema warna FX">
          {#each Object.entries(COLOR_THEMES) as [k, t]}
            <button
              type="button"
              class="tc-pill"
              class:on={colorTheme === k}
              onclick={() => (colorTheme = k)}
            >
              <span class="tc-swatch" style="background:{t.bone};"></span>
              <span>{t.label}</span>
            </button>
          {/each}
        </div>

        <div class="tc-fx-group">
          <button type="button" class="tc-pill" class:on={showTrails} onclick={() => (showTrails = !showTrails)}>
            <span class="tc-dot" class:on={showTrails}></span>
            <span>Jejak Jari</span>
          </button>
          <button type="button" class="tc-pill" class:on={showSkeleton} onclick={() => (showSkeleton = !showSkeleton)}>
            <span class="tc-dot" class:on={showSkeleton}></span>
            <span>Kerangka</span>
          </button>
          <button
            type="button"
            class="tc-pill"
            class:on={lyricPos === 'hand'}
            onclick={() => (lyricPos = lyricPos === 'bottom' ? 'hand' : 'bottom')}
          >
            <span>{lyricPos === 'bottom' ? 'Bawah Sinematik' : 'Ikuti Tangan'}</span>
          </button>
        </div>
      </div>

      <!-- Composite Canvas Stage -->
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

          {#if cameraActive}
            <div class="tc-live-hud mono">
              <span class="tc-live-dot" class:rec={isRecording}></span>
              <span>{isRecording ? `REC · ${formattedTimer}` : detectedBadge}</span>
              {#if triggerEngine === 'bisindo' && bisindoLetter}
                <span class="tc-hud-sep">·</span>
                <span>{bisindoLetter}</span>
              {/if}
            </div>
          {:else}
            <div class="tc-empty">
              <h3>Studio Trend Cam</h3>
              <p>Gunakan 0–5 jari atau 2 tangan hati untuk memicu lirik sinematik.</p>
              <button type="button" class="pill-cta" onclick={() => startCamera()}>
                <span class="pill-cta-badge"><Icon name="camera" size={12} /></span>
                <span>Mulai Trend Cam</span>
                <Icon name="chevron-right" size={14} />
              </button>
            </div>
          {/if}
        </div>
      </div>

      <!-- Bottom Recorder Action Bar -->
      <div class="tc-rec-bar">
        <span class="mono tc-rec-hint">
          {triggerEngine === 'finger'
            ? '0–5 jari & 2 tangan hati · 0ms lokal'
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
            <span>Rekam Klip</span>
          </button>
        {/if}
      </div>
    </div>
  </ObsidianCard>

  <!-- Right: Compact Lyric Presets, 7-Line Inline Editor & Optional Local Audio -->
  <div class="tc-side-col">
    <ObsidianCard mode="interactive" padding="18px 20px">
      <div class="tc-side-head">
        <span class="label-xs">Naskah &amp; Preset Lirik</span>
        <div class="tc-preset-row">
          {#each Object.entries(PRESETS) as [key, p]}
            <button
              type="button"
              class="tc-preset-pill"
              class:active={presetKey === key}
              onclick={() => applyPreset(key)}
            >
              {p.name}
            </button>
          {/each}
        </div>
      </div>

      <div class="tc-lyric-list">
        {#each TRIGGER_SLOTS as slot, i}
          <div class="tc-lyric-row" class:active={activeSlot === i}>
            <button
              type="button"
              class="tc-slot-tag mono"
              class:heart={i === 6}
              onclick={() => previewSlot(i)}
              title="Klik untuk pratinjau baris {i + 1}"
            >
              {#if i === 6}<Icon name="heart" size={11} />{/if}
              <span>{slot.badge}</span>
            </button>
            <input
              type="text"
              class="tc-lyric-input"
              value={lyrics[i]}
              oninput={(e) => updateLine(i, e.currentTarget.value)}
              aria-label="Lirik untuk {slot.badge}"
            />
          </div>
        {/each}
      </div>
    </ObsidianCard>

    <!-- Optional Local Audio Loader -->
    <ObsidianCard mode="interactive" padding="16px 20px">
      <input
        bind:this={audioFileEl}
        type="file"
        accept="audio/mpeg,audio/mp4,audio/wav,audio/x-m4a,audio/*"
        hidden
        onchange={handleAudioUpload}
      />
      <div class="tc-audio-head">
        <div style="display:flex;align-items:center;gap:8px;">
          <Icon name="music" size={14} />
          <span class="label-xs">Audio Lokal (Opsional)</span>
        </div>
        <button type="button" class="btn btn-sm" onclick={() => audioFileEl?.click()}>
          <Icon name="upload" size={12} />
          <span>Pilih MP3/WAV</span>
        </button>
      </div>

      {#if audioName}
        <div class="tc-audio-track">
          <button type="button" class="btn btn-ink btn-sm" onclick={toggleAudioPlayback}>
            <Icon name={audioPlaying ? 'pause' : 'play'} size={12} />
            <span>{audioPlaying ? 'Jeda' : 'Putar'}</span>
          </button>
          <span class="tc-audio-name mono">{audioName}</span>
          <button type="button" class="btn btn-ghost btn-sm" onclick={clearAudio} aria-label="Hapus audio">
            <Icon name="x" size={13} />
          </button>
        </div>
      {:else}
        <p class="tc-audio-empty">Ikut terekam otomatis saat klik Rekam Klip.</p>
      {/if}
    </ObsidianCard>
  </div>
</div>

<style>
  .trend-grid {
    display: grid;
    grid-template-columns: 1.16fr 0.84fr;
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

  .tc-swatch {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex-shrink: 0;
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

  /* Tampilkan <video> asli 100% langsung di belakang FX canvas transparan */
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
    background: rgba(9, 9, 11, 0.78);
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

  .tc-live-dot.rec {
    background: #EF4444;
    animation: rec-blink 1s ease-in-out infinite;
  }

  .tc-hud-sep {
    opacity: 0.45;
  }

  .tc-empty {
    position: relative;
    z-index: 3;
    text-align: center;
    padding: 24px 18px;
    max-width: 320px;
  }

  .tc-empty h3 {
    font-family: var(--font-display);
    font-size: 21px;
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

  /* Right Column */
  .tc-side-col {
    display: flex;
    flex-direction: column;
    gap: 14px;
    min-width: 0;
  }

  .tc-side-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 12px;
  }

  .tc-preset-row {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }

  .tc-preset-pill {
    height: 26px;
    padding: 0 10px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-size: 11px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color 140ms ease, color 140ms ease, background 140ms ease;
  }

  .tc-preset-pill.active {
    background: var(--action-bg);
    border-color: transparent;
    color: var(--action-ink);
    font-weight: 600;
  }

  .tc-lyric-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .tc-lyric-row {
    display: grid;
    grid-template-columns: 84px minmax(0, 1fr);
    align-items: center;
    gap: 8px;
    padding: 5px 6px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
    transition: border-color 140ms ease, background 140ms ease;
  }

  .tc-lyric-row.active {
    border-color: rgba(244, 63, 94, 0.55);
    background: rgba(244, 63, 94, 0.08);
  }

  .tc-slot-tag {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
    height: 30px;
    padding: 0 8px;
    border-radius: 7px;
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-size: 10.5px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }

  .tc-slot-tag.heart {
    border-color: rgba(244, 63, 94, 0.35);
    color: #FB7185;
  }

  .tc-lyric-input {
    width: 100%;
    min-width: 0;
    border: none;
    background: transparent;
    color: var(--ink);
    font-size: 12.5px;
    padding: 4px 6px;
    outline: none;
  }

  .tc-lyric-input:focus-visible {
    box-shadow: none;
  }

  .tc-audio-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 10px;
  }

  .tc-audio-track {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 10px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
  }

  .tc-audio-name {
    flex: 1;
    min-width: 0;
    font-size: 11.5px;
    color: var(--ink-secondary);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .tc-audio-empty {
    font-size: 12px;
    color: var(--ink-muted);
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
    .tc-preset-pill,
    .tc-rec-btn {
      min-height: 38px;
    }
    .tc-lyric-input {
      font-size: 16px;
    }
    .tc-viewport.portrait {
      max-width: 100%;
    }
  }
</style>
