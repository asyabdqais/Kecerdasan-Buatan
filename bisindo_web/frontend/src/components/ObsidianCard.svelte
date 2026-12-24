<script>
  import { app } from '../lib/store.svelte.js';
  import SpotlightCard from './SpotlightCard.svelte';

  let {
    mode = 'interactive', // 'interactive' (SpotlightCard) | 'static' (no pointer RAF for heavy canvases)
    prism = false,        // 1.5px animated prism gradient border (strictly 1 focal element per page)
    padding = '22px',
    as = 'div',
    onclick = undefined,
    className = '',
    children,
  } = $props();

  const isDark = $derived(app.theme === 'dark');
</script>

{#if prism}
  <div class="obsidian-prism-shell {className}">
    <div class="obsidian-prism-inner" style="padding:{padding};">
      {@render children?.()}
    </div>
  </div>
{:else if mode === 'interactive'}
  <SpotlightCard
    {as}
    {onclick}
    spotlightColor={isDark ? 'rgba(255, 255, 255, 0.05)' : 'rgba(9, 9, 11, 0.04)'}
    borderGlowColor={isDark ? 'rgba(255, 255, 255, 0.2)' : 'rgba(9, 9, 11, 0.16)'}
    className="obsidian-card-interactive {className}"
  >
    <div class="obsidian-card-pad" style="padding:{padding};">
      {@render children?.()}
    </div>
  </SpotlightCard>
{:else if as === 'button'}
  <button
    type="button"
    {onclick}
    class="obsidian-card-static obsidian-card-btn {className}"
    style="padding:{padding};"
  >
    {@render children?.()}
  </button>
{:else}
  <div class="obsidian-card-static {className}" style="padding:{padding};">
    {@render children?.()}
  </div>
{/if}

<style>
  .obsidian-card-pad {
    height: 100%;
    display: flex;
    flex-direction: column;
  }

  .obsidian-card-static {
    position: relative;
    isolation: isolate;
    overflow: hidden;
    background: var(--bg-surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-card);
    box-shadow: var(--shadow-card);
    transition: border-color var(--t-fast) var(--ease);
  }

  .obsidian-card-btn {
    width: 100%;
    text-align: left;
    color: var(--ink);
    cursor: pointer;
  }

  .obsidian-card-btn:hover {
    border-color: var(--line-strong);
  }

  :global(.obsidian-card-interactive) {
    transition: border-color var(--t-fast) var(--ease), transform var(--t-base) var(--ease), box-shadow var(--t-base) var(--ease);
  }

  :global(.obsidian-card-interactive:hover) {
    border-color: var(--line-strong);
  }

  /* Signature 1.5px Flowing Prism Border (Focal Element Only) */
  .obsidian-prism-shell {
    padding: 1.5px;
    border-radius: calc(var(--radius-card) + 1.5px);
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
    box-shadow: 0 22px 48px -20px rgba(0, 0, 0, 0.86);
  }

  .obsidian-prism-inner {
    background: var(--bg-surface);
    border-radius: var(--radius-card);
    height: 100%;
    display: flex;
    flex-direction: column;
  }

  @media (prefers-reduced-motion: reduce) {
    .obsidian-prism-shell {
      animation: none;
    }
  }
</style>
