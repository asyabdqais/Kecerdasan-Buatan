<script>
  let {
    tone = 'neutral', // 'ok' | 'warn' | 'accent' | 'err' | 'neutral'
    pulse = false,
    className = '',
    children,
  } = $props();

  const toneClass = $derived(
    tone === 'ok'
      ? 'tag-ok'
      : tone === 'warn'
        ? 'tag-warn'
        : tone === 'accent'
          ? 'tag-accent'
          : tone === 'err'
            ? 'tag-err'
            : ''
  );
</script>

<span class="tag {toneClass} {className}">
  {#if pulse}
    <span class="sb-dot" aria-hidden="true"></span>
  {/if}
  {@render children?.()}
</span>

<style>
  .sb-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: currentColor;
    flex-shrink: 0;
  }
</style>
