/**
 * Lightweight IntersectionObserver scroll-reveal Svelte action.
 * Respects prefers-reduced-motion and only animates GPU-composited transform + opacity.
 */
export function reveal(node, options = {}) {
  const { delay = 0, y = 22, threshold = 0.1 } = options;

  const reduceMotion =
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

  if (reduceMotion || typeof IntersectionObserver === 'undefined') {
    return {};
  }

  node.style.opacity = '0';
  node.style.transform = `translate3d(0, ${y}px, 0)`;
  node.style.transition = `opacity 740ms cubic-bezier(0.22, 1, 0.36, 1) ${delay}ms, transform 860ms cubic-bezier(0.22, 1, 0.36, 1) ${delay}ms`;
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
          }, 960 + delay);
        }
      }
    },
    { threshold, rootMargin: '0px 0px -40px 0px' }
  );

  observer.observe(node);

  return {
    destroy() {
      observer.disconnect();
    },
  };
}
