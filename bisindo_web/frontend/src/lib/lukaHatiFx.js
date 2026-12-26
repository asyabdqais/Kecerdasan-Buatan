/**
 * Engine Gestur & Visual AR 60fps untuk Tren TikTok "Kau Goreskan Luka Hati".
 * Terinspirasi langsung dari pola viral GitHub (VibeCam / gesture-tiktok / tren-luka-hati):
 *  1. 👎 Thumbs Down (1 atau 2 jempol ke bawah) -> Rain Apocalypse (Hujan Badai + Petir + Kabut + Tetesan Lensa)
 *  2. 🫶 Heart Hands (2 tangan membentuk hati)  -> Love Explosion (Ledakan Hati Terbang + Aura Pink + Sparkles)
 *  3. 🤘 Rock On / Metal (1 atau 2 tangan)      -> Disco Overload (Bola Disko + Laser + Jedag-Jedug Bass)
 *
 * Seluruh sprite digambar 1× ke offscreen canvas cache agar render 60fps sangat ringan tanpa shadowBlur per frame.
 */

const TAU = Math.PI * 2;
const BPM = 116;

const HEART_COLORS = ['#FF388B', '#FF78B3', '#FFD6E7', '#F43F5E', '#C084FC', '#FB923C'];
const DISCO_COLORS = ['#A773FF', '#38BDF8', '#FF4D9E', '#34D399', '#FBBF24', '#F43F5E'];
const RAIN_COLORS = ['rgba(126, 182, 242, 0.36)', 'rgba(175, 218, 255, 0.56)', 'rgba(223, 245, 255, 0.78)'];

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const rnd = (a, b) => a + Math.random() * (b - a);

// ============================================================================
// 1. PURE GEOMETRY GESTURE CLASSIFIER (21 MediaPipe Hand Landmarks)
// ============================================================================

const d2 = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const d3 = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, (a.z || 0) - (b.z || 0));
const mid2 = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

function normalizeAspect(hand, aspect) {
  return hand.map((p) => ({ x: p.x * aspect, y: p.y, z: (p.z || 0) * aspect }));
}

function palmSize(h) {
  return Math.max(d2(h[0], h[9]), d2(h[5], h[17]), 0.0001);
}

function jointAngle(a, b, c) {
  const ux = a.x - b.x, uy = a.y - b.y, uz = a.z - b.z;
  const vx = c.x - b.x, vy = c.y - b.y, vz = c.z - b.z;
  const mag = Math.hypot(ux, uy, uz) * Math.hypot(vx, vy, vz);
  if (!mag) return 0;
  const dot = clamp((ux * vx + uy * vy + uz * vz) / mag, -1, 1);
  return (Math.acos(dot) * 180) / Math.PI;
}

function isExtended(h, mcpIdx) {
  return (
    jointAngle(h[mcpIdx], h[mcpIdx + 1], h[mcpIdx + 2]) > 142 &&
    jointAngle(h[mcpIdx + 1], h[mcpIdx + 2], h[mcpIdx + 3]) > 136 &&
    d3(h[0], h[mcpIdx + 3]) > d3(h[0], h[mcpIdx + 1]) * 1.08
  );
}

function isFolded(h, mcpIdx) {
  const a1 = jointAngle(h[mcpIdx], h[mcpIdx + 1], h[mcpIdx + 2]);
  return a1 < 128 || (a1 < 146 && d3(h[0], h[mcpIdx + 3]) < d3(h[0], h[mcpIdx + 1]) * 1.05);
}

function isRockHand(h) {
  return (
    isExtended(h, 5) &&
    isExtended(h, 17) &&
    isFolded(h, 9) &&
    isFolded(h, 13) &&
    d2(h[8], h[20]) > palmSize(h) * 0.45
  );
}

function isThumbsDownHand(h) {
  const s = palmSize(h);
  // Ibu jari mengarah ke bawah cukup jelas (y lebih besar = lebih bawah di koordinat gambar)
  const thumbDown =
    h[4].y > h[3].y + s * 0.06 &&
    h[3].y > h[2].y &&
    h[4].y > h[5].y + s * 0.14 &&
    h[4].y > h[0].y + s * 0.08 &&
    d2(h[4], h[5]) > s * 0.36;

  if (!thumbDown) return false;

  // Minimal 3 dari 4 jari lain terlipat mengepal
  const foldedCount =
    (isFolded(h, 5) ? 1 : 0) +
    (isFolded(h, 9) ? 1 : 0) +
    (isFolded(h, 13) ? 1 : 0) +
    (isFolded(h, 17) ? 1 : 0);

  return foldedCount >= 3;
}

function isHeartPair(a, b) {
  const s = (palmSize(a) + palmSize(b)) / 2;
  const thumbs = mid2(a[4], b[4]);
  const indices = mid2(a[8], b[8]);

  // Dua titik kontak khas hati: ujung telunjuk di atas, ujung ibu jari di bawah
  if (d2(a[4], b[4]) > s * 0.62 || d2(a[8], b[8]) > s * 0.65) return false;
  const height = thumbs.y - indices.y;
  if (height < s * 0.22 || height > s * 2.5 || Math.abs(thumbs.x - indices.x) > s * 0.85) return false;

  const center = mid2(thumbs, indices);
  const ac = mid2(a[5], a[17]);
  const bc = mid2(b[5], b[17]);
  // Kedua telapak mendekat dari sisi berlawanan
  if ((ac.x - center.x) * (bc.x - center.x) >= 0 || Math.abs(ac.x - bc.x) < s * 0.65) return false;
  if (Math.abs(ac.y - bc.y) > s * 1.35) return false;
  if (d2(a[4], a[8]) < s * 0.24 || d2(b[4], b[8]) < s * 0.24) return false;
  return true;
}

export const FX_META = {
  idle: { label: 'Menunggu Gestur', tag: 'Auto', gesture: 'Peragakan 👎 / 🫶 / 🤘' },
  rain: { label: 'Hujan Badai', tag: '👎 Dislike', gesture: 'Jempol ke Bawah' },
  love: { label: 'Ledakan Cinta', tag: '🫶 Hati', gesture: '2 Tangan Hati' },
  disco: { label: 'Disko Jedag-Jedug', tag: '🤘 Metal', gesture: 'Tanda Metal / Rock' },
};

/**
 * Mengklasifikasikan gestur viral "Kau Goreskan Luka Hati" dari 1 atau 2 tangan.
 */
export function classifyLukaHatiGesture(rawHands, aspect = 1.33) {
  if (!Array.isArray(rawHands) || rawHands.length === 0) {
    return { mode: 'idle', label: FX_META.idle.label };
  }
  const validHands = rawHands.filter((h) => Array.isArray(h) && h.length === 21).slice(0, 2);
  if (validHands.length === 0) {
    return { mode: 'idle', label: FX_META.idle.label };
  }

  const hands = validHands.map((h) => normalizeAspect(h, aspect));

  // Prioritas 1: Heart Hands (2 tangan membentuk hati)
  if (hands.length === 2 && isHeartPair(hands[0], hands[1])) {
    return { mode: 'love', label: FX_META.love.label };
  }

  // Prioritas 2: Rock On / Metal (2 tangan atau 1 tangan)
  if (hands.some(isRockHand)) {
    return { mode: 'disco', label: FX_META.disco.label };
  }

  // Prioritas 3: Thumbs Down / Dislike (2 tangan atau 1 tangan)
  if (hands.some(isThumbsDownHand)) {
    return { mode: 'rain', label: FX_META.rain.label };
  }

  return { mode: 'idle', label: FX_META.idle.label };
}

export class GestureStabilityGate {
  constructor({ enter = 170, switchDelay = 140, exit = 620, minSamples = 2 } = {}) {
    this.enter = enter;
    this.switchDelay = switchDelay;
    this.exit = exit;
    this.minSamples = minSamples;
    this.reset();
  }

  reset() {
    this.active = 'idle';
    this.candidate = 'idle';
    this.since = 0;
    this.samples = 0;
  }

  update(next, now) {
    if (next === this.active) {
      this.candidate = next;
      this.since = now;
      this.samples = 0;
      return this.active;
    }
    if (next !== this.candidate) {
      this.candidate = next;
      this.since = now;
      this.samples = 1;
    } else {
      this.samples += 1;
    }
    const delay =
      next === 'idle' ? this.exit : this.active === 'idle' ? this.enter : this.switchDelay;
    if (this.samples >= this.minSamples && now - this.since >= delay) {
      this.active = next;
      this.samples = 0;
    }
    return this.active;
  }
}

// ============================================================================
// 2. CACHED-SPRITE 60FPS AR EFFECTS RENDERER (Rain / Love / Disco)
// ============================================================================

function makeTexture(w, h, draw) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  draw(c.getContext('2d'), w, h);
  return c;
}

function drawHeartPath(c, x, y, s) {
  c.beginPath();
  c.moveTo(x, y + s * 0.58);
  c.bezierCurveTo(x - s * 1.2, y - s * 0.12, x - s * 0.68, y - s * 0.93, x, y - s * 0.42);
  c.bezierCurveTo(x + s * 0.68, y - s * 0.93, x + s * 1.2, y - s * 0.12, x, y + s * 0.58);
  c.closePath();
}

let cachedSprites = null;

function getSpriteCache() {
  if (cachedSprites) return cachedSprites;

  // 24 pre-rotated heart sprite sheets per color
  const hearts = HEART_COLORS.map((color) => {
    const base = makeTexture(96, 96, (c) => {
      c.shadowColor = color;
      c.shadowBlur = 12;
      drawHeartPath(c, 48, 49, 31);
      c.fillStyle = color;
      c.fill();
      c.shadowBlur = 0;
      drawHeartPath(c, 44, 43, 11);
      c.fillStyle = 'rgba(255, 255, 255, 0.32)';
      c.fill();
    });
    return makeTexture(8 * 72, 3 * 72, (c) => {
      for (let i = 0; i < 24; i++) {
        c.save();
        c.translate((i % 8) * 72 + 36, Math.floor(i / 8) * 72 + 36);
        c.rotate((i * TAU) / 24);
        c.drawImage(base, -36, -36, 72, 72);
        c.restore();
      }
    });
  });

  // Radial RGB glow orbs
  const glows = DISCO_COLORS.map((color) =>
    makeTexture(96, 96, (c) => {
      const g = c.createRadialGradient(48, 48, 0, 48, 48, 48);
      g.addColorStop(0, `${color}CC`);
      g.addColorStop(0.22, `${color}70`);
      g.addColorStop(1, `${color}00`);
      c.fillStyle = g;
      c.fillRect(0, 0, 96, 96);
    })
  );

  // 4-point star sparkle
  const spark = makeTexture(48, 48, (c) => {
    const g = c.createRadialGradient(24, 24, 0, 24, 24, 22);
    g.addColorStop(0, '#FFFFFF');
    g.addColorStop(0.22, 'rgba(255, 219, 243, 0.62)');
    g.addColorStop(1, 'rgba(255, 120, 185, 0)');
    c.fillStyle = g;
    c.fillRect(0, 0, 48, 48);
    c.fillStyle = 'rgba(255, 255, 255, 0.55)';
    c.beginPath();
    c.moveTo(24, 4);
    c.lineTo(26.5, 21.5);
    c.lineTo(44, 24);
    c.lineTo(26.5, 26.5);
    c.lineTo(24, 44);
    c.lineTo(21.5, 26.5);
    c.lineTo(4, 24);
    c.lineTo(21.5, 21.5);
    c.closePath();
    c.fill();
  });

  // Glass rain droplet sliding down lens
  const droplet = makeTexture(48, 72, (c) => {
    c.translate(24, 34);
    c.scale(0.76, 1);
    const g = c.createRadialGradient(-7, -8, 2, 0, 0, 22);
    g.addColorStop(0, 'rgba(255, 255, 255, 0.05)');
    g.addColorStop(0.72, 'rgba(23, 46, 74, 0.18)');
    g.addColorStop(1, 'rgba(166, 212, 255, 0.72)');
    c.fillStyle = g;
    c.beginPath();
    c.ellipse(0, 0, 21, 28, 0, 0, TAU);
    c.fill();
    c.strokeStyle = 'rgba(216, 239, 255, 0.42)';
    c.lineWidth = 1.4;
    c.stroke();
    c.fillStyle = 'rgba(255, 255, 255, 0.72)';
    c.beginPath();
    c.ellipse(-8, -13, 3, 8, -0.45, 0, TAU);
    c.fill();
  });

  // Subtle bottom mist for Rain mode
  const fog = makeTexture(256, 96, (c, w, h) => {
    c.translate(w / 2, h / 2);
    c.scale(1, h / w);
    const g = c.createRadialGradient(0, 0, 0, 0, 0, w / 2);
    g.addColorStop(0, 'rgba(193, 220, 255, 0.34)');
    g.addColorStop(0.45, 'rgba(164, 201, 243, 0.16)');
    g.addColorStop(1, 'rgba(189, 219, 255, 0)');
    c.fillStyle = g;
    c.fillRect(-w / 2, -w / 2, w, w);
  });

  // Atmospheric gradient tints per mode (keeps face & hands clear)
  const atmos = {};
  for (const mode of ['rain', 'love', 'disco']) {
    atmos[mode] = makeTexture(320, 200, (c, w, h) => {
      c.fillStyle =
        mode === 'rain'
          ? 'rgba(14, 46, 86, 0.28)'
          : mode === 'love'
            ? 'rgba(244, 63, 94, 0.16)'
            : 'rgba(67, 38, 121, 0.16)';
      c.fillRect(0, 0, w, h);

      let g = c.createRadialGradient(w * 0.5, h * 0.45, 10, w * 0.5, h * 0.45, w * 0.66);
      g.addColorStop(0, 'rgba(0, 0, 0, 0)');
      g.addColorStop(
        1,
        mode === 'rain'
          ? 'rgba(7, 20, 44, 0.62)'
          : mode === 'love'
            ? 'rgba(155, 18, 66, 0.36)'
            : 'rgba(18, 12, 42, 0.54)'
      );
      c.fillStyle = g;
      c.fillRect(0, 0, w, h);
    });
  }

  // 12-frame rotating disco ball sprite sheet
  const balls = Array.from({ length: 12 }, (_, frame) =>
    makeTexture(128, 144, (c) => {
      const x = 64, y = 76, r = 47;
      c.strokeStyle = '#CBD5E1';
      c.lineWidth = 2;
      c.beginPath();
      c.moveTo(x, 0);
      c.lineTo(x, 29);
      c.stroke();

      c.save();
      c.shadowColor = '#9FACFF';
      c.shadowBlur = 14;
      c.fillStyle = '#9EAAC5';
      c.beginPath();
      c.arc(x, y, r, 0, TAU);
      c.fill();
      c.restore();

      c.save();
      c.beginPath();
      c.arc(x, y, r, 0, TAU);
      c.clip();
      for (let row = -5; row <= 5; row++) {
        const v = row / 5.6;
        const half = Math.sqrt(Math.max(0, 1 - v * v)) * r;
        for (let col = -7; col <= 7; col++) {
          const u = (col + frame / 12) / 7;
          const px = x + Math.sin((u * Math.PI) / 2) * half;
          const py = y + v * r;
          const width = Math.max(2, Math.cos((u * Math.PI) / 2) * half * 0.23);
          const light = clamp(0.42 + 0.4 * Math.cos(row * 0.7 + col * 1.9 + frame * 0.46), 0.18, 0.95);
          c.fillStyle = DISCO_COLORS[(row + col + 24) % DISCO_COLORS.length];
          c.globalAlpha = 0.35 + light * 0.6;
          c.fillRect(px - width / 2, py - 4, width - 1, 8);
        }
      }
      c.globalAlpha = 1;
      const g = c.createRadialGradient(47, 52, 0, 64, 76, 52);
      g.addColorStop(0, 'rgba(255, 255, 255, 0.68)');
      g.addColorStop(0.45, 'rgba(255, 255, 255, 0.04)');
      g.addColorStop(1, 'rgba(8, 16, 38, 0.62)');
      c.fillStyle = g;
      c.fillRect(0, 0, 128, 144);
      c.restore();

      c.strokeStyle = 'rgba(229, 233, 255, 0.68)';
      c.lineWidth = 1;
      c.beginPath();
      c.arc(x, y, r, 0, TAU);
      c.stroke();
    })
  );

  cachedSprites = { hearts, glows, spark, droplet, fog, atmos, balls };
  return cachedSprites;
}

class EffectLayer {
  constructor(mode) {
    this.mode = mode;
    this.alpha = 0;
    this.age = 0;
    this.flash = 0;
    this.nextLightning = rnd(2.2, 5.5);
    this.main = [];
    this.extra = [];
    this.drops = [];
    this.sparks = [];
  }
}

export class LukaHatiFxEngine {
  constructor() {
    this.sprites = getSpriteCache();
    this.w = 640;
    this.h = 480;
    this.mode = 'idle';
    this.reduced = false;
    this.layers = {
      rain: new EffectLayer('rain'),
      love: new EffectLayer('love'),
      disco: new EffectLayer('disco'),
    };
  }

  resize(w, h) {
    if (this.w === w && this.h === h) return;
    this.w = Math.max(1, w);
    this.h = Math.max(1, h);
    // Reset particle bounds on resize
    for (const key of ['rain', 'love', 'disco']) {
      this.layers[key].main.length = 0;
      this.layers[key].drops.length = 0;
    }
    if (this.mode !== 'idle') {
      this.seedLayer(this.layers[this.mode]);
    }
  }

  setReducedMotion(flag) {
    this.reduced = Boolean(flag);
  }

  setMode(nextMode) {
    if (this.mode === nextMode) return;
    this.mode = nextMode;
    if (nextMode === 'idle') return;
    const layer = this.layers[nextMode];
    if (!layer) return;
    this.seedLayer(layer);
    this.triggerBurst(layer);
  }

  makeRainDrop(randomY = true) {
    const depth = Math.random() < 0.45 ? 0 : Math.random() < 0.72 ? 1 : 2;
    const speed = (420 + depth * 220) * rnd(0.85, 1.18);
    return {
      x: rnd(-40, this.w + 90),
      y: randomY ? rnd(-this.h, this.h) : rnd(-120, -10),
      vx: -speed * 0.24,
      vy: speed,
      depth,
      length: 14 + depth * 11 + rnd(0, 8),
      floor: this.h - rnd(4, 34),
    };
  }

  makeGlassDrop(randomY = true) {
    return {
      x: rnd(12, this.w - 12),
      y: randomY ? rnd(0, this.h) : rnd(-60, -12),
      vy: rnd(16, 46),
      size: rnd(10, 22),
      alpha: rnd(0.32, 0.68),
    };
  }

  makeHeart(randomY = true) {
    return {
      x: rnd(16, this.w - 16),
      y: randomY ? rnd(-this.h * 0.2, this.h + 40) : this.h + rnd(18, 60),
      vx: rnd(-18, 18),
      vy: -rnd(55, 135),
      size: rnd(10, 24),
      angle: rnd(0, TAU),
      spin: rnd(-1.4, 1.4),
      phase: rnd(0, TAU),
      alpha: rnd(0.62, 0.96),
      kind: Math.floor(Math.random() * HEART_COLORS.length),
    };
  }

  makeDiscoOrb() {
    return {
      angle: rnd(0, TAU),
      spin: (Math.random() < 0.5 ? -1 : 1) * rnd(0.28, 0.72),
      radiusX: rnd(0.14, 0.46),
      radiusY: rnd(0.14, 0.44),
      size: rnd(16, 42),
      phase: rnd(0, TAU),
      kind: Math.floor(Math.random() * DISCO_COLORS.length),
    };
  }

  seedLayer(l) {
    const mobileScale = this.w < 540 ? 0.65 : 1;
    const motionScale = this.reduced ? 0.45 : 1;
    const scale = mobileScale * motionScale;

    if (l.mode === 'rain') {
      const targetDrops = Math.round(210 * scale);
      while (l.main.length < targetDrops) l.main.push(this.makeRainDrop(true));
      const targetGlass = Math.round(14 * scale);
      while (l.drops.length < targetGlass) l.drops.push(this.makeGlassDrop(true));
    } else if (l.mode === 'love') {
      const targetHearts = Math.round(52 * scale);
      while (l.main.length < targetHearts) l.main.push(this.makeHeart(true));
    } else if (l.mode === 'disco') {
      const targetOrbs = Math.round(26 * scale);
      while (l.main.length < targetOrbs) l.main.push(this.makeDiscoOrb());
    }
  }

  triggerBurst(l) {
    if (l.mode === 'rain') {
      l.flash = 0.45;
    } else if (l.mode === 'love') {
      const cx = this.w * 0.5;
      const cy = this.h * 0.46;
      const count = this.reduced ? 12 : 28;
      for (let i = 0; i < count; i++) {
        const a = rnd(0, TAU);
        const spd = rnd(95, 290);
        l.extra.push({
          x: cx + rnd(-22, 22),
          y: cy + rnd(-22, 22),
          vx: Math.cos(a) * spd,
          vy: Math.sin(a) * spd - 65,
          size: rnd(11, 22),
          angle: rnd(0, TAU),
          spin: rnd(-3, 3),
          life: rnd(0.85, 1.5),
          alpha: 0.95,
          kind: Math.floor(Math.random() * HEART_COLORS.length),
        });
      }
    } else if (l.mode === 'disco') {
      l.flash = 0.55;
    }
  }

  drawHeartSprite(ctx, p, alpha) {
    const s = p.size * 2.25;
    const frame = ((Math.round((p.angle * 24) / TAU) % 24) + 24) % 24;
    ctx.globalAlpha = clamp(alpha * p.alpha, 0, 1);
    ctx.drawImage(
      this.sprites.hearts[p.kind],
      (frame % 8) * 72,
      Math.floor(frame / 8) * 72,
      72,
      72,
      p.x - s / 2,
      p.y - s / 2,
      s,
      s
    );
  }

  renderRain(ctx, l, dt) {
    const w = this.w;
    const h = this.h;
    const motion = this.reduced ? 0.45 : 1;

    // 1. Falling rain streaks batched by depth
    for (let i = 0; i < l.main.length; i++) {
      const p = l.main[i];
      p.x += p.vx * dt * motion;
      p.y += p.vy * dt * motion;
      if (p.y > p.floor || p.x < -50) {
        if (p.y > p.floor && l.extra.length < 70 && Math.random() < 0.36) {
          l.extra.push({
            x: p.x,
            y: p.floor,
            vx: rnd(-55, 55),
            vy: -rnd(45, 130),
            size: rnd(1.5, 2.8),
            life: rnd(0.18, 0.36),
          });
        }
        l.main[i] = this.makeRainDrop(false);
      }
    }

    ctx.globalAlpha = l.alpha;
    for (let k = 0; k < 3; k++) {
      ctx.strokeStyle = RAIN_COLORS[k];
      ctx.lineWidth = 0.8 + k * 0.55;
      ctx.beginPath();
      for (let i = 0; i < l.main.length; i++) {
        const p = l.main[i];
        if (p.depth !== k) continue;
        ctx.moveTo(p.x, p.y);
        ctx.lineTo(p.x + p.length * 0.25, p.y - p.length);
      }
      ctx.stroke();
    }

    // 2. Ground splash droplets
    ctx.fillStyle = '#C7EBFF';
    ctx.globalAlpha = l.alpha * 0.68;
    for (let i = l.extra.length - 1; i >= 0; i--) {
      const p = l.extra[i];
      p.life -= dt;
      if (p.life <= 0) {
        l.extra.splice(i, 1);
        continue;
      }
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.vy += 460 * dt;
      ctx.fillRect(p.x, p.y, p.size, p.size);
    }

    // 3. Drifting bottom mist & glass lens droplets
    ctx.globalAlpha = l.alpha * 0.62;
    const shift = Math.sin(l.age * 0.28) * w * 0.16;
    ctx.drawImage(this.sprites.fog, -w * 0.18 + shift, h * 0.58, w * 1.36, h * 0.48);

    for (let i = 0; i < l.drops.length; i++) {
      const p = l.drops[i];
      p.y += p.vy * dt * motion;
      if (p.y > h + 40) l.drops[i] = this.makeGlassDrop(false);
      ctx.globalAlpha = l.alpha * p.alpha;
      ctx.drawImage(this.sprites.droplet, p.x, p.y, p.size, p.size * 1.5);
    }

    // 4. Periodic dramatic lightning flash
    if (l.age >= l.nextLightning) {
      l.nextLightning = l.age + rnd(3.2, 7.5);
      l.flash = 0.44;
    }
    l.flash = Math.max(0, l.flash - dt * 1.35);
    if (!this.reduced && l.flash > 0.01) {
      ctx.globalAlpha = l.alpha * l.flash * 0.34;
      ctx.fillStyle = '#CBE4FF';
      ctx.fillRect(0, 0, w, h);
    }
  }

  renderLove(ctx, l, dt) {
    const motion = this.reduced ? 0.38 : 1;

    // 1. Floating romantic hearts rising gently
    for (let i = 0; i < l.main.length; i++) {
      const p = l.main[i];
      p.x += (p.vx + Math.sin(l.age * 1.5 + p.phase) * 22) * dt * motion;
      p.y += p.vy * dt * motion;
      p.angle += p.spin * dt * motion;
      if (p.y < -52) l.main[i] = this.makeHeart(false);
      if (p.x < -40) p.x = this.w + 35;
      else if (p.x > this.w + 40) p.x = -35;
      this.drawHeartSprite(ctx, p, l.alpha);
    }

    // 2. Explosion burst hearts on entry
    for (let i = l.extra.length - 1; i >= 0; i--) {
      const p = l.extra[i];
      p.life -= dt;
      if (p.life <= 0) {
        l.extra.splice(i, 1);
        continue;
      }
      p.x += p.vx * dt * motion;
      p.y += p.vy * dt * motion;
      p.vy += 170 * dt;
      p.angle += p.spin * dt;
      this.drawHeartSprite(ctx, p, l.alpha * Math.min(1, p.life * 1.8));
    }

    // 3. Soft warm pink/violet bokeh aura
    ctx.globalAlpha = l.alpha * 0.24;
    ctx.drawImage(this.sprites.glows[2], -this.w * 0.18, -this.h * 0.28, this.w * 0.84, this.h * 1.24);
    ctx.drawImage(this.sprites.glows[0], this.w * 0.48, this.h * 0.22, this.w * 0.72, this.h * 0.9);
  }

  renderDisco(ctx, l, dt, musicPulse) {
    const w = this.w;
    const h = this.h;
    const t = l.age * (this.reduced ? 0.25 : 1);
    const pulse = this.reduced
      ? 0.45
      : typeof musicPulse === 'number' && Number.isFinite(musicPulse)
        ? clamp(musicPulse, 0, 1)
        : 0.5 + 0.5 * Math.cos(((l.age * BPM) / 60) * TAU);
    const boost = 0.65 + 0.45 * pulse;

    // 1. Sweeping neon laser beams (screen blend)
    ctx.save();
    ctx.globalCompositeOperation = 'screen';
    const range = Math.hypot(w, h) * 1.15;
    const beamCount = this.reduced ? 4 : 8;
    for (let i = 0; i < beamCount; i++) {
      const ox = i % 3 === 0 ? w * 0.5 : i % 2 ? w * 0.96 : w * 0.04;
      const oy = i % 4 === 0 ? h : 0;
      const a = (oy ? -Math.PI / 2 : Math.PI / 2) + Math.sin(t * 0.95 + i * 1.65) * 1.05;
      const color = DISCO_COLORS[(i + Math.floor(t / 3.5)) % DISCO_COLORS.length];

      ctx.globalAlpha = l.alpha * 0.15 * boost;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(ox, oy);
      ctx.lineTo(ox + Math.cos(a - 0.16) * range, oy + Math.sin(a - 0.16) * range);
      ctx.lineTo(ox + Math.cos(a + 0.16) * range, oy + Math.sin(a + 0.16) * range);
      ctx.closePath();
      ctx.fill();

      ctx.globalAlpha = l.alpha * 0.62 * boost;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(ox, oy);
      ctx.lineTo(ox + Math.cos(a) * range, oy + Math.sin(a) * range);
      ctx.stroke();
    }

    // 2. Orbiting club light bokeh dots
    for (let i = 0; i < l.main.length; i++) {
      const p = l.main[i];
      const a = p.angle + t * p.spin;
      const x = w * 0.5 + Math.cos(a) * p.radiusX * w;
      const y = h * 0.52 + Math.sin(a) * p.radiusY * h;
      const s = p.size * (0.78 + 0.28 * pulse + 0.14 * Math.sin(t + p.phase));
      ctx.globalAlpha = l.alpha * 0.58 * boost;
      ctx.drawImage(this.sprites.glows[p.kind], x - s, y - s, s * 2, s * 2);
    }
    ctx.restore();

    // 3. Rotating hanging disco ball at top center (bounces subtly on bass!)
    const ball = Math.min(w, h) * (0.24 + pulse * 0.024);
    ctx.globalAlpha = l.alpha * 0.95;
    ctx.drawImage(
      this.sprites.balls[Math.floor(t * 11) % 12],
      w * 0.5 - ball / 2,
      -ball * 0.06,
      ball,
      ball * 1.125
    );

    // 4. Jedag-jedug beat color pulse overlay
    l.flash = Math.max(0, l.flash - dt * 1.8);
    if (!this.reduced) {
      ctx.globalAlpha = l.alpha * (0.02 + 0.075 * pulse + l.flash * 0.14);
      ctx.fillStyle = DISCO_COLORS[Math.floor(t * 1.6) % DISCO_COLORS.length];
      ctx.fillRect(0, 0, w, h);
    }
  }

  renderSparkles(ctx, l, dt) {
    if (l.mode !== 'love' && l.mode !== 'disco') return;
    const cap = this.reduced ? 14 : 34;
    if (l.sparks.length < cap && Math.random() < 0.55) {
      l.sparks.push({
        x: rnd(0, this.w),
        y: rnd(0, this.h),
        vx: rnd(-10, 10),
        vy: rnd(-20, 20),
        life: rnd(0.6, 1.5),
        max: 1.5,
        size: rnd(5, 16),
      });
    }
    for (let i = l.sparks.length - 1; i >= 0; i--) {
      const p = l.sparks[i];
      p.life -= dt;
      if (p.life <= 0) {
        l.sparks.splice(i, 1);
        continue;
      }
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      const ratio = clamp(p.life / p.max, 0, 1);
      ctx.globalAlpha = l.alpha * Math.sin(Math.PI * ratio) * 0.85;
      ctx.drawImage(this.sprites.spark, p.x - p.size, p.y - p.size, p.size * 2, p.size * 2);
    }
  }

  render(ctx, dtSec, musicPulse = null) {
    const dt = clamp(dtSec, 0.004, 0.05);
    ctx.save();
    for (const key of ['rain', 'love', 'disco']) {
      const l = this.layers[key];
      const target = this.mode === key ? 1 : 0;
      const speed = target > l.alpha ? 4.2 : 2.6;
      l.alpha += (target - l.alpha) * Math.min(1, dt * speed);
      if (l.alpha < 0.01) {
        l.alpha = 0;
        continue;
      }
      l.age += dt;
      ctx.globalAlpha = l.alpha;
      ctx.drawImage(this.sprites.atmos[key], 0, 0, this.w, this.h);
      if (key === 'rain') this.renderRain(ctx, l, dt);
      else if (key === 'love') this.renderLove(ctx, l, dt);
      else this.renderDisco(ctx, l, dt, musicPulse);
      this.renderSparkles(ctx, l, dt);
    }
    ctx.restore();
  }
}
