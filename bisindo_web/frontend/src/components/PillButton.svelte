<script>
  let {
    variant = 'secondary', // 'primary' | 'secondary' | 'ghost' | 'danger'
    size = 'md',           // 'sm' | 'md'
    type = 'button',
    disabled = false,
    href = null,
    target = undefined,
    title = undefined,
    className = '',
    onclick = undefined,
    children,
  } = $props();

  const classes = $derived(
    [
      'btn',
      variant === 'primary' ? 'btn-ink' : '',
      variant === 'ghost' ? 'btn-ghost' : '',
      variant === 'danger' ? 'btn-danger' : '',
      size === 'sm' ? 'btn-sm' : '',
      className,
    ]
      .filter(Boolean)
      .join(' ')
  );
</script>

{#if href}
  <a {href} {target} {title} class={classes}>
    {@render children?.()}
  </a>
{:else}
  <button {type} {disabled} {title} class={classes} {onclick}>
    {@render children?.()}
  </button>
{/if}
