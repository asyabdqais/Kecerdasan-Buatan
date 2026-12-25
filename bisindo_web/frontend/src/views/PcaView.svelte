<script>
  import { app } from '../lib/store.svelte.js';
  import { apiTestSample, CLASS_COLORS } from '../lib/api.js';
  import PageHeader from '../components/PageHeader.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import GlareHover from '../components/GlareHover.svelte';
  import ClickSpark from '../components/ClickSpark.svelte';
  import ShinyText from '../components/ShinyText.svelte';
  import { reveal } from '../lib/reveal.js';

  let canvasEl = $state(null);
  let activeClasses = $state([]);
  let showOodBoundary = $state(true);
  let zoomLevel = $state(1);
  let hoverPt = $state(null);
  let tipPos = $state({ x: 0, y: 0 });
  let screenPts = [];

  const classes = $derived(app.bootstrap?.classes || []);
  const oneHandSet = $derived(new Set(app.bootstrap?.one_hand_classes || ['C', 'E', 'I', 'L']));
  const pca = $derived(app.bootstrap?.pca || null);
  const globalXai = $derived(app.bootstrap?.global_xai || []);

  const classFilterMode = $derived.by(() => {
    if (classes.length === 0 || activeClasses.length === classes.length) return 'all';
    const allOne = activeClasses.every((c) => oneHandSet.has(c)) && activeClasses.length === oneHandSet.size;
    if (allOne) return '1h';
    const allTwo = activeClasses.every((c) => !oneHandSet.has(c)) && activeClasses.length === classes.length - oneHandSet.size;
    if (allTwo) return '2h';
    return 'custom';
  });

  function setHandFilter(mode) {
    if (mode === 'all') activeClasses = [...classes];
    else if (mode === '1h') activeClasses = classes.filter((c) => oneHandSet.has(c));
    else if (mode === '2h') activeClasses = classes.filter((c) => !oneHandSet.has(c));
  }

  $effect(() => {
    if (classes.length > 0 && activeClasses.length === 0) {
      activeClasses = [...classes];
    }
  });

  $effect(() => {
    const _theme = app.theme;
    const _q = app.pcaQuery;
    const _cls = activeClasses;
    const _h = hoverPt;
    const _ood = showOodBoundary;
    const _z = zoomLevel;
    if (canvasEl && pca) {
      drawPlot();
    }
  });

  function toggleClass(c) {
    if (activeClasses.length === classes.length) {
      activeClasses = [c];
    } else if (activeClasses.includes(c)) {
      const next = activeClasses.filter((item) => item !== c);
      activeClasses = next.length === 0 ? [...classes] : next;
    } else {
      activeClasses = [...activeClasses, c];
    }
  }

  function resetAll() {
    activeClasses = [...classes];
    zoomLevel = 1;
  }

  function stepZoom(delta) {
    zoomLevel = Number(Math.max(0.8, Math.min(2.4, zoomLevel + delta)).toFixed(2));
  }

  async function projectRandomSample() {
    try {
      const payload = await apiTestSample(app.activeModel);
      app.recordPrediction(payload.result, payload.sample.features, payload.sample.detected_hands, false);
      app.notify(`Sampel asli "${payload.sample.true_label}" diproyeksikan (prediksi ${payload.result.prediction}).`);
    } catch (_) {
      app.notify('Gagal mengambil sampel proyeksi.');
    }
  }

  function drawPlot() {
    const canvas = canvasEl;
    if (!canvas || !pca) return;
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = Math.max(300, rect.width);
    const H = Math.max(300, rect.height);
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    const ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);

    const isDark = app.theme === 'dark';
    ctx.fillStyle = isDark ? '#0D0D10' : '#FFFFFF';
    ctx.fillRect(0, 0, W, H);

    const pts = pca.points;
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const p of pts) {
      if (p.x < minX) minX = p.x;
      if (p.x > maxX) maxX = p.x;
      if (p.y < minY) minY = p.y;
      if (p.y > maxY) maxY = p.y;
    }
    const q = app.pcaQuery;
    if (q) {
      minX = Math.min(minX, q.x);
      maxX = Math.max(maxX, q.x);
      minY = Math.min(minY, q.y);
      maxY = Math.max(maxY, q.y);
    }

    const midX = (minX + maxX) / 2;
    const midY = (minY + maxY) / 2;
    const spanX = (maxX - minX || 1) / zoomLevel;
    const spanY = (maxY - minY || 1) / zoomLevel;
    const vMinX = midX - spanX / 2;
    const vMinY = midY - spanY / 2;

    const pad = 44;
    const mapX = (x) => pad + ((x - vMinX) / spanX) * (W - pad * 2);
    const mapY = (y) => H - pad - ((y - vMinY) / spanY) * (H - pad * 2);

    // Subtle hairline gridlines (6% white)
    ctx.strokeStyle = isDark ? 'rgba(255, 255, 255, 0.06)' : 'rgba(9, 9, 11, 0.05)';
    ctx.lineWidth = 1;
    for (let i = 1; i < 6; i++) {
      const gx = pad + ((W - pad * 2) * i) / 6;
      const gy = pad + ((H - pad * 2) * i) / 6;
      ctx.beginPath(); ctx.moveTo(gx, pad); ctx.lineTo(gx, H - pad); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(pad, gy); ctx.lineTo(W - pad, gy); ctx.stroke();
    }

    // Zero axes
    ctx.strokeStyle = isDark ? 'rgba(255, 255, 255, 0.13)' : 'rgba(9, 9, 11, 0.14)';
    const zeroX = mapX(0);
    const zeroY = mapY(0);
    if (zeroY >= pad && zeroY <= H - pad) {
      ctx.beginPath(); ctx.moveTo(pad, zeroY); ctx.lineTo(W - pad, zeroY); ctx.stroke();
    }
    if (zeroX >= pad && zeroX <= W - pad) {
      ctx.beginPath(); ctx.moveTo(zeroX, pad); ctx.lineTo(zeroX, H - pad); ctx.stroke();
    }

    const activeSet = new Set(activeClasses);

    // Optional OOD cluster dispersion envelopes around active centroids
    if (showOodBoundary) {
      for (const c of pca.centroids) {
        if (!activeSet.has(c.label)) continue;
        const members = pts.filter((p) => p.label === c.label);
        if (members.length < 3) continue;
        const cx = mapX(c.x);
        const cy = mapY(c.y);
        const dists = members.map((p) => Math.hypot(mapX(p.x) - cx, mapY(p.y) - cy)).sort((a, b) => a - b);
        const r85 = dists[Math.min(dists.length - 1, Math.floor(dists.length * 0.85))];
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = CLASS_COLORS[c.label];
        ctx.globalAlpha = 0.24;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.arc(cx, cy, Math.max(18, r85), 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }
    }

    // Sample points
    screenPts = [];
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      const active = activeSet.has(p.label);
      const sx = mapX(p.x);
      const sy = mapY(p.y);
      if (sx < 0 || sx > W || sy < 0 || sy > H) continue;
      if (active) screenPts.push({ sx, sy, label: p.label, id: p.id ?? i, x: p.x, y: p.y });
      ctx.beginPath();
      ctx.arc(sx, sy, active ? 3.6 : 2, 0, Math.PI * 2);
      ctx.fillStyle = CLASS_COLORS[p.label];
      ctx.globalAlpha = active ? 0.85 : 0.1;
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    // Hover ring
    if (hoverPt) {
      ctx.beginPath();
      ctx.arc(hoverPt.sx, hoverPt.sy, 7.5, 0, Math.PI * 2);
      ctx.strokeStyle = isDark ? '#FAFAFA' : '#09090B';
      ctx.lineWidth = 1.6;
      ctx.stroke();
    }

    // Centroids
    for (const c of pca.centroids) {
      if (!activeSet.has(c.label)) continue;
      const sx = mapX(c.x);
      const sy = mapY(c.y);
      if (sx < 0 || sx > W || sy < 0 || sy > H) continue;
      ctx.fillStyle = isDark ? '#121215' : '#FFFFFF';
      ctx.strokeStyle = CLASS_COLORS[c.label];
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(sx, sy, 10.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = CLASS_COLORS[c.label];
      ctx.font = '600 10.5px "Geist Mono", monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(c.label, sx, sy + 0.5);
    }

    // Query point & 3 nearest neighbors (synced live from TranslatorView)
    if (q) {
      const qx = mapX(q.x);
      const qy = mapY(q.y);
      const qColor = q.isOod ? '#EF4444' : '#F59E0B';

      ctx.save();
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = qColor;
      ctx.lineWidth = 1.5;
      for (const nn of q.neighbors || []) {
        ctx.beginPath();
        ctx.moveTo(qx, qy);
        ctx.lineTo(mapX(nn.x), mapY(nn.y));
        ctx.stroke();
      }
      ctx.restore();

      ctx.strokeStyle = isDark ? '#FAFAFA' : '#09090B';
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      ctx.moveTo(qx - 11, qy); ctx.lineTo(qx + 11, qy);
      ctx.moveTo(qx, qy - 11); ctx.lineTo(qx, qy + 11);
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(qx, qy, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = qColor;
      ctx.fill();
      ctx.lineWidth = 1.6;
      ctx.strokeStyle = isDark ? '#121215' : '#FFFFFF';
      ctx.stroke();

      ctx.fillStyle = q.isOod ? '#FCA5A5' : (isDark ? '#FAFAFA' : '#09090B');
      ctx.font = '600 11px "Geist Mono", monospace';
      ctx.textAlign = 'left';
      ctx.fillText(q.isOod ? `OOD · ${q.label}` : `QUERY: ${q.label}`, qx + 14, qy - 8);
    }

    // Axis ticks (#71717A)
    ctx.fillStyle = '#71717A';
    ctx.font = '500 10.5px "Geist Mono", monospace';
    ctx.textAlign = 'right';
    ctx.fillText(`PC1 (${pca.explained_variance[0]}% varians)`, W - 16, H - 14);
    ctx.textAlign = 'left';
    ctx.fillText(`PC2 (${pca.explained_variance[1]}% varians)`, 16, 20);
  }

  function pickNearestPoint(clientX, clientY, radius = 16) {
    if (!canvasEl) return null;
    const rect = canvasEl.getBoundingClientRect();
    const mx = clientX - rect.left;
    const my = clientY - rect.top;
    let nearest = null;
    let best = radius;
    for (const pt of screenPts) {
      const d = Math.hypot(pt.sx - mx, pt.sy - my);
      if (d < best) {
        best = d;
        nearest = pt;
      }
    }
    if (nearest) {
      tipPos = {
        x: Math.min(Math.max(8, rect.width - 210), Math.max(8, mx + 10)),
        y: Math.max(8, my - 38),
      };
    }
    return nearest;
  }

  function handleMouseMove(e) {
    hoverPt = pickNearestPoint(e.clientX, e.clientY, 14);
  }

  function handlePointerDown(e) {
    // Enable tap-to-inspect scatter points on mobile touchscreens
    if (e.pointerType === 'touch' || e.pointerType === 'pen') {
      const hit = pickNearestPoint(e.clientX, e.clientY, 26);
      hoverPt = hit && hoverPt && hit.id === hoverPt.id ? null : hit;
    }
  }
</script>

<svelte:window onresize={() => drawPlot()} />

<div>
  <PageHeader
    title="Ruang Fitur PCA 2D"
    subtitle={pca
      ? `Proyeksi 128-D ke 2D (PC1 ${pca.explained_variance[0]}% · PC2 ${pca.explained_variance[1]}%).`
      : 'Proyeksi fitur tangan 128-D ke ruang klaster 2D.'}
    background="dotgrid-static"
    titleEffect="split"
  >
    {#snippet actions()}
      <ClickSpark sparkColor="#F59E0B" sparkRadius={18}>
        <button class="btn btn-ink btn-sm" onclick={projectRandomSample}>
          Proyeksikan Sampel Acak
        </button>
      </ClickSpark>
    {/snippet}
  </PageHeader>

  <section class="pca-split rail-band">
    <!-- Main Dark Visualization Card with Floating Header Control Pills -->
    <ObsidianCard mode="static" padding="20px 22px">
      <div class="pca-toolbar">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-size:14px;font-weight:600;color:var(--ink);">Sebaran Klaster 11 Kelas</span>
          <span class="tag tabular">{activeClasses.length}/{classes.length || 11} aktif</span>
        </div>
        <div class="pca-controls">
          <div class="filter-group" role="group" aria-label="Filter kelas tangan">
            <button class="ctrl-pill" class:on={classFilterMode === 'all'} onclick={() => setHandFilter('all')}>Semua</button>
            <button class="ctrl-pill" class:on={classFilterMode === '1h'} onclick={() => setHandFilter('1h')}>1 Tangan</button>
            <button class="ctrl-pill" class:on={classFilterMode === '2h'} onclick={() => setHandFilter('2h')}>2 Tangan</button>
          </div>
          <button
            class="ctrl-pill"
            class:on={showOodBoundary}
            onclick={() => (showOodBoundary = !showOodBoundary)}
          >
            <span class="ctrl-dot" class:on={showOodBoundary}></span>
            Batas OOD
          </button>
          <button class="ctrl-pill tabular" onclick={() => stepZoom(-0.25)} aria-label="Perkecil">−</button>
          <span class="mono" style="font-size:11.5px;color:var(--ink-muted);min-width:38px;text-align:center;">
            {Math.round(zoomLevel * 100)}%
          </span>
          <button class="ctrl-pill tabular" onclick={() => stepZoom(0.25)} aria-label="Perbesar">+</button>
          <button class="ctrl-pill" onclick={resetAll}>Reset Zoom</button>
        </div>
      </div>

      <div class="pca-frame">
        <canvas
          bind:this={canvasEl}
          data-cursor="precision"
          onmousemove={handleMouseMove}
          onpointerdown={handlePointerDown}
          onmouseleave={() => (hoverPt = null)}
        ></canvas>
        {#if hoverPt}
          <div class="pca-tip" style="left:{tipPos.x}px;top:{tipPos.y}px;">
            <span class="tip-dot" style="background:{CLASS_COLORS[hoverPt.label]}"></span>
            <span>Huruf <strong>{hoverPt.label}</strong> · #{hoverPt.id}</span>
            <span class="mono" style="color:var(--ink-muted);">({hoverPt.x}, {hoverPt.y})</span>
          </div>
        {/if}
      </div>

      <div class="legend-strip">
        {#each classes as c}
          <button
            class="legend-btn"
            class:dim={!activeClasses.includes(c)}
            onclick={() => toggleClass(c)}
          >
            <span class="swatch" style="background:{CLASS_COLORS[c]}"></span>
            <span>{c}</span>
          </button>
        {/each}
      </div>
    </ObsidianCard>

    <div class="pca-side">
      <div use:reveal={{ delay: 40 }}>
        <GlareHover glareColor="rgba(245, 158, 11, 0.14)" padding="22px">
          <div class="side-title">
            <ShinyText text="Proyeksi Query Aktif" speed={4.5} />
          </div>

          <div class="query-box">
            {#if app.pcaQuery}
              <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
                <strong>Query:</strong>
                <span class="tag {app.pcaQuery.isOod ? 'tag-err' : 'tag-accent'}">{app.pcaQuery.label}</span>
                <span class="mono">{app.pcaQuery.confidence.toFixed(1)}%</span>
                {#if app.pcaQuery.isOod}
                  <span class="tag tag-err" style="font-size:10px;">OOD</span>
                {/if}
              </div>
              {#if app.pcaQuery.oodMessage}
                <div style="font-size:11.5px;color:{app.pcaQuery.isOod ? 'var(--err)' : 'var(--ink-secondary)'};margin-bottom:8px;">
                  {app.pcaQuery.oodMessage}
                </div>
              {/if}
              <div class="mono" style="font-size:11px;color:var(--ink-muted);margin-bottom:10px;">
                PCA ({app.pcaQuery.x}, {app.pcaQuery.y})
              </div>
              <div class="label-xs" style="margin-bottom:6px;">3 Tetangga Terdekat</div>
              <div class="mono" style="font-size:11.5px;line-height:1.7;">
                {#each app.pcaQuery.neighbors as n, idx}
                  <div>0{idx + 1}. Sampel <code>#{n.id}</code> (<strong>{n.label}</strong>) · d={n.distance}</div>
                {/each}
              </div>
            {:else}
              <span style="color:var(--ink-muted);">Belum ada titik aktif.</span>
            {/if}
          </div>
        </GlareHover>
      </div>

      <div use:reveal={{ delay: 110 }}>
        <ObsidianCard mode="interactive" padding="22px">
          <div class="side-title" style="margin-bottom:14px;">Kontribusi Anatomis Global</div>
          <div class="meter-list">
            {#each globalXai as item, idx}
              <div>
                <div class="meter-head">
                  <span>{item.region}</span>
                  <span class="mono">{item.importance.toFixed(1)}%</span>
                </div>
                <div class="meter-track">
                  <div class="meter-fill {idx === 0 ? 'accent' : 'ok'}" style="width:{Math.min(100, item.importance * 2.5)}%"></div>
                </div>
              </div>
            {/each}
          </div>
        </ObsidianCard>
      </div>
    </div>
  </section>
</div>

<style>
  .pca-split {
    display: grid;
    grid-template-columns: 1.58fr 0.72fr;
    gap: 20px;
    padding-bottom: 36px;
  }

  .pca-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 14px;
  }

  .pca-controls {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }

  .filter-group {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding-right: 6px;
    margin-right: 2px;
    border-right: 1px solid var(--line-subtle);
  }

  .ctrl-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 30px;
    padding: 0 11px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease), transform 150ms var(--ease);
  }

  .ctrl-pill:hover {
    border-color: var(--line-strong);
    color: var(--ink);
    transform: translateY(-1px);
  }

  .ctrl-pill:active { transform: scale(0.97); }
  .ctrl-pill.on { border-color: var(--line-strong); color: var(--ink); }

  .ctrl-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--neutral-bar);
  }

  .ctrl-dot.on { background: var(--ok); }

  .pca-frame {
    position: relative;
    width: 100%;
    height: 500px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: var(--bg-stage);
    overflow: hidden;
  }

  .pca-frame canvas {
    width: 100%;
    height: 100%;
    display: block;
    cursor: crosshair;
  }

  .pca-tip {
    position: absolute;
    pointer-events: none;
    z-index: 10;
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 7px 12px;
    border-radius: 10px;
    background: #18181C;
    border: 1px solid rgba(255, 255, 255, 0.12);
    color: #F4F4F5;
    font-size: 11.5px;
    white-space: nowrap;
    box-shadow: 0 14px 30px -10px rgba(0, 0, 0, 0.8);
  }

  .tip-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
  }

  .legend-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 16px;
  }

  .legend-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 11px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    font-family: var(--font-mono);
    font-size: 11.5px;
    font-weight: 500;
    color: var(--ink);
    cursor: pointer;
    transition: opacity var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease), transform 150ms var(--ease);
  }

  .legend-btn:hover { border-color: var(--line-strong); transform: translateY(-1px); }
  .legend-btn.dim { opacity: 0.28; }

  .swatch {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: block;
  }

  .pca-side {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .side-title {
    font-family: var(--font-display);
    font-size: 15px;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin-bottom: 12px;
    color: var(--ink);
  }

  .query-box {
    padding: 14px;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    border-radius: var(--radius-nested);
    font-size: 12.5px;
  }

  @media (max-width: 1020px) {
    .pca-split { grid-template-columns: 1fr; }
    .pca-frame { height: 420px; }
  }

  @media (max-width: 640px) {
    .pca-frame { height: 340px; }
    .pca-controls {
      width: 100%;
      flex-wrap: nowrap;
      overflow-x: auto;
      scrollbar-width: none;
      padding-bottom: 4px;
    }
    .pca-controls::-webkit-scrollbar { display: none; }
    .ctrl-pill {
      flex-shrink: 0;
      min-height: 36px;
    }
    .legend-strip {
      flex-wrap: nowrap;
      overflow-x: auto;
      scrollbar-width: none;
      padding-bottom: 4px;
    }
    .legend-strip::-webkit-scrollbar { display: none; }
    .legend-btn {
      flex-shrink: 0;
      min-height: 36px;
    }
  }
</style>
