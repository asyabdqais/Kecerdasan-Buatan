<script>
  import PageHeader from '../components/PageHeader.svelte';
  import ContributorsSection from '../components/ContributorsSection.svelte';
  import ObsidianCard from '../components/ObsidianCard.svelte';
  import { app } from '../lib/store.svelte.js';
</script>

<div class="contrib-page">
  <PageHeader
    eyebrow="Tim Pengembang · Isyarat BISINDO AI"
    title="Tim & Kontributor"
    subtitle="Lima kontributor yang merancang arsitektur 128-D, antarmuka Obsidian, integrasi FastAPI real-time, hingga deployment produksi."
    background="waves"
    titleEffect="split"
    shinyEyebrow={true}
  >
    {#snippet actions()}
      <span class="tag tag-ok">5 Kontributor · Rel Geser Interaktif</span>
    {/snippet}
  </PageHeader>

  <ContributorsSection showHeader={false} compact={true} />

  <section class="rail-band" style="padding-bottom:36px;">
    <ObsidianCard mode="static" padding="18px 22px">
      <div class="collab-foot">
        <div>
          <div class="label-xs">{app.bootstrap?.team?.course || 'UAS Kecerdasan Buatan — 2026'}</div>
          <div style="font-size:13px;color:var(--ink-secondary);margin-top:4px;">
            {app.bootstrap?.team?.institution || 'Teknik Informatika • Fakultas Sains & Teknologi • UIN Sultan Syarif Kasim Riau'}
          </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-sm" onclick={() => app.navigate('evaluation')}>Lihat Evaluasi Model</button>
          <button class="btn btn-ink btn-sm" onclick={() => app.navigate('studio', { action: 'camera' })}>Coba Penerjemah →</button>
        </div>
      </div>
    </ObsidianCard>
  </section>
</div>

<style>
  .contrib-page :global(.ph-wrap) {
    margin-bottom: 10px;
  }

  .contrib-page :global(.ph-inner) {
    padding-top: 22px;
    padding-bottom: 18px;
  }

  .collab-foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 16px;
  }
</style>
