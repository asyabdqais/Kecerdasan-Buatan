<script>
  import { onMount } from 'svelte';
  import { fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { app } from './lib/store.svelte.js';
  import { guidePhotos } from './lib/guidePhotos.svelte.js';
  import { fetchBootstrap } from './lib/api.js';
  import Navbar from './components/Navbar.svelte';
  import HomeView from './views/HomeView.svelte';
  import TranslatorView from './views/TranslatorView.svelte';
  import AcademyView from './views/AcademyView.svelte';
  import BatchView from './views/BatchView.svelte';
  import PcaView from './views/PcaView.svelte';
  import EvalView from './views/EvalView.svelte';
  import ApiDocsView from './views/ApiDocsView.svelte';
  import DatasetRecorderModal from './components/DatasetRecorderModal.svelte';
  import PhotoCaptureModal from './components/PhotoCaptureModal.svelte';
  import PhotoLightboxModal from './components/PhotoLightboxModal.svelte';
  import CursorGlow from './components/CursorGlow.svelte';

  let loadError = $state('');
  let reduceMotion = $state(false);

  onMount(async () => {
    guidePhotos.init();
    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    reduceMotion = Boolean(mq?.matches);
    const syncMotion = () => { reduceMotion = Boolean(mq?.matches); };
    mq?.addEventListener('change', syncMotion);

    try {
      const data = await fetchBootstrap();
      app.bootstrap = data;
      app.serverStatus = 'Siap';
    } catch (err) {
      console.error(err);
      app.serverStatus = 'Offline';
      loadError = 'Tidak dapat terhubung ke server FastAPI. Pastikan server berjalan di http://127.0.0.1:8000.';
      app.notify('Gagal memuat data dari server FastAPI.');
    } finally {
      app.loading = false;
    }

    return () => mq?.removeEventListener('change', syncMotion);
  });
</script>

<Navbar />

<main class="page-shell">
  {#if loadError}
    <div class="error-banner rail-band">
      <span>{loadError}</span>
      <button class="btn btn-sm" onclick={() => window.location.reload()}>Muat Ulang</button>
    </div>
  {/if}

  {#key app.route}
    <div
      class="route-frame"
      in:fly={{ y: reduceMotion ? 0 : 10, duration: reduceMotion ? 0 : 240, easing: cubicOut }}
    >
      {#if app.route === 'home'}
        <HomeView />
      {:else if app.route === 'studio'}
        <TranslatorView />
      {:else if app.route === 'academy'}
        <AcademyView />
      {:else if app.route === 'batch'}
        <BatchView />
      {:else if app.route === 'pca'}
        <PcaView />
      {:else if app.route === 'evaluation'}
        <EvalView />
      {:else if app.route === 'docs'}
        <ApiDocsView />
      {/if}
    </div>
  {/key}
</main>

<!-- Subtle Ambient Cursor Glow (Native OS Cursor Preserved 100%) -->
<CursorGlow />

<!-- Global Dataset Contribution Studio (LOSO Burst Recorder) -->
<DatasetRecorderModal />

<!-- Global Real Hand Photo Capture & Lightbox Modals -->
<PhotoCaptureModal />
<PhotoLightboxModal />

<!-- Minimal Toast Stack -->
<div class="toast-stack" role="status" aria-live="polite">
  {#each app.toasts as t (t.id)}
    <div class="toast" transition:fly={{ y: 8, duration: 180 }}>{t.message}</div>
  {/each}
</div>

<style>
  .route-frame {
    min-height: calc(100vh - var(--header-h));
  }

  .error-banner {
    margin-top: 16px;
    padding: 13px 20px;
    background: var(--err-bg);
    border: 1px solid var(--err-border);
    border-radius: var(--radius-card-sm);
    color: var(--err);
    font-size: 13px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .toast-stack {
    position: fixed;
    bottom: 20px;
    right: 20px;
    z-index: 100;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .toast {
    background: var(--bg-nested);
    color: var(--ink);
    border: 1px solid var(--line-strong);
    border-radius: var(--radius-pill);
    padding: 10px 18px;
    font-size: 12.5px;
    font-weight: 500;
    box-shadow: var(--shadow-popover);
  }
</style>
