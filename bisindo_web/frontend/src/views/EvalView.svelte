<script>
  import { slide } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import PageHeader from '../components/PageHeader.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import CountUp from '../components/CountUp.svelte';
  import StatusBadge from '../components/StatusBadge.svelte';
  import { reveal } from '../lib/reveal.js';

  const ORDER = ['ENSEMBLE', 'RF', 'SVM', 'KNN'];
  const PIPELINE = [
    { idx: '01', title: 'Kamera WebGL', desc: 'Webcam 60 FPS & foto' },
    { idx: '02', title: '21 Sendi MediaPipe', desc: 'Ekstraksi 1–2 tangan' },
    { idx: '03', title: 'Vektor 128-D', desc: 'Normalisasi wrist & skala' },
    { idx: '04', title: '4-Model + OOD', desc: 'Ensemble & OOD Guard' },
    { idx: '05', title: 'Leak-Free CV', desc: 'Scaler & PCA per fold' },
    { idx: '06', title: 'XAI & PCA', desc: 'Ghost Pose & peta 2D' },
  ];

  const CONCISE_RISKS = {
    'R-01': 'Pose acak memicu salah tebak; disaring Isolation Forest & batas jarak P95/P98.',
    'R-02': 'Sampel 2 tangan lebih sedikit; dipantau lewat Macro F1 OOF & bucket stabilitas.',
    'R-03': 'Tangan terhalang menghasilkan vektor nol; dijaga validasi jumlah tangan & tahan commit.',
    'R-04': 'Huruf dinamis (J, Z) belum didukung frame statis; difokuskan pada 11 huruf A–L.',
    'R-05': 'Variasi tangan responden baru; dimitigasi normalisasi skala & perekam LOSO subject_id.',
    'R-06': 'Cahaya redup mengganggu deteksi; ekstraksi 100% di browser dengan pre-check cahaya.',
  };

  let cmModel = $state('ENSEMBLE');
  let inspected = $state(null);
  let risksOpen = $state(false);

  const ev = $derived(app.bootstrap?.evaluation || null);
  const cvProto = $derived(ev?.cv_protocol || app.bootstrap?.cv_protocol || null);
  const models = $derived(ev?.models || null);
  const perSubject = $derived(ev?.per_subject || []);
  const subjectSummary = $derived(ev?.subject_summary || null);
  const classes = $derived(ev?.dataset?.classes || []);
  const team = $derived(app.bootstrap?.team || null);

  const rankedKeys = $derived(
    models
      ? [...ORDER]
          .filter((k) => models[k])
          .sort((a, b) => (models[b].oof_accuracy ?? models[b].test_accuracy) - (models[a].oof_accuracy ?? models[a].test_accuracy))
      : ORDER
  );
  const bestF1Key = $derived(
    models ? ORDER.reduce((a, b) => (models[b].macro_f1 > models[a].macro_f1 ? b : a), 'ENSEMBLE') : 'ENSEMBLE'
  );
  const ensembleModel = $derived(models?.ENSEMBLE || null);

  const dist = $derived(ev?.dataset?.distribution || []);
  const distByLabel = $derived(Object.fromEntries(dist.map((d) => [d.label, d])));
  const maxDist = $derived(Math.max(1, ...dist.map((d) => d.count)));

  const cm = $derived(ev?.confusion_matrices?.[cmModel] || []);
  const cmMax = $derived(Math.max(1, ...cm.flat()));
  const perClassF1 = $derived(ev?.per_class_f1?.[cmModel] || {});
  const perClassDetail = $derived(ev?.per_class_metrics?.[cmModel] || {});
  const activeStability = $derived(ev?.stability_buckets?.[cmModel] || null);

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
    title="Evaluasi & Arsitektur"
    subtitle={`Benchmark 4 model bebas kebocoran data (${ev?.dataset?.total_samples || 554} sampel).`}
    background="particles"
    titleEffect="split"
  >
    {#snippet actions()}
      {#if cvProto}
        <span class="tag {cvProto.loso_active ? 'tag-ok' : 'tag-accent'}">
          {cvProto.loso_active ? `LOSO (${cvProto.n_subjects} Subjek)` : `${cvProto.n_folds}-Fold OOF`}
        </span>
      {/if}
    {/snippet}
  </PageHeader>

  {#if ev && models}
    <!-- Single Compact CV Info Strip -->
    {#if cvProto}
      <section class="rail-band" style="padding-bottom:14px;">
        <div class="proto-strip" class:loso={cvProto.loso_active}>
          <span class="proto-strip-text">
            {cvProto.loso_active
              ? `Mode LOSO Aktif · ${cvProto.n_subjects} Subjek Unik`
              : `Mode ${cvProto.n_folds}-Fold OOF · Tambah subject_id untuk LOSO`}
          </span>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <span class="mono proto-meta">
              OOF {cvProto.oof_correct}/{cvProto.oof_total} · OOD Valid {cvProto.ood_in_dist_rate.toFixed(2)}%
            </span>
            <button type="button" class="btn btn-ink btn-sm" onclick={() => app.openDatasetRecorder()}>
              <span>Rekam Sampel</span>
            </button>
          </div>
        </div>
      </section>
    {/if}

    <!-- Top Bento Model KPI Strip (Consistent 2-Decimal Formatting) -->
    <section class="kpi-strip rail-band">
      {#each rankedKeys.slice(0, 3) as k, idx}
        {@const m = models[k]}
        {@const acc = m.oof_accuracy ?? m.test_accuracy}
        <div use:reveal={{ delay: idx * 60 }}>
          <ObsidianCard mode="interactive" padding="20px 22px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="rank-badge" class:first={idx === 0}>#{idx + 1}</span>
                <span style="font-size:13px;font-weight:600;color:var(--ink);">{m.name}</span>
              </div>
              <StatusBadge tone={idx === 0 ? 'ok' : 'neutral'}>
                {idx === 0 ? (cvProto?.short_badge || 'OOF #1') : `F1 ${m.macro_f1.toFixed(2)}%`}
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

      <div use:reveal={{ delay: 180 }}>
        <ObsidianCard mode="interactive" padding="20px 22px">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
            <span class="label-xs">Macro F1 &amp; Latensi</span>
            <StatusBadge tone="accent">Meta-Ensemble</StatusBadge>
          </div>
          <div class="kpi-num tabular">
            <CountUp to={ensembleModel?.macro_f1 ?? models[bestF1Key].macro_f1} decimals={2} suffix="%" delay={240} />
          </div>
          <div class="kpi-sub tabular">
            Ensemble {(ensembleModel?.avg_latency_ms ?? 0).toFixed(2)} ms/sampel
            <span style="color:var(--ink-muted);"> · KNN {models.KNN.avg_latency_ms.toFixed(2)} ms</span>
          </div>
          <div class="meter-track" style="margin-top:14px;">
            <div class="meter-fill accent" style="width:{Math.min(100, ensembleModel?.macro_f1 ?? models[bestF1Key].macro_f1)}%"></div>
          </div>
        </ObsidianCard>
      </div>
    </section>

    <!-- Dedicated LOSO Per-Subject / Per-Fold Breakdown Card -->
    {#if perSubject.length > 0 && subjectSummary}
      <section class="rail-band" use:reveal={{ delay: 40 }}>
        <ObsidianCard mode="static" padding="24px">
          <div class="loso-head">
            <div class="pane-title" style="margin:0;">
              {cvProto?.loso_active
                ? `Rincian LOSO (${cvProto.n_subjects} Subjek)`
                : `Rincian Cross-Validation (${cvProto?.n_folds || perSubject.length}-Fold OOF)`}
            </div>

            <div class="summary-pills">
              <div class="sp-box">
                <span class="label-xs">Akurasi Mean ± Std</span>
                <strong class="mono">{subjectSummary.mean_accuracy.toFixed(2)}% ± {subjectSummary.std_accuracy.toFixed(2)}%</strong>
              </div>
              <div class="sp-box">
                <span class="label-xs">Macro F1 Mean ± Std</span>
                <strong class="mono">{subjectSummary.mean_f1_macro.toFixed(2)}% ± {subjectSummary.std_f1_macro.toFixed(2)}%</strong>
              </div>
              <div class="sp-box">
                <span class="label-xs">Rentang Min–Max</span>
                <strong class="mono">{subjectSummary.min_accuracy.toFixed(2)}% – {subjectSummary.max_accuracy.toFixed(2)}%</strong>
              </div>
            </div>
          </div>

          <div class="subject-grid">
            <!-- Visual Bar Comparison -->
            <div class="meter-list">
              {#each perSubject as row}
                {@const barTone = row.accuracy >= 95 ? 'ok' : row.accuracy >= 85 ? 'accent' : 'warn'}
                <div>
                  <div class="meter-head">
                    <span style="display:inline-flex;align-items:center;gap:8px;">
                      <strong>{row.subject_id}</strong>
                      <span class="mono" style="font-size:11px;color:var(--ink-muted);">
                        {row.correct}/{row.n_samples} sampel
                      </span>
                    </span>
                    <span class="mono" style="font-size:12px;">
                      <strong>{row.accuracy.toFixed(2)}%</strong>
                      <span style="color:var(--ink-muted);"> · F1 {row.f1_macro.toFixed(2)}%</span>
                    </span>
                  </div>
                  <div class="meter-track">
                    <div class="meter-fill {barTone}" style="width:{Math.max(4, Math.min(100, row.accuracy))}%"></div>
                  </div>
                </div>
              {/each}
            </div>

            <!-- Compact Tabular Breakdown -->
            <div class="table-scroll table-frame">
              <table class="ledger-table f1-table">
                <thead>
                  <tr>
                    <th>{cvProto?.loso_active ? 'Subjek' : 'Fold'}</th>
                    <th>Sampel</th>
                    <th>Ensemble</th>
                    <th>Macro F1</th>
                    <th>RF / SVM / KNN</th>
                  </tr>
                </thead>
                <tbody>
                  {#each perSubject as row}
                    <tr>
                      <td><strong>{row.subject_id}</strong></td>
                      <td class="mono">{row.n_samples}</td>
                      <td class="mono" style="font-weight:700;color:var(--ok);">{row.accuracy.toFixed(2)}%</td>
                      <td class="mono">{row.f1_macro.toFixed(2)}%</td>
                      <td class="mono" style="font-size:11px;color:var(--ink-muted);">
                        {row.model_accuracies?.RF?.toFixed(2)}% / {row.model_accuracies?.SVM?.toFixed(2)}% / {row.model_accuracies?.KNN?.toFixed(2)}%
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          </div>
        </ObsidianCard>
      </section>
    {/if}

    <!-- Compact 6-Step Horizontal Pipeline Strip -->
    <section class="rail-band">
      <div class="band-head">Alur Pipeline</div>
      <div class="arch-strip">
        {#each PIPELINE as step}
          <div class="arch-step">
            <span class="arch-idx">{step.idx}</span>
            <div class="arch-title">{step.title}</div>
            <div class="arch-desc">{step.desc}</div>
          </div>
        {/each}
      </div>
    </section>

    <!-- Benchmark & Dataset Distribution -->
    <section class="eval-split rail-band">
      <div use:reveal={{ delay: 40 }}>
        <ObsidianCard mode="static" padding="24px">
          <div class="pane-title">
            Perbandingan 4 Algoritma ({cvProto?.short_badge || 'OOF CV'})
          </div>
          <div class="table-scroll table-frame" style="margin-bottom:22px;">
            <table class="ledger-table">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Algoritma</th>
                  <th>Mean ± Std</th>
                  <th>OOF Akurasi</th>
                  <th>Precision / Recall</th>
                  <th>Macro F1</th>
                  <th>Benar</th>
                </tr>
              </thead>
              <tbody>
                {#each rankedKeys as k, idx}
                  {@const m = models[k]}
                  {@const acc = m.oof_accuracy ?? m.test_accuracy}
                  <tr>
                    <td>
                      <span class="rank-badge" class:first={idx === 0}>#{idx + 1}</span>
                    </td>
                    <td>
                      <strong>{m.name}</strong>
                      <div style="font-size:11px;color:var(--ink-muted);">{m.label}</div>
                    </td>
                    <td class="mono">{m.cv_accuracy.toFixed(2)}% <span style="color:var(--ink-muted);">±{m.cv_std.toFixed(2)}</span></td>
                    <td class="mono" style="font-weight:700;color:{idx === 0 ? 'var(--accent-text)' : 'var(--ink)'};">{acc.toFixed(2)}%</td>
                    <td class="mono" style="font-size:11.5px;color:var(--ink-secondary);">{m.macro_precision.toFixed(2)}% / {m.macro_recall.toFixed(2)}%</td>
                    <td class="mono">{m.macro_f1.toFixed(2)}%</td>
                    <td class="mono">{m.oof_correct ?? m.correct}/{m.oof_total ?? m.total_test}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
          <div class="meter-list">
            {#each rankedKeys as k, idx}
              {@const m = models[k]}
              {@const acc = m.oof_accuracy ?? m.test_accuracy}
              <div>
                <div class="meter-head">
                  <span style="display:inline-flex;align-items:center;gap:8px;">
                    <span class="rank-badge" class:first={idx === 0}>#{idx + 1}</span>
                    <strong>{m.name}</strong>
                  </span>
                  <span class="mono">{acc.toFixed(2)}% · F1 {m.macro_f1.toFixed(2)}%</span>
                </div>
                <div class="meter-track">
                  <div class="meter-fill {idx === 0 ? 'accent' : 'ok'}" style="width:{acc}%"></div>
                </div>
              </div>
            {/each}
          </div>
        </ObsidianCard>
      </div>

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
    <section class="rail-band" use:reveal={{ delay: 40 }}>
      <ObsidianCard mode="static" padding="24px">
        <div class="cm-top">
          <div>
            <span class="pane-title" style="margin:0;">Confusion Matrix Out-of-Fold 11×11 &amp; Metrik Per Huruf</span>
            {#if activeStability}
              <div style="display:flex;gap:8px;margin-top:6px;flex-wrap:wrap;">
                <span class="tag tag-ok tabular">Optimal ≥90%: {activeStability.optimal.count} kelas ({activeStability.optimal.pct}%)</span>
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
                {k === 'RF' ? 'Random Forest' : k}
              </button>
            {/each}
          </div>
        </div>

        <div class="cm-split">
          <div>
            <div style="font-size:12px;color:var(--ink-muted);margin-bottom:10px;">
              Baris = Asli · Kolom = Prediksi
            </div>
            <div class="cm-grid">
              <div class="cm-hdr">A\P</div>
              {#each classes as c}
                <div class="cm-hdr">{c}</div>
              {/each}

              {#each cm as row, rIdx}
                <div class="cm-hdr">{classes[rIdx]}</div>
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

            <div class="cm-inspector">
              {#if !inspected}
                <span>Pilih sel matriks untuk rincian.</span>
              {:else if inspected.r === inspected.c}
                <span>
                  <strong>Huruf {inspected.trueLbl}:</strong> {inspected.val} dari {inspected.rowSum} sampel OOF ditebak tepat ({Math.round((inspected.val / inspected.rowSum) * 100)}%).
                </span>
              {:else if inspected.val > 0}
                <span>
                  <strong>Tertukar:</strong> {inspected.val} sampel asli huruf <strong>{inspected.trueLbl}</strong> terbaca sebagai <strong>{inspected.predLbl}</strong>.
                </span>
                <button
                  class="btn btn-sm"
                  onclick={() => app.navigate('academy', { mode: 'practice', letter: inspected.trueLbl })}
                >
                  Bandingkan {inspected.trueLbl} di Akademi →
                </button>
              {:else}
                <span>Tidak ada kekeliruan antara huruf asli <strong>{inspected.trueLbl}</strong> dan prediksi <strong>{inspected.predLbl}</strong>.</span>
              {/if}
            </div>
          </div>

          <div>
            <div class="label-xs" style="margin-bottom:10px;">Per-Class F1 / Precision / Recall ({cmModel})</div>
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

    <!-- Collapsible Risk & System Limitations Accordion (Closed by Default) -->
    <section class="rail-band">
      <div class="risk-accordion">
        <button
          type="button"
          class="risk-acc-toggle"
          onclick={() => (risksOpen = !risksOpen)}
          aria-expanded={risksOpen}
        >
          <span class="risk-acc-title">Catatan Risiko &amp; Batasan Sistem ({ev.risks.length})</span>
          <span class="mono risk-acc-state">{risksOpen ? 'Sembunyikan −' : 'Tampilkan +'}</span>
        </button>

        {#if risksOpen}
          <div class="risk-acc-body" transition:slide={{ duration: 180 }}>
            {#each ev.risks as r}
              <div class="risk-row">
                <div class="risk-row-head">
                  <span class="mono risk-id">{r.id}</span>
                  <strong class="risk-name">{r.title}</strong>
                  <span class="tag {r.severity === 'Tinggi' ? 'tag-err' : 'tag-warn'}">{r.severity}</span>
                </div>
                <p class="risk-line">{CONCISE_RISKS[r.id] || r.mitigation}</p>
              </div>
            {/each}
          </div>
        {/if}
      </div>
    </section>
  {/if}

  {#if team}
    <footer class="colophon">
      <div>
        <div class="label-xs">{team.course}</div>
        <div style="font-size:13px;color:var(--ink-secondary);margin-top:3px;">{team.institution}</div>
      </div>
      <div class="members">
        {#each team.members as m}
          <span class="member-chip">{m}</span>
        {/each}
      </div>
    </footer>
  {/if}
</div>

<style>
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

  .proto-strip.loso {
    border-color: var(--ok-border);
  }

  .proto-strip-text {
    font-size: 13px;
    font-weight: 500;
    color: var(--ink-secondary);
  }

  .proto-meta {
    font-size: 11.5px;
    color: var(--ink-muted);
    white-space: nowrap;
  }

  .loso-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 16px;
    margin-bottom: 20px;
  }

  .summary-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .sp-box {
    padding: 9px 13px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .sp-box strong {
    font-size: 13.5px;
    color: var(--ink);
  }

  .subject-grid {
    display: grid;
    grid-template-columns: 1fr 1.15fr;
    gap: 24px;
    align-items: start;
  }

  .band-head {
    padding: 4px 0 14px 0;
    font-family: var(--font-display);
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--ink);
  }

  .arch-strip {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 10px;
  }

  .arch-step {
    padding: 12px 14px;
    border-radius: 12px;
    background: var(--bg-surface);
    border: 1px solid var(--line);
  }

  .arch-idx {
    font-family: var(--font-mono);
    font-size: 10.5px;
    color: var(--accent-text);
  }

  .arch-title {
    font-family: var(--font-display);
    font-size: 13px;
    font-weight: 700;
    letter-spacing: -0.015em;
    margin: 4px 0 2px 0;
    color: var(--ink);
  }

  .arch-desc {
    font-size: 11.5px;
    color: var(--ink-muted);
    line-height: 1.4;
  }

  .eval-split {
    display: grid;
    grid-template-columns: 1.28fr 0.72fr;
    gap: 20px;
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

  .cm-grid {
    display: grid;
    grid-template-columns: 28px repeat(11, minmax(0, 1fr));
    gap: 2.5px;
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

  .risk-accordion {
    background: var(--bg-surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-card);
    overflow: hidden;
  }

  .risk-acc-toggle {
    width: 100%;
    padding: 15px 20px;
    border: none;
    background: transparent;
    color: var(--ink);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    cursor: pointer;
    text-align: left;
    transition: background var(--t-fast) var(--ease);
  }

  .risk-acc-toggle:hover {
    background: var(--ghost-hover);
  }

  .risk-acc-title {
    font-family: var(--font-display);
    font-size: 14.5px;
    font-weight: 700;
    letter-spacing: -0.015em;
  }

  .risk-acc-state {
    font-size: 12px;
    color: var(--ink-muted);
    flex-shrink: 0;
  }

  .risk-acc-body {
    border-top: 1px solid var(--line-subtle);
    display: flex;
    flex-direction: column;
  }

  .risk-row {
    padding: 12px 20px;
    border-bottom: 1px solid var(--line-subtle);
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .risk-row:last-child {
    border-bottom: none;
  }

  .risk-row-head {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .risk-id {
    font-size: 11px;
    font-weight: 600;
    color: var(--accent-text);
  }

  .risk-name {
    font-family: var(--font-display);
    font-size: 13.5px;
    font-weight: 700;
    color: var(--ink);
  }

  .risk-line {
    font-size: 12.5px;
    color: var(--ink-secondary);
    line-height: 1.45;
  }

  .colophon {
    max-width: var(--container-max);
    margin: 12px auto 0 auto;
    padding: 22px 24px 36px 24px;
    border-top: 1px solid var(--line-subtle);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 16px;
  }

  .members {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .member-chip {
    padding: 5px 12px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-surface);
    font-size: 12px;
    color: var(--ink-secondary);
  }

  @media (max-width: 1080px) {
    .eval-split, .cm-split, .subject-grid { grid-template-columns: 1fr; }
    .arch-strip { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  }

  @media (max-width: 720px) {
    .colophon { padding-left: 16px; padding-right: 16px; }
    .arch-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
</style>
