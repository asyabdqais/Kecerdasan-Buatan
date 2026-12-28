<script>
  import { fade } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import { apiPredictBatch, apiTestSample, downloadCsv } from '../lib/api.js';
  import { detectImageFile } from '../lib/mediapipe.js';
  import Icon from '../components/Icon.svelte';
  import PageHeader from '../components/PageHeader.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import GlareHover from '../components/GlareHover.svelte';
  import ClickSpark from '../components/ClickSpark.svelte';
  import CountUp from '../components/CountUp.svelte';
  import { reveal } from '../lib/reveal.js';

  let dragging = $state(false);
  let busy = $state(false);
  let statusText = $state('');
  let summary = $state(null);
  let rows = $state([]);
  let activeFilter = $state('all');
  let fileInputEl = $state(null);

  const classes = $derived(app.bootstrap?.classes || []);
  const matchCount = $derived(rows.filter((r) => r.is_match === true).length);
  const missCount = $derived(rows.filter((r) => r.is_match === false).length);
  const flagCount = $derived(rows.filter((r) => !r.hand_valid || r.ood_status !== 'IN_DISTRIBUTION').length);

  const filteredRows = $derived(
    rows.filter((r) => {
      if (activeFilter === 'match') return r.is_match === true;
      if (activeFilter === 'miss') return r.is_match === false;
      if (activeFilter === 'flag') return !r.hand_valid || r.ood_status !== 'IN_DISTRIBUTION';
      return true;
    })
  );

  async function runFiles(fileList) {
    const files = Array.from(fileList || []);
    if (files.length === 0) return;
    busy = true;
    statusText = `Mengekstrak landmark dari ${files.length} foto...`;
    try {
      const items = [];
      for (const file of files) {
        const det = await detectImageFile(file);
        if (det.features) {
          const first = file.name.trim()[0]?.toUpperCase();
          const expected = classes.includes(first) && /^([A-L])([_\-\s.]|\d)/i.test(file.name) ? first : null;
          items.push({
            filename: file.name,
            features: det.features,
            detected_hands: det.hands,
            expected_label: expected,
          });
        }
      }
      if (items.length === 0) {
        statusText = '0 tangan terdeteksi';
        app.notify('Tidak ada tangan terdeteksi pada berkas yang diunggah.');
        return;
      }
      await submitBatch(items);
    } catch (err) {
      console.error(err);
      statusText = 'Gagal memproses berkas';
      app.notify('Gagal menjalankan pengujian massal.');
    } finally {
      busy = false;
    }
  }

  async function runSimulation() {
    if (classes.length === 0) return;
    busy = true;
    statusText = 'Mengambil 12 sampel nyata dari Holdout Test Set...';
    try {
      const items = [];
      for (let i = 0; i < 12; i++) {
        const lbl = classes[i % classes.length];
        const resp = await apiTestSample(app.activeModel, lbl);
        items.push({
          filename: `${resp.sample.true_label}_holdout_${resp.sample.sample_index}.csv`,
          features: resp.sample.features,
          detected_hands: resp.sample.detected_hands,
          expected_label: resp.sample.true_label,
        });
      }
      await submitBatch(items);
      app.notify('12 sampel uji massal selesai dinilai.');
    } catch (err) {
      console.error(err);
      app.notify('Gagal menjalankan simulasi batch.');
    } finally {
      busy = false;
    }
  }

  async function submitBatch(items) {
    const data = await apiPredictBatch(items, app.activeModel);
    rows = data.results;
    summary = data.summary;
    activeFilter = 'all';
    statusText = `Selesai · ${data.summary.total} sampel (${app.activeModel})`;
  }

  function exportCsv() {
    if (rows.length === 0) return;
    const hdr = ['File', 'Label_Asli', 'Prediksi', 'Keyakinan', 'KNN', 'SVM', 'Tangan', 'Valid_Tangan', 'OOD', 'Cocok'];
    const lines = rows.map((r) =>
      [
        r.filename, r.expected_label || '', r.prediction, r.confidence, r.knn, r.svm,
        `${r.detected_hands}/${r.expected_hands}`, r.hand_valid, r.ood_status, r.is_match ?? '',
      ].join(',')
    );
    downloadCsv('isyarat_batch_report.csv', [hdr.join(','), ...lines].join('\n'));
  }
</script>

<div>
  <PageHeader
    title="Uji Massal"
    subtitle="Evaluasi banyak foto sekaligus dan ekspor CSV."
    background="dotgrid"
    titleEffect="decrypted"
  >
    {#snippet actions()}
      <ClickSpark sparkColor="#F59E0B" sparkRadius={18}>
        <button class="btn btn-ink btn-sm" disabled={busy} onclick={runSimulation}>
          <span>{busy ? 'Memproses...' : 'Simulasikan 12 Sampel'}</span>
        </button>
      </ClickSpark>
      <button class="btn btn-sm" disabled={rows.length === 0} onclick={exportCsv}>
        <Icon name="download" size={13} />
        <span>Ekspor CSV</span>
      </button>
    {/snippet}
  </PageHeader>

  <input
    bind:this={fileInputEl}
    type="file"
    accept="image/*"
    multiple
    hidden
    onchange={(e) => { const f = e.target.files; runFiles(f); e.target.value = ''; }}
  />

  <!-- Dropzone with Signature Prism Border strictly on Hover / Drag-Over -->
  <section class="upload-band rail-band">
    <div class="dropzone-shell" class:prism-active={dragging}>
      <div
        class="dropzone"
        class:dragover={dragging}
        role="button"
        tabindex="0"
        onclick={() => fileInputEl?.click()}
        onkeydown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInputEl?.click(); } }}
        ondragover={(e) => { e.preventDefault(); dragging = true; }}
        ondragleave={() => (dragging = false)}
        ondrop={(e) => { e.preventDefault(); dragging = false; runFiles(e.dataTransfer.files); }}
      >
        <div class="dz-icon"><Icon name="upload" size={20} /></div>
        <div class="dz-title">Tarik foto ke sini atau klik</div>
        <div class="dz-sub">
          Format nama: <code>A_nama.jpg</code> · maks. 100 foto
        </div>
      </div>
    </div>
  </section>

  {#if summary}
    <section class="kpi-strip rail-band" in:fade={{ duration: 180 }}>
      <GlareHover padding="20px 22px">
        <div class="label-xs">Total Diuji</div>
        <div class="kpi-num tabular"><CountUp to={summary.total} decimals={0} delay={60} /></div>
        <div class="kpi-sub">Sampel diproses</div>
      </GlareHover>
      <GlareHover glareColor="rgba(16, 185, 129, 0.16)" padding="20px 22px">
        <div class="label-xs">Akurasi Kunci</div>
        <div class="kpi-num tabular" style="color:var(--ok);">
          {#if summary.batch_accuracy !== null}
            <CountUp to={summary.batch_accuracy} decimals={1} suffix="%" delay={120} />
          {:else}
            —
          {/if}
        </div>
        <div class="kpi-sub">{summary.labeled_total ? `${summary.labeled_correct}/${summary.labeled_total} cocok kunci` : 'Tanpa label kunci'}</div>
      </GlareHover>
      <GlareHover padding="20px 22px">
        <div class="label-xs">Konsensus 2/2</div>
        <div class="kpi-num tabular"><CountUp to={summary.unanimous} decimals={0} delay={180} />/{summary.total}</div>
        <div class="kpi-sub">KNN &amp; SVM sepakat</div>
      </GlareHover>
      <GlareHover padding="20px 22px">
        <div class="label-xs">Validasi Tangan</div>
        <div class="kpi-num tabular"><CountUp to={summary.valid_hands} decimals={0} delay={240} />/{summary.total}</div>
        <div class="kpi-sub">Sesuai aturan 1/2 tangan</div>
      </GlareHover>
    </section>
  {/if}

  <section class="table-band rail-band" use:reveal={{ delay: 60 }}>
    <ObsidianCard mode="static" padding="0" className="table-card-overflow">
      <div class="table-head">
        <div style="display:flex;align-items:center;gap:18px;flex-wrap:wrap;">
          <span style="font-size:15px;font-weight:600;letter-spacing:-0.015em;">Rincian Prediksi</span>
          {#if rows.length > 0}
            <div class="tabs">
              <button class="tab-btn" class:active={activeFilter === 'all'} onclick={() => (activeFilter = 'all')}>Semua ({rows.length})</button>
              <button class="tab-btn" class:active={activeFilter === 'match'} onclick={() => (activeFilter = 'match')}>Benar ({matchCount})</button>
              <button class="tab-btn" class:active={activeFilter === 'miss'} onclick={() => (activeFilter = 'miss')}>Meleset ({missCount})</button>
              <button class="tab-btn" class:active={activeFilter === 'flag'} onclick={() => (activeFilter = 'flag')}>Perlu Cek ({flagCount})</button>
            </div>
          {/if}
        </div>
        {#if statusText}
          <span class="mono" style="font-size:11.5px;color:var(--ink-muted);">{statusText}</span>
        {/if}
      </div>

      <!-- Desktop Table View (>= 720px) -->
      <div class="table-scroll desktop-batch-table">
        <table class="ledger-table">
          <thead>
            <tr>
              <th>Berkas / Sampel</th>
              <th>Asli</th>
              <th>Prediksi</th>
              <th>Keyakinan</th>
              <th>KNN / SVM</th>
              <th>Tangan</th>
              <th>OOD Guard</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {#if filteredRows.length === 0}
              <tr>
                <td colspan="8" class="batch-empty-cell">
                  {rows.length === 0 ? 'Belum ada berkas.' : 'Tidak ada sampel pada filter ini.'}
                </td>
              </tr>
            {:else}
              {#each filteredRows as r}
                {@const oodCls = r.ood_status === 'IN_DISTRIBUTION' ? 'tag-ok' : r.ood_status === 'BORDERLINE' ? 'tag-warn' : 'tag-err'}
                <tr>
                  <td class="mono">{r.filename}</td>
                  <td class="mono"><strong>{r.expected_label || '—'}</strong></td>
                  <td style="font-family:var(--font-display);font-size:18px;font-weight:700;color:var(--accent-text);">{r.prediction}</td>
                  <td class="mono">{r.confidence.toFixed(1)}%</td>
                  <td class="mono">{r.knn} / {r.svm}</td>
                  <td class="mono">
                    <span class="tag {r.hand_valid ? 'tag-ok' : 'tag-warn'}">{r.detected_hands}/{r.expected_hands}</span>
                  </td>
                  <td><span class="tag {oodCls}">{r.ood_status}</span></td>
                  <td>
                    {#if r.is_match === true}
                      <span class="tag tag-ok">Benar</span>
                    {:else if r.is_match === false}
                      <span class="tag tag-err">Meleset</span>
                    {:else}
                      <span class="tag">Tanpa Label</span>
                    {/if}
                  </td>
                </tr>
              {/each}
            {/if}
          </tbody>
        </table>
      </div>

      <!-- Mobile Stacked Result Cards (< 720px) -->
      <div class="mobile-batch-cards">
        {#if filteredRows.length === 0}
          <div class="batch-empty-cell">
            {rows.length === 0 ? 'Belum ada berkas.' : 'Tidak ada sampel pada filter ini.'}
          </div>
        {:else}
          {#each filteredRows as r}
            {@const oodCls = r.ood_status === 'IN_DISTRIBUTION' ? 'tag-ok' : r.ood_status === 'BORDERLINE' ? 'tag-warn' : 'tag-err'}
            <div class="mb-card">
              <div class="mb-card-top">
                <div style="display:flex;align-items:center;gap:10px;min-width:0;">
                  <span class="mb-pred">{r.prediction}</span>
                  <div style="min-width:0;">
                    <div class="mb-file mono">{r.filename}</div>
                    <div class="mb-meta mono">
                      Asli: <strong>{r.expected_label || '—'}</strong> · {r.confidence.toFixed(1)}% · KNN {r.knn} / SVM {r.svm}
                    </div>
                  </div>
                </div>
                {#if r.is_match === true}
                  <span class="tag tag-ok">Benar</span>
                {:else if r.is_match === false}
                  <span class="tag tag-err">Meleset</span>
                {:else}
                  <span class="tag">Tanpa Label</span>
                {/if}
              </div>
              <div class="mb-card-foot">
                <span class="tag {r.hand_valid ? 'tag-ok' : 'tag-warn'} mono">{r.detected_hands}/{r.expected_hands}T</span>
                <span class="tag {oodCls}">{r.ood_status}</span>
              </div>
            </div>
          {/each}
        {/if}
      </div>
    </ObsidianCard>
  </section>
</div>

<style>
  .upload-band {
    margin-bottom: 20px;
  }

  .dropzone-shell {
    padding: 1.5px;
    border-radius: calc(var(--radius-card) + 1.5px);
    background: transparent;
    transition: background 220ms var(--ease), box-shadow 220ms var(--ease);
  }

  .dropzone-shell:hover,
  .dropzone-shell.prism-active {
    background: linear-gradient(
      var(--prism-angle, 90deg),
      #4F46E5 0%,
      #9333EA 26%,
      #F59E0B 52%,
      #38BDF8 78%,
      #4F46E5 100%
    );
    background-size: 220% 220%;
    animation: global-prism-spin 6s linear infinite;
    box-shadow: 0 20px 44px -18px rgba(0, 0, 0, 0.85);
  }

  .dropzone {
    border: 1px dashed rgba(255, 255, 255, 0.14);
    border-radius: var(--radius-card);
    background: var(--bg-surface);
    padding: 38px 24px;
    text-align: center;
    cursor: pointer;
    box-shadow: var(--shadow-card);
    transition: border-color var(--t-fast) var(--ease), background var(--t-fast) var(--ease);
  }

  :global([data-theme="light"]) .dropzone {
    border-color: rgba(9, 9, 11, 0.18);
  }

  .dropzone-shell:hover .dropzone,
  .dropzone-shell.prism-active .dropzone {
    border-color: transparent;
    background: var(--bg-nested);
  }

  .dz-icon {
    width: 44px;
    height: 44px;
    border-radius: var(--radius-pill);
    background: var(--bg-nested);
    border: 1px solid var(--line);
    display: inline-grid;
    place-items: center;
    margin-bottom: 12px;
    color: var(--ink);
  }

  .dz-title {
    font-family: var(--font-display);
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.02em;
    margin-bottom: 6px;
    color: var(--ink);
  }

  .dz-sub {
    font-size: 13px;
    color: var(--ink-secondary);
    max-width: 520px;
    margin: 0 auto;
  }

  .table-band {
    padding-bottom: 36px;
  }

  :global(.table-card-overflow) {
    overflow: hidden;
  }

  .table-head {
    padding: 18px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    border-bottom: 1px solid var(--line-subtle);
  }

  .batch-empty-cell {
    text-align: center;
    padding: 32px 24px !important;
    font-size: 13px;
    color: var(--ink-muted);
  }

  .mobile-batch-cards {
    display: none;
  }

  .mb-card {
    padding: 14px 16px;
    border-bottom: 1px solid var(--line-subtle);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .mb-card:last-child { border-bottom: none; }

  .mb-card-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }

  .mb-pred {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: var(--bg-nested);
    border: 1px solid var(--line);
    display: grid;
    place-items: center;
    flex-shrink: 0;
    font-family: var(--font-display);
    font-size: 20px;
    font-weight: 800;
    color: var(--accent-text);
  }

  .mb-file {
    font-size: 12px;
    color: var(--ink);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .mb-meta {
    font-size: 11px;
    color: var(--ink-muted);
    margin-top: 2px;
  }

  .mb-card-foot {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }

  @media (prefers-reduced-motion: reduce) {
    .dropzone-shell:hover,
    .dropzone-shell.prism-active {
      animation: none;
    }
  }

  @media (max-width: 720px) {
    .dropzone {
      padding: 28px 16px;
    }
    .table-head {
      padding: 16px;
    }
    .desktop-batch-table {
      display: none;
    }
    .mobile-batch-cards {
      display: block;
    }
    .kpi-strip {
      grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
      gap: 10px;
    }
  }
</style>
