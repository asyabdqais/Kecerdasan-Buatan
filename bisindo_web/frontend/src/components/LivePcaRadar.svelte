<script>
  import { Spring } from 'svelte/motion';
  import { app } from '../lib/store.svelte.js';
  import { CLASS_COLORS } from '../lib/api.js';
  import Icon from './Icon.svelte';

  let {
    pcaPoint = null,
    prediction = null,
    isOod = false,
    oodMessage = '',
    collapsed = $bindable(false),
  } = $props();

  let canvasEl = $state(null);
  let markerScreen = $state(null);

  // Smooth spring interpolation for live hand coordinate inside 2D PCA space
  const springX = new Spring(0, { stiffness: 0.14, damping: 0.55 });
  const springY = new Spring(0, { stiffness: 0.14, damping: 0.55 });
  let hasPoint = $state(false);

  const pca = $derived(app.bootstrap?.pca || null);

  $effect(() => {
    if (pcaPoint && typeof pcaPoint.x === 'number' && typeof pcaPoint.y === 'number') {
      if (!hasPoint) {
        springX.set(pcaPoint.x, { instant: true });
        springY.set(pcaPoint.y, { instant: true });
        hasPoint = true;
      } else {
        springX.target = pcaPoint.x;
        springY.target = pcaPoint.y;
      }
    }
  });

  $effect(() => {
    const _theme = app.theme;
    const _pca = pca;
    const _c = collapsed;
    const _sx = springX.current;
    const _sy = springY.current;
    const _hp = hasPoint;
    const _ood = isOod;
    const _pred = prediction;
    if (!collapsed && canvasEl && _pca) {
      drawRadar(_sx, _sy, _hp);
    }
  });

  function drawRadar(liveX, liveY, showLive) {
    const canvas = canvasEl;
    if (!canvas || !pca) return;
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = Math.max(240, rect.width);
    const H = Math.max(190, rect.height);
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(H * dpr);
    }
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const isDark = app.theme === 'dark';
    ctx.fillStyle = isDark ? '#0D0D10' : '#FAFAFA';
    ctx.fillRect(0, 0, W, H);

    const pts = pca.points || [];
    if (pts.length === 0) return;

    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const p of pts) {
      if (p.x < minX) minX = p.x;
      if (p.x > maxX) maxX = p.x;
      if (p.y < minY) minY = p.y;
      if (p.y > maxY) maxY = p.y;
    }
    if (showLive) {
      minX = Math.min(minX, liveX);
      maxX = Math.max(maxX, liveX);
      minY = Math.min(minY, liveY);
      maxY = Math.max(maxY, liveY);
    }

    const pad = 22;
    const spanX = maxX - minX || 1;
    const spanY = maxY - minY || 1;
    const mapX = (x) => pad + ((x - minX) / spanX) * (W - pad * 2);
    const mapY = (y) => H - pad - ((y - minY) / spanY) * (H - pad * 2);

    // Subtle 6% hairline grid
    ctx.strokeStyle = isDark ? 'rgba(255, 255, 255, 0.055)' : 'rgba(9, 9, 11, 0.05)';
    ctx.lineWidth = 1;
    for (let i = 1; i < 4; i++) {
      const gx = pad + ((W - pad * 2) * i) / 4;
      const gy = pad + ((H - pad * 2) * i) / 4;
      ctx.beginPath(); ctx.moveTo(gx, pad); ctx.lineTo(gx, H - pad); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(pad, gy); ctx.lineTo(W - pad, gy); ctx.stroke();
    }

    // Dataset scatter clusters
    for (const p of pts) {
      const sx = mapX(p.x);
      const sy = mapY(p.y);
      ctx.beginPath();
      ctx.arc(sx, sy, 2.2, 0, Math.PI * 2);
      ctx.fillStyle = CLASS_COLORS[p.label] || '#71717A';
      ctx.globalAlpha = prediction === p.label ? 0.85 : 0.34;
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    // Class centroids
    for (const c of pca.centroids || []) {
      const sx = mapX(c.x);
      const sy = mapY(c.y);
      const isActive = prediction === c.label;
      ctx.beginPath();
      ctx.arc(sx, sy, isActive ? 8.5 : 7, 0, Math.PI * 2);
      ctx.fillStyle = isDark ? '#121215' : '#FFFFFF';
      ctx.fill();
      ctx.strokeStyle = CLASS_COLORS[c.label] || '#A1A1AA';
      ctx.lineWidth = isActive ? 1.8 : 1.1;
      ctx.stroke();

      ctx.fillStyle = isActive ? (isDark ? '#FAFAFA' : '#09090B') : (CLASS_COLORS[c.label] || '#A1A1AA');
      ctx.font = `${isActive ? '700' : '600'} 9px "Geist Mono", monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(c.label, sx, sy + 0.5);
    }

    // Live pulsing marker coordinates + connector to nearest centroid
    if (showLive) {
      const lx = mapX(liveX);
      const ly = mapY(liveY);

      const targetCentroid = (pca.centroids || []).find((c) => c.label === prediction);
      if (targetCentroid) {
        ctx.save();
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = isOod ? 'rgba(239, 68, 68, 0.7)' : 'rgba(16, 185, 129, 0.65)';
        ctx.lineWidth = 1.25;
        ctx.beginPath();
        ctx.moveTo(lx, ly);
        ctx.lineTo(mapX(targetCentroid.x), mapY(targetCentroid.y));
        ctx.stroke();
        ctx.restore();
      }

      markerScreen = { x: lx, y: ly };
    } else {
      markerScreen = null;
    }
  }
</script>

<div class="radar-card">
  <div class="radar-head">
    <button
      type="button"
      class="radar-toggle"
      onclick={() => (collapsed = !collapsed)}
      aria-expanded={!collapsed}
    >
      <span class="radar-dot" class:live={hasPoint} class:ood={isOod}></span>
      <span class="radar-title">Radar PCA 2D Langsung</span>
      {#if hasPoint && pcaPoint}
        <span class="mono radar-coords">({pcaPoint.x.toFixed(2)}, {pcaPoint.y.toFixed(2)})</span>
      {/if}
    </button>

    <div class="radar-actions">
      {#if hasPoint}
        <span class="tag {isOod ? 'tag-err' : 'tag-ok'}" style="font-size:10.5px;padding:2px 8px;">
          {isOod ? 'Zona OOD' : `Klaster ${prediction || '—'}`}
        </span>
      {/if}
      <button
        type="button"
        class="btn btn-ghost btn-sm"
        style="height:26px;padding:0 9px;font-size:11px;"
        onclick={() => app.navigate('pca')}
      >
        <span>Peta Penuh</span>
        <Icon name="arrow-up-right" size={11} />
      </button>
    </div>
  </div>

  {#if !collapsed}
    <div class="radar-body">
      <div class="radar-stage">
        <canvas bind:this={canvasEl}></canvas>
        {#if markerScreen}
          <span
            class="live-pulse-marker"
            class:ood={isOod}
            style="left:{markerScreen.x.toFixed(1)}px;top:{markerScreen.y.toFixed(1)}px;"
            aria-hidden="true"
          >
            <span class="lpm-ring"></span>
            <span class="lpm-core"></span>
          </span>
        {:else}
          <div class="radar-empty">
            <span class="radar-empty-pill mono">Menunggu vektor pose 128-D...</span>
          </div>
        {/if}
      </div>

      <div class="radar-foot">
        <span class="mono" style="font-size:10.5px;color:var(--ink-muted);">
          {#if hasPoint && oodMessage}
            {oodMessage}
          {:else if pca}
            PC1 {pca.explained_variance[0]}% · PC2 {pca.explained_variance[1]}% · 11 klaster
          {:else}
            Proyeksi 128-D → 2D real-time
          {/if}
        </span>
      </div>
    </div>
  {/if}
</div>

<style>
  .radar-card {
    background: var(--bg-surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-card);
    padding: 14px 16px;
    box-shadow: var(--shadow-card);
  }

  .radar-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
  }

  .radar-toggle {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: transparent;
    border: none;
    padding: 0;
    color: var(--ink);
    cursor: pointer;
    text-align: left;
  }

  .radar-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--neutral-bar);
    flex-shrink: 0;
  }

  .radar-dot.live {
    background: var(--ok);
    box-shadow: 0 0 8px rgba(16, 185, 129, 0.7);
  }

  .radar-dot.ood {
    background: var(--err);
    box-shadow: 0 0 8px rgba(239, 68, 68, 0.75);
  }

  .radar-title {
    font-family: var(--font-display);
    font-size: 13px;
    font-weight: 700;
    letter-spacing: -0.015em;
    color: var(--ink);
  }

  .radar-coords {
    font-size: 11px;
    color: var(--ink-muted);
  }

  .radar-actions {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .radar-body {
    margin-top: 12px;
  }

  .radar-stage {
    position: relative;
    width: 100%;
    height: 204px;
    border-radius: 10px;
    border: 1px solid var(--line-subtle);
    background: var(--bg-stage);
    overflow: hidden;
  }

  .radar-stage canvas {
    width: 100%;
    height: 100%;
    display: block;
  }

  .radar-empty {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    pointer-events: none;
  }

  .radar-empty-pill {
    padding: 6px 14px;
    border-radius: var(--radius-pill);
    background: rgba(9, 9, 11, 0.82);
    backdrop-filter: blur(6px);
    -webkit-backdrop-filter: blur(6px);
    border: 1px solid rgba(255, 255, 255, 0.08);
    font-size: 11px;
    color: #E4E4E7;
    box-shadow: 0 10px 24px -8px rgba(0, 0, 0, 0.75);
  }

  :global([data-theme="light"]) .radar-empty-pill {
    background: rgba(255, 255, 255, 0.88);
    border-color: rgba(9, 9, 11, 0.12);
    color: #18181B;
  }

  .live-pulse-marker {
    position: absolute;
    width: 18px;
    height: 18px;
    transform: translate(-50%, -50%);
    pointer-events: none;
    display: grid;
    place-items: center;
  }

  .lpm-ring {
    position: absolute;
    inset: 0;
    border-radius: 50%;
    background: rgba(16, 185, 129, 0.45);
    animation: radar-ping 1.6s cubic-bezier(0, 0, 0.2, 1) infinite;
  }

  .lpm-core {
    position: relative;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #10B981;
    border: 1.5px solid #FAFAFA;
    box-shadow: 0 0 10px rgba(16, 185, 129, 0.9);
  }

  .live-pulse-marker.ood .lpm-ring {
    background: rgba(239, 68, 68, 0.5);
  }

  .live-pulse-marker.ood .lpm-core {
    background: #EF4444;
    box-shadow: 0 0 10px rgba(239, 68, 68, 0.9);
  }

  @keyframes radar-ping {
    0% { transform: scale(0.8); opacity: 0.9; }
    80%, 100% { transform: scale(2.4); opacity: 0; }
  }

  @media (prefers-reduced-motion: reduce) {
    .lpm-ring { animation: none; opacity: 0.4; }
  }

  .radar-foot {
    margin-top: 8px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
</style>
