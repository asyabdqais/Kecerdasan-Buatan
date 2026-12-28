<script>
  import { app } from '../lib/store.svelte.js';
  import PageHeader from '../components/PageHeader.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import CountUp from '../components/CountUp.svelte';
  import StatusBadge from '../components/StatusBadge.svelte';
  import { reveal } from '../lib/reveal.js';

  const ORDER = ['SVM', 'KNN'];

  let cvTab = $state('kfold5'); // 'kfold5' | 'loso'
  let cvTabInitialized = $state(false);
  let cmModel = $state('SVM');
  let inspected = $state(null);

  const ev = $derived(app.bootstrap?.evaluation || null);
  const cvProto = $derived(ev?.cv_protocol || app.bootstrap?.cv_protocol || null);
  const kfold5Cv = $derived(ev?.cv_protocols?.kfold5 || null);
  const losoCv = $derived(ev?.cv_protocols?.loso || null);
  const activeCv = $derived(cvTab === 'loso' ? losoCv : (kfold5Cv || ev));

  $effect(() => {
    if (!cvTabInitialized && cvProto) {
      cvTab = cvProto.loso_active ? 'loso' : 'kfold5';
      cvTabInitialized = true;
    }
  });

  const models = $derived(activeCv?.active ? activeCv.models : null);
  const perSubject = $derived(activeCv?.active ? (activeCv.per_subject || []) : []);
  const subjectSummary = $derived(activeCv?.active ? (activeCv.subject_summary || null) : null);
  const classes = $derived(ev?.dataset?.classes || []);

  const rankedKeys = $derived(
    models
      ? [...ORDER]
          .filter((k) => models[k])
          .sort((a, b) => (models[b].oof_accuracy ?? models[b].test_accuracy) - (models[a].oof_accuracy ?? models[a].test_accuracy))
      : ORDER
  );
  const primaryKey = $derived(activeCv?.primary_model || rankedKeys[0] || 'SVM');
  const primaryModel = $derived(models?.[primaryKey] || models?.SVM || null);
  const secondaryKey = $derived(primaryKey === 'SVM' ? 'KNN' : 'SVM');

  const dist = $derived(ev?.dataset?.distribution || []);
  const distByLabel = $derived(Object.fromEntries(dist.map((d) => [d.label, d])));
  const maxDist = $derived(Math.max(1, ...dist.map((d) => d.count)));

  const cm = $derived(activeCv?.confusion_matrices?.[cmModel] || []);
  const cmMax = $derived(Math.max(1, ...cm.flat()));
  const perClassF1 = $derived(activeCv?.per_class_f1?.[cmModel] || {});
  const perClassDetail = $derived(activeCv?.per_class_metrics?.[cmModel] || {});
  const activeStability = $derived(activeCv?.stability_buckets?.[cmModel] || null);

  function modelShortName(key) {
    return key === 'SVM' ? 'SVM Linear' : 'KNN (K=1)';
  }

  function switchCvTab(next) {
    cvTab = next;
    inspected = null;
  }

  function cellStyle(rIdx, cIdx, val) {
    const isDiag = rIdx === cIdx;
    const intensity = val / cmMax;
    if (val > 0 && isDiag) {
      const bg = `rgba(16, 185, 129, ${0.18 + intensity * 0.72})`;
      const color = intensity > 0.35 ? '#FFFFFF' : 'var(--ink)';
      return `background:${bg};color:${color};`;
    }
    if (val > 0 && !isDiag) {
      const bg = `rgba(239, 68, 68, ${0.28 + intensity * 0.62})`;
      return `background:${bg};color:#FFFFFF;`;
    }
    return 'background:var(--bg-nested);color:var(--ink-muted);';
  }

  function inspectCell(rIdx, cIdx, val) {
    const rowSum = (cm[rIdx] || []).reduce((a, b) => a + b, 0) || 1;
    inspected = {
      r: rIdx,
      c: cIdx,
      val,
      trueLbl: classes[rIdx],
      predLbl: classes[cIdx],
      rowSum,
    };
  }
</script>

<div>
  <PageHeader
    title="Evaluasi Model"
    subtitle={`Benchmark KNN & SVM Linear dengan 5-Fold & LOSO CV (${ev?.dataset?.total_samples || 554} sampel).`}
    background="particles"
    titleEffect="split"
  >
    {#snippet actions()}
      <div class="tabs" role="tablist" aria-label="Protokol Cross-Validation">
        <button
          type="button"
          class="tab-btn"
          class:active={cvTab === 'kfold5'}
          onclick={() => switchCvTab('kfold5')}
        >
          5-Fold OOF
        </button>
        <button
          type="button"
          class="tab-btn"
          class:active={cvTab === 'loso'}
          onclick={() => switchCvTab('loso')}
        >
          LOSO {losoCv?.active ? `(${losoCv.n_subjects})` : '(Siap)'}
        </button>
      </div>
    {/snippet}
  </PageHeader>

  {#if ev}
    <!-- Single Compact CV Info Strip -->
    {#if cvProto}
      <section class="rail-band" style="padding-bottom:14px;">
        <div class="proto-strip" class:loso={cvProto.loso_active}>
          <span class="proto-strip-text">
            {cvProto.loso_active
              ? `Mode LOSO (${cvProto.n_subjects} Subjek) & ${cvProto.n_folds}-Fold OOF Aktif`
              : `Mode ${cvProto.n_folds}-Fold OOF · Tambah subject_id untuk LOSO`}
          </span>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            {#if activeCv?.active}
              <span class="mono proto-meta">
                OOF {activeCv.oof_correct}/{activeCv.oof_total} · OOD Valid {activeCv.ood_in_dist_rate.toFixed(2)}%
              </span>
            {/if}
            <button type="button" class="btn btn-ink btn-sm" onclick={() => app.openDatasetRecorder()}>
              <span>Rekam Sampel</span>
            </button>
          </div>
        </div>
      </section>
    {/if}

    {#if cvTab === 'loso' && !losoCv?.active}
      <section class="rail-band" style="padding-bottom:40px;">
        <ObsidianCard mode="static" padding="32px 28px">
          <div class="loso-empty-inner">
            <StatusBadge tone="accent">LOSO · Menunggu subject_id</StatusBadge>
            <h2 class="loso-empty-title">Kolom subject_id belum ada di landmarks.csv</h2>
            <p class="loso-empty-sub">
              Tambahkan kolom <code>subject_id</code> (min. 2 subjek) untuk menjalankan Leave-One-Subject-Out CV pada KNN &amp; SVM Linear.
            </p>
            <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap;">
              <button type="button" class="btn btn-ink" onclick={() => app.openDatasetRecorder()}>
                Rekam Sampel (subject_id)
              </button>
              <button type="button" class="btn" onclick={() => switchCvTab('kfold5')}>
                Lihat 5-Fold OOF
              </button>
            </div>
          </div>
        </ObsidianCard>
      </section>
    {:else if models}
      <!-- Top 3 KPI Cards (#1 SVM Linear, #2 KNN, Macro F1 & Latensi) -->
      <section class="kpi-strip-3 rail-band">
        {#each rankedKeys as k, idx}
          {@const m = models[k]}
          {@const acc = m.oof_accuracy ?? m.test_accuracy}
          <div use:reveal={{ delay: idx * 60 }}>
            <ObsidianCard mode="interactive" padding="20px 22px">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <div style="display:flex;align-items:center;gap:8px;">
                  <span class="rank-badge" class:first={idx === 0}>#{idx + 1}</span>
                  <span style="font-size:13.5px;font-weight:600;color:var(--ink);">{m.name}</span>
                </div>
                <StatusBadge tone={idx === 0 ? 'ok' : 'neutral'}>
                  {idx === 0 ? (activeCv?.short_badge || 'OOF #1') : `F1 ${m.macro_f1.toFixed(2)}%`}
                </StatusBadge>
              </div>
              <div class="kpi-num tabular" style="color:{idx === 0 ? 'var(--ok)' : 'var(--ink)'};">
                <CountUp to={acc} decimals={2} suffix="%" delay={80 + idx * 70} />
              </div>
              <div class="kpi-sub tabular">
                {m.oof_correct ?? m.correct}/{m.oof_total ?? m.total_test} OOF benar · Mean {m.cv_accuracy.toFixed(2)}% ± {m.cv_std.toFixed(2)}%
              </div>
              <div class="meter-track" style="margin-top:14px;">
                <div class="meter-fill {idx === 0 ? 'ok' : 'muted'}" style="width:{Math.min(100, acc)}%"></div>
              </div>
            </ObsidianCard>
          </div>
        {/each}

        <div use:reveal={{ delay: 120 }}>
          <ObsidianCard mode="interactive" padding="20px 22px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <span class="label-xs">Macro F1 &amp; Latensi</span>
              <StatusBadge tone="accent">{modelShortName(primaryKey)}</StatusBadge>
            </div>
            <div class="kpi-num tabular">
              <CountUp to={primaryModel?.macro_f1 ?? 0} decimals={2} suffix="%" delay={180} />
            </div>
            <div class="kpi-sub tabular">
              {primaryKey} {(primaryModel?.avg_latency_ms ?? 0).toFixed(2)} ms
              <span style="color:var(--ink-muted);"> · {secondaryKey} {(models[secondaryKey]?.avg_latency_ms ?? 0).toFixed(2)} ms</span>
            </div>
            <div class="meter-track" style="margin-top:14px;">
              <div class="meter-fill accent" style="width:{Math.min(100, primaryModel?.macro_f1 ?? 0)}%"></div>
            </div>
          </ObsidianCard>
        </div>
      </section>

      <!-- Per-Fold / Per-Subject CV Breakdown + Dataset Distribution -->
      <section class="eval-split rail-band">
        {#if perSubject.length > 0 && subjectSummary}
          <div use:reveal={{ delay: 40 }}>
            <ObsidianCard mode="static" padding="24px">
              <div class="loso-head">
                <div class="pane-title" style="margin:0;">
                  {cvTab === 'loso'
                    ? `Rincian LOSO (${activeCv.n_subjects} Subjek)`
                    : `Rincian ${activeCv.n_folds}-Fold OOF`}
                </div>
                <div class="summary-pills">
                  <span class="tag tabular">Mean {subjectSummary.mean_accuracy.toFixed(2)}% ± {subjectSummary.std_accuracy.toFixed(2)}%</span>
                  <span class="tag tabular">F1 {subjectSummary.mean_f1_macro.toFixed(2)}%</span>
                </div>
              </div>

              <div class="table-scroll table-frame" style="margin-bottom:18px;">
                <table class="ledger-table f1-table">
                  <thead>
                    <tr>
                      <th>{cvTab === 'loso' ? 'Subjek' : 'Fold'}</th>
                      <th>Sampel</th>
                      <th>SVM Linear</th>
                      <th>KNN (K=1)</th>
                      <th>Macro F1</th>
                    </tr>
                  </thead>
                  <tbody>
                    {#each perSubject as row}
                      <tr>
                        <td><strong>{row.subject_id}</strong></td>
                        <td class="mono">{row.n_samples}</td>
                        <td class="mono" style="font-weight:700;color:var(--ok);">{row.model_accuracies?.SVM?.toFixed(2)}%</td>
                        <td class="mono">{row.model_accuracies?.KNN?.toFixed(2)}%</td>
                        <td class="mono" style="color:var(--ink-muted);">{row.f1_macro.toFixed(2)}%</td>
                      </tr>
                    {/each}
                  </tbody>
                </table>
              </div>

              <div class="meter-list">
                {#each perSubject as row}
                  {@const barTone = row.accuracy >= 95 ? 'ok' : row.accuracy >= 85 ? 'accent' : 'warn'}
                  <div>
                    <div class="meter-head">
                      <span><strong>{row.subject_id}</strong> <span class="mono" style="font-size:11px;color:var(--ink-muted);">({row.correct}/{row.n_samples})</span></span>
                      <span class="mono" style="font-size:12px;">{row.accuracy.toFixed(2)}%</span>
                    </div>
                    <div class="meter-track">
                      <div class="meter-fill {barTone}" style="width:{Math.max(4, Math.min(100, row.accuracy))}%"></div>
                    </div>
                  </div>
                {/each}
              </div>
            </ObsidianCard>
          </div>
        {/if}

        <div use:reveal={{ delay: 100 }}>
          <ObsidianCard mode="static" padding="24px">
            <div class="pane-title">Distribusi Dataset ({ev.dataset.total_samples} Sampel)</div>
            <div class="meter-list">
              {#each dist as d}
                <div>
                  <div class="meter-head mono">
                    <span>Huruf {d.label} <span style="color:var(--ink-muted);">({d.type})</span></span>
                    <span>{d.count}</span>
                  </div>
                  <div class="meter-track">
                    <div class="meter-fill {d.hands === 1 ? 'ok' : 'muted'}" style="width:{(d.count / maxDist) * 100}%"></div>
                  </div>
                </div>
              {/each}
            </div>
          </ObsidianCard>
        </div>
      </section>

      <!-- Interactive Out-of-Fold Confusion Matrix & Per-Class Breakdown -->
      <section class="rail-band" style="padding-bottom:44px;" use:reveal={{ delay: 40 }}>
        <ObsidianCard mode="static" padding="24px">
          <div class="cm-top">
            <div>
              <span class="pane-title" style="margin:0;">Confusion Matrix 11×11 &amp; Metrik Per Huruf</span>
              {#if activeStability}
                <div style="display:flex;gap:8px;margin-top:6px;flex-wrap:wrap;">
                  <span class="tag tag-ok tabular">Optimal ≥90%: {activeStability.optimal.count} kelas</span>
                  <span class="tag tabular">Stabil 75–89%: {activeStability.stabil.count} kelas</span>
                  {#if activeStability.perlu_latih.count > 0}
                    <span class="tag tag-err tabular">Perlu Latih &lt;75%: {activeStability.perlu_latih.count} kelas</span>
                  {/if}
                </div>
              {/if}
            </div>
            <div class="tabs">
              {#each ORDER as k}
                <button class="tab-btn" class:active={cmModel === k} onclick={() => { cmModel = k; inspected = null; }}>
                  {modelShortName(k)}
                </button>
              {/each}
            </div>
          </div>

          <div class="cm-split">
            <div>
              <div style="font-size:12px;color:var(--ink-muted);margin-bottom:10px;">
                Baris = Asli · Kolom = Prediksi
              </div>
              <div class="cm-scroll-wrap">
                <div class="cm-grid">
                  <div class="cm-hdr cm-hdr-sticky">A\P</div>
                  {#each classes as c}
                    <div class="cm-hdr">{c}</div>
                  {/each}

                  {#each cm as row, rIdx}
                    <div class="cm-hdr cm-hdr-sticky">{classes[rIdx]}</div>
                    {#each row as val, cIdx}
                      <button
                        class="cm-cell"
                        class:selected={inspected && inspected.r === rIdx && inspected.c === cIdx}
                        style={cellStyle(rIdx, cIdx, val)}
                        onmouseenter={() => inspectCell(rIdx, cIdx, val)}
                        onclick={() => inspectCell(rIdx, cIdx, val)}
                        title={`Asli: ${classes[rIdx]} | Prediksi: ${classes[cIdx]} | Jumlah: ${val}`}
                      >
                        {val}
                      </button>
                    {/each}
                  {/each}
                </div>
              </div>

              <div class="cm-inspector">
                {#if !inspected}
                  <span>Pilih sel matriks untuk rincian.</span>
                {:else if inspected.r === inspected.c}
                  <span>
                    <strong>Huruf {inspected.trueLbl}:</strong> {inspected.val}/{inspected.rowSum} tepat ({Math.round((inspected.val / inspected.rowSum) * 100)}%).
                  </span>
                {:else if inspected.val > 0}
                  <span>
                    <strong>Tertukar:</strong> {inspected.val} sampel <strong>{inspected.trueLbl}</strong> terbaca <strong>{inspected.predLbl}</strong>.
                  </span>
                  <button
                    class="btn btn-sm"
                    onclick={() => app.navigate('academy', { mode: 'practice', letter: inspected.trueLbl })}
                  >
                    Latih {inspected.trueLbl} →
                  </button>
                {:else}
                  <span>0 kekeliruan antara <strong>{inspected.trueLbl}</strong> dan <strong>{inspected.predLbl}</strong>.</span>
                {/if}
              </div>
            </div>

            <div>
              <div class="label-xs" style="margin-bottom:10px;">Per-Class F1 / Precision / Recall ({modelShortName(cmModel)})</div>
              <div class="table-scroll table-frame">
                <table class="ledger-table f1-table">
                  <thead>
                    <tr>
                      <th>Huruf</th>
                      <th>P / R</th>
                      <th>F1-Score</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {#each classes as c}
                      {@const det = perClassDetail[c]}
                      {@const f1 = det?.f1 ?? perClassF1[c] ?? 0}
                      {@const tone = f1 >= 90 ? 'ok' : f1 >= 75 ? 'warn' : 'err'}
                      {@const info = distByLabel[c]}
                      <tr>
                        <td>
                          <span style="font-family:var(--font-display);font-weight:700;">{c}</span>
                          <span class="mono" style="font-size:10.5px;color:var(--ink-muted);margin-left:4px;">{info ? `${info.hands}T` : ''}</span>
                        </td>
                        <td class="mono" style="color:var(--ink-muted);font-size:11px;">
                          {det ? `${det.precision.toFixed(2)} / ${det.recall.toFixed(2)}` : '—'}
                        </td>
                        <td>
                          <div style="display:flex;align-items:center;gap:8px;">
                            <div class="meter-track" style="width:56px;flex-shrink:0;">
                              <div class="meter-fill {tone}" style="width:{Math.max(4, f1)}%"></div>
                            </div>
                            <span class="mono" style="font-size:11.5px;">{f1.toFixed(2)}%</span>
                          </div>
                        </td>
                        <td>
                          <StatusBadge {tone}>{f1 >= 90 ? 'Optimal' : f1 >= 75 ? 'Stabil' : 'Perlu Latih'}</StatusBadge>
                        </td>
                      </tr>
                    {/each}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </ObsidianCard>
      </section>
    {/if}
  {/if}
</div>

<style>
  .kpi-strip-3 {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    padding-bottom: 18px;
  }

  .proto-strip {
    padding: 11px 16px;
    border-radius: 12px;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
  }

  .proto-strip.loso { border-color: var(--ok-border); }
  .proto-strip-text { font-size: 13px; font-weight: 500; color: var(--ink-secondary); }
  .proto-meta { font-size: 11.5px; color: var(--ink-muted); white-space: nowrap; }

  .loso-empty-inner {
    text-align: center;
    max-width: 500px;
    margin: 0 auto;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 12px;
  }

  .loso-empty-title {
    font-family: var(--font-display);
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.025em;
    color: var(--ink);
  }

  .loso-empty-sub {
    font-size: 13px;
    color: var(--ink-secondary);
    line-height: 1.55;
    margin-bottom: 6px;
  }

  .loso-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    margin-bottom: 16px;
  }

  .summary-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .eval-split {
    display: grid;
    grid-template-columns: 1.24fr 0.76fr;
    gap: 20px;
    align-items: start;
  }

  .table-frame {
    border: 1px solid var(--line);
    border-radius: 10px;
    overflow: hidden;
  }

  .f1-table th,
  .f1-table td {
    padding: 8px 12px;
  }

  .rank-badge {
    display: inline-grid;
    place-items: center;
    height: 22px;
    min-width: 28px;
    padding: 0 6px;
    border-radius: 6px;
    background: var(--action-bg);
    color: var(--action-ink);
    font-size: 11px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }

  .rank-badge.first {
    background: var(--accent-soft);
    color: var(--accent-text);
  }

  .pane-title {
    font-family: var(--font-display);
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin-bottom: 16px;
    color: var(--ink);
  }

  .cm-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    margin-bottom: 18px;
  }

  .cm-split {
    display: grid;
    grid-template-columns: minmax(0, 500px) minmax(0, 1fr);
    gap: 24px;
    align-items: start;
  }

  .cm-scroll-wrap {
    width: 100%;
    overflow-x: auto;
    padding-bottom: 6px;
    -webkit-overflow-scrolling: touch;
  }

  .cm-grid {
    display: grid;
    grid-template-columns: 28px repeat(11, minmax(34px, 1fr));
    gap: 2.5px;
    min-width: 432px;
    max-width: 472px;
    font-family: var(--font-mono);
    font-size: 10.5px;
  }

  .cm-hdr {
    display: grid;
    place-items: center;
    height: 22px;
    color: var(--ink-muted);
    font-weight: 500;
  }

  .cm-hdr-sticky {
    position: sticky;
    left: 0;
    z-index: 2;
    background: var(--bg-surface);
  }

  .cm-cell {
    aspect-ratio: 1;
    border: none;
    border-radius: 5px;
    display: grid;
    place-items: center;
    font-family: var(--font-mono);
    font-size: 10.5px;
    font-weight: 500;
    cursor: pointer;
    transition: transform var(--t-fast) var(--ease);
  }

  .cm-cell:hover,
  .cm-cell.selected {
    outline: 1.5px solid var(--ink);
    outline-offset: -1px;
  }

  .cm-inspector {
    margin-top: 12px;
    padding: 11px 14px;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    border-radius: var(--radius-nested);
    font-size: 12.5px;
    color: var(--ink-secondary);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }

  @media (max-width: 1080px) {
    .kpi-strip-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .eval-split, .cm-split { grid-template-columns: 1fr; }
  }

  @media (max-width: 600px) {
    .kpi-strip-3 { grid-template-columns: 1fr; gap: 10px; }
    .table-frame .ledger-table { min-width: 440px; }
  }
</style>
