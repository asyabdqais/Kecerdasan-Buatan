<script>
  import { slide } from 'svelte/transition';
  import { app } from '../lib/store.svelte.js';
  import PageHeader from '../components/PageHeader.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import Magnet from '../components/Magnet.svelte';
  import ClickSpark from '../components/ClickSpark.svelte';
  import DecryptedText from '../components/DecryptedText.svelte';
  import Icon from '../components/Icon.svelte';
  import { reveal } from '../lib/reveal.js';

  const apiOrigin = typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:8000';

  const ENDPOINTS = [
    {
      id: 'ep-health',
      group: 'System',
      method: 'GET',
      path: '/api/health',
      summary: 'Status AI Engine, jumlah sampel, dan protokol CV aktif.',
      tryPath: '/api/health',
      curl: `curl -X GET ${apiOrigin}/api/health`,
      sampleResponse: `{
  "status": "online",
  "boot_seconds": 0.48,
  "samples": 554,
  "classes": ["A", "B", "C", "D", "E", "F", "G", "H", "I", "K", "L"],
  "models": ["SVM", "KNN"],
  "cv_protocols": ["LOSO", "5-Fold"],
  "loso_active": false,
  "kfold_active": true
}`,
    },
    {
      id: 'ep-bootstrap',
      group: 'Analytics',
      method: 'GET',
      path: '/api/bootstrap',
      summary: 'Data lengkap evaluasi CV, PCA 2D, panduan, dan kamus.',
      tryPath: '/api/bootstrap',
      curl: `curl -X GET ${apiOrigin}/api/bootstrap`,
      sampleResponse: `{
  "cv_protocol": {
    "protocol": "StratifiedKFold-5",
    "loso_active": false,
    "kfold_active": true,
    "oof_correct": 534,
    "oof_total": 554,
    "zero_leakage": true
  },
  "evaluation": {
    "primary_model": "SVM",
    "models": {
      "SVM": { "oof_accuracy": 96.39, "macro_f1": 95.09 },
      "KNN": { "oof_accuracy": 95.67, "macro_f1": 94.20 }
    },
    "cv_protocols": { "kfold5": { "active": true }, "loso": { "active": false } }
  }
}`,
    },
    {
      id: 'ep-test-sample',
      group: 'Demo Simulator',
      method: 'GET',
      path: '/api/test-sample',
      summary: 'Ambil 1 sampel acak dataset beserta hasil inferensi lengkap.',
      params: [
        { name: 'label', type: 'string?', desc: 'Filter huruf target A–L (opsional)' },
        { name: 'active_model', type: 'string', desc: 'SVM | KNN (default: SVM)' },
        { name: 'target_label', type: 'string?', desc: 'Huruf target untuk coaching XAI latihan/kuis' },
      ],
      tryPath: '/api/test-sample?label=K&active_model=SVM',
      curl: `curl -X GET "${apiOrigin}/api/test-sample?label=K&active_model=SVM"`,
      sampleResponse: `{
  "sample": { "sample_index": 412, "true_label": "K", "detected_hands": 2 },
  "result": {
    "prediction": "K",
    "confidence": 87.18,
    "margin": 0.8373,
    "is_ambiguous": false,
    "inference_ms": 18.4,
    "ood_detail": { "is_ood": false, "reason_code": "ok", "distance_ratio": 0.42 }
  }
}`,
    },
    {
      id: 'ep-guides',
      group: 'Academy',
      method: 'GET',
      path: '/api/guides',
      summary: 'Katalog 11 huruf BISINDO lengkap dengan medoid dan Ghost Pose.',
      tryPath: '/api/guides',
      curl: `curl -X GET ${apiOrigin}/api/guides`,
      sampleResponse: `{
  "guides": [
    {
      "label": "A",
      "hands": 2,
      "tip": "Pertemukan ujung telunjuk kanan dan kiri...",
      "key_fingers": ["Telunjuk", "Ibu Jari", "Jari Tengah"],
      "confused_with": [],
      "perfect_oof": true,
      "ghost_landmarks": {
        "hands": 2,
        "hand1": [{ "x": 0.0, "y": 0.0, "z": 0.0 }, "...21 pts..."],
        "hand2": [{ "x": 0.0, "y": 0.0, "z": 0.0 }, "...21 pts..."],
        "wrist_diff": { "dx": 0.84, "dy": -0.03 }
      }
    }
  ]
}`,
    },
    {
      id: 'ep-predict',
      group: 'Inference',
      method: 'POST',
      path: '/api/predict',
      summary: 'Inferensi real-time KNN & SVM Linear, XAI jari, OOD, dan PCA 2D.',
      params: [
        { name: 'features', type: 'float[128]', desc: 'Vektor 128 fitur landmark tangan ternormalisasi' },
        { name: 'active_model', type: 'string', desc: 'SVM | KNN (default: SVM)' },
        { name: 'detected_hands', type: 'int (0..2)', desc: 'Jumlah tangan terdeteksi MediaPipe' },
        { name: 'target_label', type: 'string?', desc: 'Opsional — aktifkan coaching XAI terhadap huruf target' },
      ],
      curl: `curl -X POST ${apiOrigin}/api/predict \\
  -H "Content-Type: application/json" \\
  -d '{
    "features": [0.0, 0.0, 0.0, "...128 floats..."],
    "active_model": "SVM",
    "detected_hands": 2,
    "target_label": "K"
  }'`,
      sampleResponse: `{
  "prediction": "K",
  "confidence": 91.3,
  "margin": 0.812,
  "is_ambiguous": false,
  "inference_ms": 4.2,
  "top3": [
    { "label": "K", "probability": 0.913 },
    { "label": "F", "probability": 0.062 },
    { "label": "B", "probability": 0.015 }
  ],
  "consensus": {
    "unanimous": true,
    "svm": { "label": "K", "confidence": 91.3 },
    "knn": { "label": "K", "confidence": 85.1 }
  },
  "ood_detail": {
    "is_ood": false,
    "reason_code": "ok",
    "distance_ratio": 0.64,
    "expected_hands": 2,
    "detected_hands": 2,
    "message_id": "Pose valid dalam klaster huruf K (0.64× batas P95)"
  },
  "xai": {
    "fingers": [
      { "group": "ibu_jari", "score": 84.2, "status": "optimal", "landmarks": [1,2,3,4], "tip": "..." }
    ]
  },
  "pca_point": { "x": -5.4731, "y": -2.7954 }
}`,
    },
    {
      id: 'ep-batch',
      group: 'Inference',
      method: 'POST',
      path: '/api/predict-batch',
      summary: 'Klasifikasi massal 1–100 sampel sekaligus dengan ringkasan akurasi.',
      params: [
        { name: 'items', type: 'BatchItem[1..100]', desc: 'Daftar { filename, features[128], detected_hands, expected_label }' },
        { name: 'active_model', type: 'string', desc: 'Model utama untuk inferensi massal' },
      ],
      curl: `curl -X POST ${apiOrigin}/api/predict-batch \\
  -H "Content-Type: application/json" \\
  -d '{
    "active_model": "SVM",
    "items": [{ "filename": "A_siswa.jpg", "features": [...], "expected_label": "A" }]
  }'`,
      sampleResponse: `{
  "summary": { "total": 12, "batch_accuracy": 91.67, "unanimous": 11, "anomalies": 0 },
  "results": [{
    "filename": "A_siswa.jpg",
    "prediction": "A",
    "is_match": true,
    "is_ambiguous": false,
    "ood_reason": "Pose valid dalam klaster huruf A (0.58× batas P95)",
    "inference_ms": 13.8
  }]
}`,
    },
  ];

  let activeToc = $state('ep-health');
  let copiedId = $state('');
  let epTab = $state({}); // { [epId]: 'curl' | 'response' }
  let epExpanded = $state({}); // { [epId]: boolean }

  function getEpTab(id) {
    return epTab[id] || 'curl';
  }

  function setEpTab(id, tab) {
    epTab = { ...epTab, [id]: tab };
    epExpanded = { ...epExpanded, [id]: true };
  }

  function toggleEpCode(id) {
    epExpanded = { ...epExpanded, [id]: !epExpanded[id] };
  }

  // Live Try-It Playground state
  let tryPath = $state('/api/test-sample?label=A&active_model=SVM');
  let tryLoading = $state(false);
  let tryStatus = $state(null);
  let tryLatency = $state(null);
  let tryOutput = $state('');

  function scrollToEndpoint(id) {
    activeToc = id;
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  async function copyCode(id, text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_) {}
    copiedId = id;
    app.notify('Snippet disalin ke clipboard.');
    window.setTimeout(() => {
      if (copiedId === id) copiedId = '';
    }, 1600);
  }

  async function runTryIt(e) {
    e?.preventDefault();
    const cleaned = tryPath.trim().startsWith('/') ? tryPath.trim() : `/${tryPath.trim()}`;
    tryLoading = true;
    const t0 = performance.now();
    try {
      const res = await fetch(cleaned);
      tryStatus = res.status;
      const json = await res.json();
      tryLatency = Math.round(performance.now() - t0);
      // Trim huge landmark arrays cleanly so JSON output stays readable
      const compact = JSON.stringify(
        json,
        (key, val) => {
          if ((key === 'features' || key === 'medoid_features' || key === 'centroid_features') && Array.isArray(val) && val.length > 8) {
            return [...val.slice(0, 4), `...(${val.length} dims)`];
          }
          if ((key === 'hand1' || key === 'hand2') && Array.isArray(val) && val.length > 4) {
            return [...val.slice(0, 2), `...(${val.length} landmarks)`];
          }
          if (key === 'points' && Array.isArray(val) && val.length > 5) {
            return [...val.slice(0, 3), `...(${val.length} points)`];
          }
          return val;
        },
        2
      );
      tryOutput = compact;
    } catch (err) {
      tryStatus = 'ERR';
      tryLatency = Math.round(performance.now() - t0);
      tryOutput = String(err);
    } finally {
      tryLoading = false;
    }
  }

  function loadQuickTry(path) {
    tryPath = path;
    runTryIt();
  }
</script>

<div>
  <PageHeader
    title="Dokumentasi API"
    subtitle="Referensi endpoint REST API Isyarat."
    background="dotgrid"
    titleEffect="decrypted"
  >
    {#snippet actions()}
      <a href="/docs" target="_blank" class="btn btn-sm">
        <span>Swagger UI (/docs)</span>
        <Icon name="arrow-up-right" size={13} />
      </a>
      <a href="/openapi.json" target="_blank" class="btn btn-ghost btn-sm">
        <span>openapi.json</span>
      </a>
    {/snippet}
  </PageHeader>

  <section class="docs-layout rail-band">
    <!-- Left: Sticky Slim TOC Sidebar -->
    <aside class="docs-toc" aria-label="Daftar Endpoint">
      <div class="toc-inner">
        <div class="label-xs toc-group-lbl" style="margin-bottom:10px;padding-left:10px;">Interactive Playground</div>
        <button
          type="button"
          class="toc-link"
          class:active={activeToc === 'try-it'}
          onclick={() => scrollToEndpoint('try-it')}
        >
          <span class="m-pill m-live">LIVE</span>
          <span>Try-It Console</span>
        </button>

        <div class="label-xs toc-group-lbl" style="margin:18px 0 10px 0;padding-left:10px;">REST Endpoints</div>
        {#each ENDPOINTS as ep}
          <button
            type="button"
            class="toc-link"
            class:active={activeToc === ep.id}
            onclick={() => scrollToEndpoint(ep.id)}
          >
            <span class="m-pill {ep.method === 'GET' ? 'm-get' : 'm-post'}">{ep.method}</span>
            <span class="mono" style="font-size:12px;">{ep.path.replace('/api', '')}</span>
          </button>
        {/each}
      </div>
    </aside>

    <!-- Right: Interactive Try-It Prism Bar + Structured Endpoint Cards -->
    <div class="docs-main">
      <!-- Focal Interactive Try-It Panel (Single Prism Element on Page) -->
      <div id="try-it" class="doc-anchor">
        <ObsidianCard mode="static" padding="24px">
          <div class="try-head">
            <div>
              <span class="label-xs">Live Endpoint Tester</span>
              <h2 class="try-title">Uji Langsung REST API</h2>
            </div>
            {#if tryStatus !== null}
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="tag {tryStatus === 200 ? 'tag-ok' : 'tag-err'} tabular">HTTP {tryStatus}</span>
                <span class="tag tabular">{tryLatency} ms</span>
              </div>
            {/if}
          </div>

          <form class="try-prism-shell" onsubmit={runTryIt}>
            <div class="try-prism-inner">
              <span class="m-pill m-get" style="flex-shrink:0;">GET</span>
              <input
                bind:value={tryPath}
                type="text"
                class="try-input mono"
                placeholder="/api/test-sample?label=A&active_model=SVM"
                aria-label="Endpoint path"
              />
              <Magnet padding={26} strength={6.5}>
                <button type="submit" class="try-submit" disabled={tryLoading}>
                  <span>{tryLoading ? 'Memuat...' : 'Kirim'}</span>
                  <span aria-hidden="true">→</span>
                </button>
              </Magnet>
            </div>
          </form>

          <div class="try-presets">
            <span class="label-xs">Coba cepat:</span>
            <button type="button" class="preset-btn mono" onclick={() => loadQuickTry('/api/health')}>/api/health</button>
            <button type="button" class="preset-btn mono" onclick={() => loadQuickTry('/api/test-sample?label=A&active_model=SVM')}>/api/test-sample?label=A</button>
            <button type="button" class="preset-btn mono" onclick={() => loadQuickTry('/api/guides')}>/api/guides</button>
          </div>

          {#if tryOutput}
            <div class="code-box" style="margin-top:16px;">
              <div class="code-bar">
                <span class="mono" style="font-size:11px;color:var(--ink-muted);">Response JSON</span>
                <button type="button" class="copy-btn" onclick={() => copyCode('try-out', tryOutput)}>
                  {copiedId === 'try-out' ? 'Copied ✓' : 'Copy'}
                </button>
              </div>
              <pre class="code-pre">{tryOutput}</pre>
            </div>
          {/if}
        </ObsidianCard>
      </div>

      <!-- Endpoint Reference Cards -->
      {#each ENDPOINTS as ep, idx}
        <div id={ep.id} class="doc-anchor" use:reveal={{ delay: (idx % 3) * 55 }}>
          <ObsidianCard mode="interactive" padding="24px">
            <div class="ep-head">
              <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                <span class="m-pill {ep.method === 'GET' ? 'm-get' : 'm-post'}">{ep.method}</span>
                <code class="ep-path"><DecryptedText text={ep.path} speed={22} animateOnHover={true} /></code>
              </div>
              <span class="tag">{ep.group}</span>
            </div>

            <p class="ep-desc">{ep.summary}</p>

            {#if ep.params}
              <div class="param-table">
                {#each ep.params as p}
                  <div class="param-row">
                    <span class="mono" style="color:var(--ink);font-weight:500;">{p.name}</span>
                    <span class="mono" style="color:var(--accent-text);font-size:11.5px;">{p.type}</span>
                    <span style="color:var(--ink-secondary);">{p.desc}</span>
                  </div>
                {/each}
              </div>
            {/if}

            {@const curTab = getEpTab(ep.id)}
            {@const isOpen = Boolean(epExpanded[ep.id])}
            {@const activeSnippet = curTab === 'curl' ? ep.curl : ep.sampleResponse}

            <div class="ep-code-shell">
              <div class="ep-code-head">
                <div class="ep-code-tabs" role="tablist" aria-label="Contoh payload">
                  <button
                    type="button"
                    class="ep-tab-btn mono"
                    class:active={isOpen && curTab === 'curl'}
                    onclick={() => setEpTab(ep.id, 'curl')}
                  >
                    cURL
                  </button>
                  <button
                    type="button"
                    class="ep-tab-btn mono"
                    class:active={isOpen && curTab === 'response'}
                    onclick={() => setEpTab(ep.id, 'response')}
                  >
                    Response 200
                  </button>
                </div>

                <div style="display:flex;align-items:center;gap:6px;">
                  {#if isOpen}
                    <ClickSpark sparkColor="#10B981" sparkRadius={14}>
                      <button
                        type="button"
                        class="copy-btn"
                        class:copied={copiedId === `${ep.id}-${curTab}`}
                        onclick={() => copyCode(`${ep.id}-${curTab}`, activeSnippet)}
                      >
                        {copiedId === `${ep.id}-${curTab}` ? 'Copied ✓' : 'Copy'}
                      </button>
                    </ClickSpark>
                  {/if}
                  {#if ep.tryPath}
                    <button
                      type="button"
                      class="copy-btn"
                      onclick={() => {
                        loadQuickTry(ep.tryPath);
                        scrollToEndpoint('try-it');
                      }}
                    >
                      Uji →
                    </button>
                  {/if}
                  <button type="button" class="copy-btn" onclick={() => toggleEpCode(ep.id)}>
                    {isOpen ? 'Tutup −' : 'Contoh +'}
                  </button>
                </div>
              </div>

              {#if isOpen}
                <pre class="code-pre" transition:slide={{ duration: 150 }}>{activeSnippet}</pre>
              {/if}
            </div>
          </ObsidianCard>
        </div>
      {/each}
    </div>
  </section>
</div>

<style>
  .docs-layout {
    display: grid;
    grid-template-columns: 236px minmax(0, 1fr);
    gap: 24px;
    align-items: start;
    padding-bottom: 48px;
  }

  .docs-toc {
    position: sticky;
    top: calc(var(--header-h) + 20px);
  }

  .toc-inner {
    padding: 16px 10px;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-card);
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .toc-link {
    display: flex;
    align-items: center;
    gap: 9px;
    width: 100%;
    padding: 8px 10px;
    border: 1px solid transparent;
    border-radius: 10px;
    background: transparent;
    color: var(--ink-secondary);
    font-size: 12.5px;
    text-align: left;
    cursor: pointer;
    transition: background var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
  }

  .toc-link:hover {
    background: var(--ghost-hover);
    color: var(--ink);
  }

  .toc-link.active {
    background: var(--bg-nested);
    border-color: var(--line);
    color: var(--ink);
    font-weight: 600;
  }

  .docs-main {
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-width: 0;
  }

  .doc-anchor {
    scroll-margin-top: calc(var(--header-h) + 20px);
  }

  /* Method Pills */
  .m-pill {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 44px;
    padding: 2px 8px;
    border-radius: var(--radius-pill);
    font-family: var(--font-mono);
    font-size: 10.5px;
    font-weight: 600;
    letter-spacing: 0.03em;
  }

  .m-get {
    background: var(--ok-bg);
    color: var(--ok);
    border: 1px solid var(--ok-border);
  }

  .m-post {
    background: var(--accent-soft);
    color: var(--accent-text);
    border: 1px solid var(--accent-border);
  }

  .m-live {
    background: rgba(56, 189, 248, 0.14);
    color: #38BDF8;
    border: 1px solid rgba(56, 189, 248, 0.28);
  }

  /* Try-It Prism Input Bar */
  .try-head {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    margin-bottom: 16px;
  }

  .try-title {
    font-family: var(--font-display);
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.025em;
    margin-top: 4px;
    color: var(--ink);
  }

  .try-prism-shell {
    padding: 1.5px;
    border-radius: var(--radius-pill);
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
  }

  .try-prism-inner {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 54px;
    padding: 5px 5px 5px 14px;
    border-radius: var(--radius-pill);
    background: var(--bg-input);
  }

  .try-input {
    flex: 1;
    min-width: 0;
    border: none;
    outline: none;
    background: transparent;
    color: var(--ink);
    font-size: 13px;
  }

  .try-input:focus-visible { box-shadow: none; }

  .try-submit {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    height: 44px;
    padding: 0 20px;
    border: none;
    border-radius: var(--radius-pill);
    background: var(--action-bg);
    color: var(--action-ink);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    flex-shrink: 0;
    transition: background var(--t-fast) var(--ease), transform 180ms var(--ease);
  }

  .try-submit:hover:not(:disabled) {
    background: var(--action-bg-hover);
    transform: scale(1.03);
  }

  .try-submit:active:not(:disabled) { transform: scale(0.97); }

  .try-presets {
    margin-top: 12px;
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
  }

  .preset-btn {
    padding: 4px 11px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-nested);
    color: var(--ink-secondary);
    font-size: 11.5px;
    cursor: pointer;
    transition: border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease);
  }

  .preset-btn:hover {
    border-color: var(--line-strong);
    color: var(--ink);
  }

  /* Endpoint Card */
  .ep-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 10px;
  }

  .ep-path {
    font-size: 14px;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 8px;
  }

  .ep-desc {
    font-size: 13.5px;
    color: var(--ink-secondary);
    line-height: 1.55;
    margin-bottom: 16px;
  }

  .param-table {
    margin-bottom: 16px;
    border: 1px solid var(--line-subtle);
    border-radius: 10px;
    overflow: hidden;
  }

  .param-row {
    display: grid;
    grid-template-columns: 140px 130px 1fr;
    gap: 12px;
    padding: 9px 14px;
    font-size: 12.5px;
    border-bottom: 1px solid var(--line-subtle);
    background: var(--bg-nested);
  }

  .param-row:last-child { border-bottom: none; }

  .ep-code-shell {
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
    border-radius: 10px;
    overflow: hidden;
  }

  .ep-code-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    padding: 8px 12px;
  }

  .ep-code-tabs {
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }

  .ep-tab-btn {
    padding: 3px 10px;
    border-radius: var(--radius-pill);
    border: 1px solid transparent;
    background: transparent;
    color: var(--ink-muted);
    font-size: 11px;
    font-weight: 500;
    cursor: pointer;
    transition: color var(--t-fast) var(--ease), background var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
  }

  .ep-tab-btn:hover { color: var(--ink); }

  .ep-tab-btn.active {
    background: var(--bg-surface);
    border-color: var(--line);
    color: var(--ink);
  }

  .code-box {
    background: var(--bg-nested);
    border: 1px solid var(--line-subtle);
    border-radius: 10px;
    overflow: hidden;
    min-width: 0;
  }

  .code-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 12px;
    border-bottom: 1px solid var(--line-subtle);
  }

  .copy-btn {
    padding: 3px 10px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-size: 11px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease), background var(--t-fast) var(--ease);
  }

  .copy-btn:hover {
    border-color: var(--line-strong);
    color: var(--ink);
  }

  .copy-btn.copied {
    background: var(--ok-bg);
    border-color: var(--ok-border);
    color: var(--ok);
  }

  .code-pre {
    padding: 12px 14px;
    border-top: 1px solid var(--line-subtle);
    font-family: var(--font-mono);
    font-size: 11.5px;
    line-height: 1.55;
    color: var(--ink-secondary);
    overflow-x: auto;
    max-height: 260px;
  }

  @media (prefers-reduced-motion: reduce) {
    .try-prism-shell { animation: none; }
  }

  @media (max-width: 1020px) {
    .docs-layout { grid-template-columns: 1fr; gap: 16px; }
    .docs-toc { position: static; }
    .toc-group-lbl { display: none; }
    .toc-inner {
      flex-direction: row;
      flex-wrap: nowrap;
      overflow-x: auto;
      scrollbar-width: none;
      padding: 8px;
      gap: 6px;
      -webkit-overflow-scrolling: touch;
    }
    .toc-inner::-webkit-scrollbar { display: none; }
    .toc-link {
      width: auto;
      flex-shrink: 0;
      min-height: 38px;
      padding: 6px 12px;
      white-space: nowrap;
    }
  }

  @media (max-width: 640px) {
    .param-row { grid-template-columns: 1fr; gap: 4px; }
    .try-prism-inner {
      height: 52px;
      padding: 4px 4px 4px 12px;
      gap: 8px;
    }
    .try-input {
      font-size: 16px;
    }
    .try-submit {
      height: 44px;
      padding: 0 14px;
    }
    .code-pre {
      font-size: 11px;
    }
  }
</style>
