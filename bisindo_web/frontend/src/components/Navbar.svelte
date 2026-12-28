<script>
  import { onMount, onDestroy, tick } from 'svelte';
  import { fade, fly } from 'svelte/transition';
  import { cubicOut } from 'svelte/easing';
  import { app } from '../lib/store.svelte.js';
  import Icon from './Icon.svelte';

  const NAV_ITEMS = [
    { id: 'studio', label: 'Penerjemah' },
    { id: 'academy', label: 'Belajar & Kuis' },
    { id: 'batch', label: 'Uji Massal' },
    { id: 'pca', label: 'Ruang PCA' },
    { id: 'evaluation', label: 'Evaluasi' },
  ];

  const MOBILE_ROUTES = [
    ...NAV_ITEMS,
    { id: 'docs', label: 'API Docs' },
  ];

  const MODELS = [
    { id: 'SVM', name: 'SVM Linear', desc: 'Margin optimal ruang 128-D' },
    { id: 'KNN', name: 'KNN (K=1)', desc: 'Tetangga terdekat Manhattan' },
  ];

  let dropdownOpen = $state(false);
  let mobileMenuOpen = $state(false);
  let dropdownEl = $state(null);
  let navEl = $state(null);
  let pillLeft = $state(0);
  let pillWidth = $state(0);
  let pillVisible = $state(false);

  async function syncNavPill() {
    await tick();
    if (!navEl) return;
    const activeBtn = navEl.querySelector('.nav-link.active');
    if (activeBtn) {
      pillLeft = activeBtn.offsetLeft;
      pillWidth = activeBtn.offsetWidth;
      pillVisible = true;
    } else {
      pillVisible = false;
    }
  }

  $effect(() => {
    void app.route;
    mobileMenuOpen = false;
    dropdownOpen = false;
    syncNavPill();
  });

  // Lock body scroll smoothly while mobile drawer is open
  $effect(() => {
    if (typeof document === 'undefined') return;
    document.body.style.overflow = mobileMenuOpen ? 'hidden' : '';
  });

  onMount(() => {
    syncNavPill();
    const onResize = () => {
      syncNavPill();
      if (window.innerWidth >= 960 && mobileMenuOpen) {
        mobileMenuOpen = false;
      }
    };
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  });

  onDestroy(() => {
    if (typeof document !== 'undefined') {
      document.body.style.overflow = '';
    }
  });

  function selectModel(modelId) {
    app.activeModel = modelId;
    dropdownOpen = false;
    app.notify(`Model aktif: ${modelId === 'SVM' ? 'SVM Linear' : 'KNN (K=1)'}.`);
  }

  function handleMobileNav(routeId, opts = {}) {
    mobileMenuOpen = false;
    app.navigate(routeId, opts);
  }

  function handleWindowClick(e) {
    if (dropdownOpen && dropdownEl && !dropdownEl.contains(e.target)) {
      dropdownOpen = false;
    }
  }

  function handleKeydown(e) {
    if (e.key === 'Escape') {
      dropdownOpen = false;
      mobileMenuOpen = false;
    }
  }
</script>

<svelte:window onclick={handleWindowClick} onkeydown={handleKeydown} />

<header class="masthead">
  <div class="masthead-inner">
    <!-- Left: Minimal Bar-Chart Mark + Bold Grotesque Wordmark -->
    <button
      type="button"
      class="brand-btn"
      class:active={app.route === 'home'}
      onclick={() => handleMobileNav('home')}
      aria-label="Beranda Isyarat"
    >
      <svg class="brand-mark" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
        <rect x="1.5" y="10" width="2.4" height="4.5" rx="0.6" opacity="0.42" />
        <rect x="6.6" y="6.5" width="2.4" height="8" rx="0.6" opacity="0.72" />
        <rect x="11.7" y="2.5" width="2.4" height="12" rx="0.6" />
      </svg>
      <span class="wordmark">Isyarat</span>
    </button>

    <!-- Desktop Center: Navigation Links with Sliding Highlight Pill -->
    <nav bind:this={navEl} class="primary-nav" aria-label="Navigasi Utama">
      <span
        class="nav-active-pill"
        class:visible={pillVisible}
        style="transform: translate3d({pillLeft}px, 0, 0); width: {pillWidth}px;"
        aria-hidden="true"
      ></span>
      {#each NAV_ITEMS as item}
        <button
          type="button"
          class="nav-link"
          class:active={app.route === item.id}
          onclick={() => app.navigate(item.id)}
          aria-current={app.route === item.id ? 'page' : undefined}
        >
          {item.label}
        </button>
      {/each}
    </nav>

    <!-- Right Controls -->
    <div class="masthead-right">
      <button
        type="button"
        class="theme-toggle"
        class:is-light={app.theme === 'light'}
        onclick={(e) => app.toggleTheme(e)}
        aria-label={app.theme === 'dark' ? 'Beralih ke Mode Terang' : 'Beralih ke Mode Gelap'}
        aria-pressed={app.theme === 'light'}
        title={app.theme === 'dark' ? 'Beralih ke Mode Terang' : 'Beralih ke Mode Gelap'}
      >
        <span class="theme-track" aria-hidden="true">
          <span class="theme-icon icon-moon" class:visible={app.theme === 'dark'}>
            <Icon name="moon" size={14} />
          </span>
          <span class="theme-icon icon-sun" class:visible={app.theme === 'light'}>
            <Icon name="sun" size={14} />
          </span>
        </span>
      </button>

      <!-- Desktop Only API Docs + CTA/Model Dropdown -->
      <div class="desktop-actions">
        <button
          type="button"
          class="ghost-pill"
          class:active={app.route === 'docs'}
          onclick={() => app.navigate('docs')}
          aria-current={app.route === 'docs' ? 'page' : undefined}
        >
          API Docs
        </button>

        {#if app.route === 'home'}
          <button
            type="button"
            class="solid-pill-cta"
            onclick={() => app.navigate('studio', { action: 'camera' })}
          >
            <span>Mulai Sekarang</span>
          </button>
        {:else}
          <div class="model-dropdown" bind:this={dropdownEl}>
            <button
              type="button"
              class="solid-pill-cta"
              onclick={(e) => { e.stopPropagation(); dropdownOpen = !dropdownOpen; }}
              aria-haspopup="menu"
              aria-expanded={dropdownOpen}
            >
              <span>Model: {app.activeModel}</span>
              <span class="chev" class:flipped={dropdownOpen}>
                <Icon name="chevron-down" size={13} />
              </span>
            </button>

            {#if dropdownOpen}
              <div class="model-menu" role="menu">
                <div class="menu-section-head">Algoritma AI Aktif</div>
                {#each MODELS as m}
                  <button
                    type="button"
                    class="menu-item"
                    class:selected={app.activeModel === m.id}
                    role="menuitem"
                    onclick={() => selectModel(m.id)}
                  >
                    <div>
                      <span class="mi-title">{m.name}</span>
                      <span class="mi-sub">{m.desc}</span>
                    </div>
                    <span class="mi-dot" class:on={app.activeModel === m.id}></span>
                  </button>
                {/each}
              </div>
            {/if}
          </div>
        {/if}
      </div>

      <!-- Mobile Hamburger Toggle (< 960px) -->
      <button
        type="button"
        class="mobile-menu-btn"
        onclick={() => (mobileMenuOpen = !mobileMenuOpen)}
        aria-label={mobileMenuOpen ? 'Tutup menu navigasi' : 'Buka menu navigasi'}
        aria-expanded={mobileMenuOpen}
        aria-controls="mobile-nav-drawer"
      >
        <Icon name={mobileMenuOpen ? 'x' : 'menu'} size={18} />
      </button>
    </div>
  </div>
</header>

<!-- Responsive Mobile Obsidian Slide-Down Drawer -->
{#if mobileMenuOpen}
  <div
    class="mobile-backdrop"
    role="presentation"
    transition:fade={{ duration: 160 }}
    onclick={() => (mobileMenuOpen = false)}
  ></div>

  <div
    id="mobile-nav-drawer"
    class="mobile-drawer"
    role="dialog"
    aria-modal="true"
    aria-label="Menu Navigasi"
    transition:fly={{ y: -14, duration: 210, easing: cubicOut }}
  >
    <nav class="drawer-links" aria-label="Menu Halaman">
      <button
        type="button"
        class="drawer-link"
        class:active={app.route === 'home'}
        onclick={() => handleMobileNav('home')}
      >
        <span>Beranda</span>
        {#if app.route === 'home'}<span class="drawer-dot"></span>{/if}
      </button>
      {#each MOBILE_ROUTES as item}
        <button
          type="button"
          class="drawer-link"
          class:active={app.route === item.id}
          onclick={() => handleMobileNav(item.id)}
        >
          <span>{item.label}</span>
          {#if app.route === item.id}<span class="drawer-dot"></span>{/if}
        </button>
      {/each}
    </nav>

    <div class="drawer-section">
      <div class="label-xs" style="margin-bottom:8px;">Model AI Aktif</div>
      <div class="drawer-model-grid">
        {#each MODELS as m}
          <button
            type="button"
            class="drawer-model-btn"
            class:selected={app.activeModel === m.id}
            onclick={() => selectModel(m.id)}
          >
            <span class="dm-name">{m.name}</span>
            <span class="mi-dot" class:on={app.activeModel === m.id}></span>
          </button>
        {/each}
      </div>
    </div>

    <button
      type="button"
      class="drawer-primary-cta"
      onclick={() => handleMobileNav('studio', { action: 'camera' })}
    >
      <Icon name="camera" size={15} />
      <span>Mulai Kamera</span>
      <Icon name="arrow-right" size={14} />
    </button>
  </div>
{/if}

<style>
  .masthead {
    position: sticky;
    top: 0;
    z-index: 60;
    min-height: var(--header-h);
    padding-top: env(safe-area-inset-top, 0px);
    background: var(--bg-header);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--line-subtle);
    animation: nav-enter 680ms cubic-bezier(0.22, 1, 0.36, 1) both;
  }

  @keyframes nav-enter {
    from {
      opacity: 0;
      transform: translateY(-16px);
    }
    to {
      opacity: 1;
      transform: translateY(0);
    }
  }

  .masthead-inner {
    max-width: var(--container-max);
    margin: 0 auto;
    min-height: var(--header-h);
    padding: 0 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
  }

  .brand-btn {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    min-height: 44px;
    padding: 6px 4px;
    border: none;
    background: transparent;
    color: var(--ink);
    cursor: pointer;
    flex-shrink: 0;
    transition: opacity var(--t-fast) var(--ease);
  }

  .brand-btn:hover { opacity: 0.85; }

  .brand-mark {
    width: 16px;
    height: 16px;
    color: var(--ink-secondary);
    display: block;
  }

  .wordmark {
    font-family: var(--font-display);
    font-size: 17px;
    font-weight: 700;
    line-height: 1;
    letter-spacing: -0.03em;
    color: var(--ink);
  }

  .primary-nav {
    position: relative;
    display: flex;
    align-items: center;
    gap: 4px;
  }

  .nav-active-pill {
    position: absolute;
    top: 0;
    bottom: 0;
    left: 0;
    border-radius: var(--radius-pill);
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid var(--line);
    pointer-events: none;
    opacity: 0;
    z-index: 0;
    transition:
      transform 320ms cubic-bezier(0.22, 1.12, 0.36, 1),
      width 320ms cubic-bezier(0.22, 1.12, 0.36, 1),
      opacity 180ms ease;
  }

  :global([data-theme="light"]) .nav-active-pill {
    background: rgba(9, 9, 11, 0.07);
  }

  .nav-active-pill.visible {
    opacity: 1;
  }

  .nav-link {
    position: relative;
    z-index: 1;
    display: inline-flex;
    align-items: center;
    padding: 6px 14px;
    border: 1px solid transparent;
    border-radius: var(--radius-pill);
    background: transparent;
    color: var(--ink-secondary);
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
    white-space: nowrap;
    transition:
      color var(--t-fast) var(--ease),
      transform 160ms var(--ease);
  }

  .nav-link:hover {
    color: var(--ink);
    transform: translateY(-1px);
  }

  .nav-link:active {
    transform: scale(0.97);
  }

  .nav-link.active {
    color: var(--ink);
    font-weight: 600;
  }

  .masthead-right {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
  }

  .desktop-actions {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .theme-toggle {
    position: relative;
    width: 36px;
    height: 36px;
    border-radius: var(--radius-pill);
    display: inline-grid;
    place-items: center;
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    cursor: pointer;
    overflow: hidden;
    transition:
      color var(--t-fast) var(--ease),
      background var(--t-fast) var(--ease),
      border-color var(--t-fast) var(--ease),
      transform 180ms var(--ease);
  }

  .theme-toggle:hover {
    color: var(--ink);
    border-color: var(--line-strong);
    background: var(--bg-hover);
  }

  .theme-toggle:active {
    transform: scale(0.92);
  }

  .theme-track {
    position: relative;
    width: 16px;
    height: 16px;
    display: block;
  }

  .theme-icon {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    opacity: 0;
    transform: scale(0.45) rotate(-90deg);
    transition:
      transform 420ms cubic-bezier(0.22, 1, 0.36, 1),
      opacity 260ms ease;
  }

  .theme-icon.icon-sun {
    color: var(--accent);
    transform: scale(0.45) rotate(90deg);
  }

  .theme-icon.visible {
    opacity: 1;
    transform: scale(1) rotate(0deg);
  }

  .ghost-pill {
    display: inline-flex;
    align-items: center;
    height: 34px;
    padding: 0 14px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line-strong);
    background: transparent;
    color: var(--ink);
    font-size: 12.5px;
    font-weight: 500;
    cursor: pointer;
    white-space: nowrap;
    transition:
      border-color var(--t-fast) var(--ease),
      background var(--t-fast) var(--ease),
      transform 160ms var(--ease);
  }

  .ghost-pill:hover {
    border-color: var(--line-ink);
    background: var(--ghost-hover);
    transform: translateY(-1px);
  }

  .ghost-pill:active { transform: scale(0.97); }

  .ghost-pill.active {
    background: rgba(255, 255, 255, 0.08);
    border-color: var(--line-ink);
    font-weight: 600;
  }

  .model-dropdown { position: relative; }

  .solid-pill-cta {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    height: 36px;
    padding: 0 16px;
    border: none;
    border-radius: var(--radius-pill);
    background: var(--action-bg);
    color: var(--action-ink);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
    transition: background var(--t-fast) var(--ease), transform 180ms cubic-bezier(0.22, 1.2, 0.36, 1);
  }

  .solid-pill-cta:hover {
    background: var(--action-bg-hover);
    transform: scale(1.03);
  }

  .solid-pill-cta:active { transform: scale(0.97); }

  .chev { display: inline-flex; transition: transform var(--t-fast) var(--ease); }
  .chev.flipped { transform: rotate(180deg); }

  .model-menu {
    position: absolute;
    top: calc(100% + 10px);
    right: 0;
    width: 280px;
    background: var(--bg-surface);
    border: 1px solid var(--line-strong);
    border-radius: var(--radius-card);
    box-shadow: var(--shadow-popover);
    overflow: hidden;
    z-index: 80;
  }

  .menu-section-head {
    padding: 9px 14px;
    border-bottom: 1px solid var(--line-subtle);
    background: var(--bg-nested);
    font-size: 10.5px;
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
  }

  .menu-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    width: 100%;
    padding: 11px 14px;
    border: none;
    border-bottom: 1px solid var(--line-subtle);
    background: transparent;
    color: var(--ink);
    text-align: left;
    cursor: pointer;
    transition: background var(--t-fast) var(--ease);
  }

  .menu-item:last-child { border-bottom: none; }
  .menu-item:hover { background: var(--bg-hover); }
  .menu-item.selected { background: rgba(16, 185, 129, 0.06); }

  .mi-title { display: block; font-size: 13px; font-weight: 500; color: var(--ink); }
  .mi-sub { display: block; font-size: 11.5px; color: var(--ink-muted); margin-top: 2px; }

  .mi-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    border: 1px solid var(--line-strong);
    flex-shrink: 0;
  }

  .mi-dot.on {
    background: var(--ok);
    border-color: var(--ok);
  }

  /* Mobile Hamburger Button & Slide-Down Drawer */
  .mobile-menu-btn {
    display: none;
    width: 44px;
    height: 44px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink);
    place-items: center;
    cursor: pointer;
    transition: background var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease);
  }

  .mobile-menu-btn:active { transform: scale(0.94); }

  .mobile-backdrop {
    position: fixed;
    inset: 0;
    z-index: 54;
    background: rgba(0, 0, 0, 0.56);
    backdrop-filter: blur(4px);
    -webkit-backdrop-filter: blur(4px);
  }

  .mobile-drawer {
    position: fixed;
    top: calc(var(--header-h) + env(safe-area-inset-top, 0px));
    left: 0;
    right: 0;
    z-index: 58;
    max-height: calc(100dvh - var(--header-h) - env(safe-area-inset-top, 0px));
    overflow-y: auto;
    padding: 14px 16px calc(20px + env(safe-area-inset-bottom, 0px)) 16px;
    background: rgba(9, 9, 11, 0.96);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    border-bottom: 1px solid var(--line);
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.78);
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  :global([data-theme="light"]) .mobile-drawer {
    background: rgba(255, 255, 255, 0.97);
    box-shadow: 0 24px 60px rgba(9, 9, 11, 0.16);
  }

  .drawer-links {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .drawer-link {
    width: 100%;
    min-height: 44px;
    padding: 0 14px;
    border-radius: 12px;
    border: 1px solid transparent;
    background: transparent;
    color: var(--ink-secondary);
    font-size: 15px;
    font-weight: 500;
    display: flex;
    align-items: center;
    justify-content: space-between;
    text-align: left;
    cursor: pointer;
    transition: background 140ms ease, color 140ms ease, border-color 140ms ease;
  }

  .drawer-link.active {
    background: var(--bg-surface);
    border-color: var(--line);
    color: var(--ink);
    font-weight: 600;
  }

  .drawer-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--ok);
  }

  .drawer-section {
    padding-top: 12px;
    border-top: 1px solid var(--line-subtle);
  }

  .drawer-model-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  .drawer-model-btn {
    min-height: 44px;
    padding: 0 14px;
    border-radius: 12px;
    border: 1px solid var(--line);
    background: var(--bg-surface);
    color: var(--ink-secondary);
    font-size: 13.5px;
    font-weight: 600;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    cursor: pointer;
  }

  .drawer-model-btn.selected {
    border-color: var(--ok-border);
    background: var(--ok-bg);
    color: var(--ink);
  }

  .drawer-primary-cta {
    width: 100%;
    min-height: 48px;
    padding: 0 20px;
    border: none;
    border-radius: var(--radius-pill);
    background: var(--action-bg);
    color: var(--action-ink);
    font-size: 14.5px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    cursor: pointer;
  }

  @media (prefers-reduced-motion: reduce) {
    .masthead { animation: none; }
    .nav-active-pill { transition: none; }
  }

  @media (max-width: 959px) {
    .masthead-inner {
      padding: 0 16px;
      gap: 12px;
    }
    .primary-nav,
    .desktop-actions {
      display: none;
    }
    .mobile-menu-btn {
      display: inline-grid;
    }
    .theme-toggle {
      width: 44px;
      height: 44px;
    }
  }
</style>
