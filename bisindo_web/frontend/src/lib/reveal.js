/**
 * Lightweight IntersectionObserver scroll-reveal Svelte action.
 * Respects prefers-reduced-motion and only animates GPU-composited transform + opacity.
 */
export function reveal(node, options = {}) {
  const { delay = 0, y = 14, threshold = 0.12 } = options;

  const reduceMotion =
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

  if (reduceMotion || typeof IntersectionObserver === 'undefined') {
    return {};
  }

  node.style.opacity = '0';
  node.style.transform = `translate3d(0, ${y}px, 0)`;
  node.style.transition = `opacity 420ms cubic-bezier(0.16, 1, 0.3, 1) ${delay}ms, transform 480ms cubic-bezier(0.16, 1, 0.3, 1) ${delay}ms`;
  node.style.willChange = 'opacity, transform';

  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          node.style.opacity = '1';
          node.style.transform = 'translate3d(0, 0, 0)';
          observer.unobserve(node);
          window.setTimeout(() => {
            node.style.willChange = '';
          }, 560 + delay);
        }
      }
    },
    { threshold }
  );

  observer.observe(node);

  return {
    destroy() {
      observer.disconnect();
    },
  };
}
