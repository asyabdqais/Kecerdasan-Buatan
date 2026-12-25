<script>
  import { onMount, onDestroy } from 'svelte';
  import { app } from '../lib/store.svelte.js';

  // Pure 3D glossy sphere palettes tuned for Obsidian Dark & Crisp Light modes
  const DARK_PALETTE = [
    { hi: '#D1FAE5', mid: '#10B981', deep: '#064E3B', rim: '#6EE7B7' }, // Emerald
    { hi: '#E0F2FE', mid: '#38BDF8', deep: '#0C4A6E', rim: '#7DD3FC' }, // Cyan
    { hi: '#F3E8FF', mid: '#A855F7', deep: '#4C1D95', rim: '#D8B4FE' }, // Violet
    { hi: '#FEF3C7', mid: '#F59E0B', deep: '#78350F', rim: '#FCD34D' }, // Amber
    { hi: '#FCE7F3', mid: '#EC4899', deep: '#831843', rim: '#F9A8D4' }, // Rose
    { hi: '#E0E7FF', mid: '#6366F1', deep: '#312E81', rim: '#A5B4FC' }, // Indigo
    { hi: '#F4F4F5', mid: '#A1A1AA', deep: '#27272A', rim: '#E4E4E7' }, // Pearl Silver
  ];

  const LIGHT_PALETTE = [
    { hi: '#FFFFFF', mid: '#7DD3FC', deep: '#38BDF8', rim: '#BAE6FD' }, // Sky Cyan
    { hi: '#FFFFFF', mid: '#86EFAC', deep: '#34D399', rim: '#BBF7D0' }, // Soft Emerald
    { hi: '#FFFFFF', mid: '#D8B4FE', deep: '#A855F7', rim: '#E9D5FF' }, // Lavender
    { hi: '#FFFFFF', mid: '#FDBA74', deep: '#D97706', rim: '#FED7AA' }, // Warm Peach
    { hi: '#FFFFFF', mid: '#F9A8D4', deep: '#EC4899', rim: '#FBCFE8' }, // Soft Pink
    { hi: '#FFFFFF', mid: '#A5B4FC', deep: '#6366F1', rim: '#C7D2FE' }, // Periwinkle
    { hi: '#FFFFFF', mid: '#E4E4E7', deep: '#A1A1AA', rim: '#F4F4F5' }, // Pearl
  ];

  let sectionEl = $state(null);
  let stageEl = $state(null);
  let canvasEl = $state(null);
  let hoverBallKind = $state('none'); // 'none' | 'balloon' | 'ood'

  let balls = [];
  let shockwaves = [];
  let shards = [];
  let nextId = 1;
  let rafId = 0;
  let lastFrame = 0;
  let stageW = 1200;
  let stageH = 290;
  let dpr = 1;
  let inViewport = false;
  let reduceMotion = false;

  // Live cursor collider (continuously pushes, rolls & shifts touching balloons)
  let cursor = { x: -9999, y: -9999, vx: 0, vy: 0, active: false };

  const isDark = $derived(app.theme === 'dark');

  function desiredBallCount() {
    if (stageW < 520) return 18;
    if (stageW < 920) return 34;
    return 54;
  }

  function createBall({ dropFromTop = false, spreadIndex = -1, totalSpread = 1 } = {}) {
    const minR = stageW < 520 ? 30 : 24;
    const spanR = stageW < 520 ? 20 : 28;
    const r = minR + Math.random() * spanR; // Generous 60px+ spheres on mobile touchscreens
    let x;
    if (spreadIndex >= 0) {
      const frac = (spreadIndex + 0.5) / Math.max(1, totalSpread);
      x = r + frac * Math.max(40, stageW - r * 2) + (Math.random() - 0.5) * 44;
      x = Math.max(r - 12, Math.min(stageW - r + 12, x));
    } else {
      x = r + Math.random() * Math.max(40, stageW - r * 2);
    }

    const y = dropFromTop
      ? -r - Math.random() * 80
      : stageH - r - Math.random() * Math.min(165, stageH * 0.55);

    return {
      id: nextId++,
      x,
      y,
      vx: (Math.random() - 0.5) * 48,
      vy: dropFromTop ? 70 + Math.random() * 90 : (Math.random() - 0.5) * 24,
      r,
      paletteIdx: Math.floor(Math.random() * DARK_PALETTE.length),
      phase: Math.random() * Math.PI * 2,
      zOrder: Math.random(),
    };
  }

  function seedBallpit() {
    const count = desiredBallCount();
    balls = [];
    for (let i = 0; i < count; i++) {
      balls.push(createBall({ dropFromTop: false, spreadIndex: i, totalSpread: count }));
    }
    balls.sort((a, b) => a.zOrder - b.zOrder);
    for (let step = 0; step < 14; step++) {
      resolveCollisions(0.85);
      for (const b of balls) {
        b.y = Math.min(stageH - b.r + 8, b.y + 4);
        b.x = Math.max(b.r - 14, Math.min(stageW - b.r + 14, b.x));
      }
    }
  }

  function resolveCollisions(stiffness = 0.72) {
    const n = balls.length;
    for (let i = 0; i < n; i++) {
      const a = balls[i];
      for (let j = i + 1; j < n; j++) {
        const b = balls[j];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const minDist = (a.r + b.r) * 0.93;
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

          const rvx = b.vx - a.vx;
          const rvy = b.vy - a.vy;
          const velAlongNormal = rvx * nx + rvy * ny;
          if (velAlongNormal < 0) {
            const restitution = 0.42;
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

  function popBall(idx) {
    const b = balls[idx];
    if (!b) return;
    const pal = isDark ? DARK_PALETTE : LIGHT_PALETTE;
    const col = pal[b.paletteIdx % pal.length].mid;

    // Scatter surrounding spheres smoothly on pop
    for (const other of balls) {
      if (other.id === b.id) continue;
      const dx = other.x - b.x;
      const dy = other.y - b.y;
      const dist = Math.hypot(dx, dy);
      if (dist > 1 && dist < 170) {
        const imp = (1 - dist / 170) * 260;
        other.vx += (dx / dist) * imp;
        other.vy += (dy / dist) * imp - 75;
      }
    }

    shockwaves.push({ x: b.x, y: b.y, color: col, t: 0, dur: 0.28, r0: b.r * 0.45, r1: b.r * 1.9 });
    const count = reduceMotion ? 4 : 10;
    for (let i = 0; i < count; i++) {
      const ang = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.35;
      const spd = 95 + Math.random() * 145;
      shards.push({
        x: b.x,
        y: b.y,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - 45,
        r: 2.2 + Math.random() * 2.4,
        color: col,
        t: 0,
        dur: 0.48 + Math.random() * 0.14,
      });
    }

    balls.splice(idx, 1);
    balls.push(createBall({ dropFromTop: true }));
  }

  function handlePointerDown(e) {
    if (!canvasEl) return;
    const rect = canvasEl.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    cursor.x = px;
    cursor.y = py;
    cursor.active = true;

    for (let i = balls.length - 1; i >= 0; i--) {
      const b = balls[i];
      const dx = px - b.x;
      const dy = py - b.y;
      if (dx * dx + dy * dy <= (b.r + 8) * (b.r + 8)) {
        popBall(i);
        return;
      }
    }
  }

  function syncHoverBall(px, py) {
    let next = 'none';
    for (let i = balls.length - 1; i >= 0; i--) {
      const b = balls[i];
      const dx = px - b.x;
      const dy = py - b.y;
      if (dx * dx + dy * dy <= (b.r + 6) * (b.r + 6)) {
        next = b.isOod ? 'ood' : 'balloon';
        break;
      }
    }
    if (next !== hoverBallKind) {
      hoverBallKind = next;
      sectionEl?.setAttribute('data-balloon-hover', next);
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
    syncHoverBall(nx, ny);
  }

  function handlePointerLeave() {
    cursor.active = false;
    cursor.vx = 0;
    cursor.vy = 0;
    if (hoverBallKind !== 'none') {
      hoverBallKind = 'none';
      sectionEl?.setAttribute('data-balloon-hover', 'none');
    }
  }

  function drawGlossySphere(ctx, b, dark) {
    const pal = dark ? DARK_PALETTE : LIGHT_PALETTE;
    const st = pal[b.paletteIdx % pal.length];
    const r = b.r;

    ctx.save();
    ctx.translate(b.x, b.y);

    // 1. Soft 3D ambient shadow
    ctx.save();
    ctx.shadowColor = dark ? 'rgba(0, 0, 0, 0.56)' : 'rgba(15, 23, 42, 0.16)';
    ctx.shadowBlur = dark ? 18 : 16;
    ctx.shadowOffsetY = 6;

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

    // 2. Curved glossy specular reflection & soft bottom-right bounce light
    ctx.save();
    ctx.beginPath();
    ctx.arc(0, 0, r - 0.5, 0, Math.PI * 2);
    ctx.clip();

    const bounce = ctx.createRadialGradient(r * 0.42, r * 0.45, r * 0.05, r * 0.35, r * 0.4, r * 0.72);
    bounce.addColorStop(0, dark ? 'rgba(255, 255, 255, 0.24)' : 'rgba(255, 255, 255, 0.50)');
    bounce.addColorStop(1, 'transparent');
    ctx.fillStyle = bounce;
    ctx.fillRect(-r, -r, r * 2, r * 2);

    ctx.beginPath();
    ctx.ellipse(-r * 0.32, -r * 0.36, r * 0.26, r * 0.14, -0.58, 0, Math.PI * 2);
    ctx.fillStyle = dark ? 'rgba(255, 255, 255, 0.44)' : 'rgba(255, 255, 255, 0.74)';
    ctx.fill();

    ctx.beginPath();
    ctx.arc(-r * 0.46, -r * 0.18, Math.max(1.8, r * 0.065), 0, Math.PI * 2);
    ctx.fillStyle = dark ? 'rgba(255, 255, 255, 0.34)' : 'rgba(255, 255, 255, 0.60)';
    ctx.fill();
    ctx.restore();

    ctx.restore();
  }

  function stepAndRender(now) {
    rafId = 0;
    if (!inViewport || !canvasEl) return;

    const dt = Math.min(0.035, Math.max(0.001, (now - lastFrame) / 1000));
    lastFrame = now;
    const nowSec = now / 1000;

    const gravity = reduceMotion ? 240 : 660;
    const damping = Math.pow(0.985, dt * 60);
    const cursorRadius = 62;
    const rippleRadius = 112;

    for (const b of balls) {
      b.vy += gravity * dt;

      // Continuous lively cursor displacement:
      // Touching or hovering near spheres continuously pushes, slides, rolls & jostles them
      if (cursor.active && !reduceMotion) {
        const dx = b.x - cursor.x;
        const dy = b.y - cursor.y;
        const dist = Math.hypot(dx, dy);
        const touchDist = b.r + cursorRadius;
        const rippleDist = b.r + rippleRadius;

        if (dist < rippleDist) {
          const safeDist = Math.max(1, dist);
          const nx = dx / safeDist;
          const ny = dy / safeDist;
          const cursorSpd = Math.min(44, Math.hypot(cursor.vx, cursor.vy));

          if (dist < touchDist) {
            const pen = 1 - safeDist / touchDist; // 0..1 direct touch proximity

            // 1) Immediate smooth positional parting around the cursor
            const pushPos = (touchDist - safeDist) * 0.26;
            b.x += nx * pushPos;
            b.y += ny * pushPos;

            // 2) Continuous radial + oscillatory tangential rolling impulse
            const swirl = Math.sin(nowSec * 4.4 + b.phase);
            const radialForce = (720 + cursorSpd * 54) * pen * dt;
            const tangentialForce = 340 * pen * swirl * dt;

            b.vx += nx * radialForce - ny * tangentialForce + cursor.vx * 13 * pen;
            b.vy += ny * radialForce + nx * tangentialForce + cursor.vy * 13 * pen - 115 * pen * dt;
          } else {
            // 3) Outer ripple ring keeps surrounding spheres continuously shifting & rolling
            const outerPen = 1 - (safeDist - touchDist) / Math.max(1, rippleDist - touchDist);
            const waveX = Math.cos(nowSec * 3.8 + b.phase) * 190 * outerPen * dt;
            const waveY = Math.sin(nowSec * 3.1 + b.phase * 1.3) * 110 * outerPen * dt;
            b.vx += waveX + nx * (140 + cursorSpd * 18) * outerPen * dt + cursor.vx * 4 * outerPen;
            b.vy += waveY + ny * (90 + cursorSpd * 12) * outerPen * dt + cursor.vy * 4 * outerPen;
          }
        }
      }

      // Clamp maximum velocity so spheres stay silky and never teleport
      const maxSpd = 680;
      const spd = Math.hypot(b.vx, b.vy);
      if (spd > maxSpd) {
        b.vx = (b.vx / spd) * maxSpd;
        b.vy = (b.vy / spd) * maxSpd;
      }

      b.vx *= damping;
      b.vy *= damping;
      b.x += b.vx * dt;
      b.y += b.vy * dt;

      // Bottom floor flush along edge of screen + soft side rebound
      const floorY = stageH - b.r + 10;
      if (b.y > floorY) {
        b.y = floorY;
        if (Math.abs(b.vy) > 35) b.vy = -b.vy * 0.36;
        else b.vy = 0;
        b.vx *= 0.96;
      }
      if (b.y < b.r - 30) {
        b.y = b.r - 30;
        b.vy = Math.abs(b.vy) * 0.35;
      }
      if (b.x < b.r - 16) {
        b.x = b.r - 16;
        b.vx = Math.abs(b.vx) * 0.55;
      } else if (b.x > stageW - b.r + 16) {
        b.x = stageW - b.r + 16;
        b.vx = -Math.abs(b.vx) * 0.55;
      }
    }

    cursor.vx *= 0.72;
    cursor.vy *= 0.72;

    // 3 iterations of smooth elastic sphere-to-sphere collisions
    resolveCollisions(0.72);
    resolveCollisions(0.6);
    resolveCollisions(0.45);

    // Render crisp HiDPI canvas
    const ctx = canvasEl.getContext('2d');
    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, stageW, stageH);

    for (const b of balls) {
      drawGlossySphere(ctx, b, isDark);
    }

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
      ctx.globalAlpha = (1 - p) * 0.75;
      ctx.lineWidth = 2.2 * (1 - p * 0.5);
      ctx.stroke();
      ctx.restore();
    }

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

    ctx.restore();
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
      stageH = Math.max(220, Math.round(rect.height));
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
      { threshold: 0.02 }
    );
    if (sectionEl) io.observe(sectionEl);

    const onVis = () => {
      if (document.hidden) stopLoop();
      else if (inViewport) startLoop();
    };

    document.addEventListener('visibilitychange', onVis);
    syncSize();

    return () => {
      stopLoop();
      ro.disconnect();
      io.disconnect();
      mq?.removeEventListener('change', onMotion);
      document.removeEventListener('visibilitychange', onVis);
    };
  });

  onDestroy(() => {
    stopLoop();
  });
</script>

<!-- Pure Full-Bleed Glossy Ballpit Flush at the Bottom of the Page -->
<section
  bind:this={sectionEl}
  id="balloon-game"
  class="ballpit-footer"
  data-cursor="target"
  data-balloon-hover={hoverBallKind}
  aria-hidden="true"
>
  <div bind:this={stageEl} class="bp-stage">
    <canvas
      bind:this={canvasEl}
      class="bp-canvas"
      onpointerdown={handlePointerDown}
      onpointermove={handlePointerMove}
      onpointerleave={handlePointerLeave}
    ></canvas>
  </div>
</section>

<style>
  .ballpit-footer {
    position: relative;
    width: 100%;
    overflow: hidden;
    background: var(--bg-canvas);
  }

  .bp-stage {
    position: relative;
    width: 100%;
    height: 290px;
    overflow: hidden;
    user-select: none;
    -webkit-user-select: none;
    touch-action: manipulation;
  }

  .bp-canvas {
    position: absolute;
    inset: 0;
    display: block;
    cursor: pointer;
    touch-action: manipulation;
  }

  @media (max-width: 680px) {
    .bp-stage {
      height: 260px;
    }
  }
</style>
