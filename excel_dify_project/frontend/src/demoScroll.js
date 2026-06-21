export function scrollToDemoAnchor(anchor, { delay = 120, block = 'start' } = {}) {
  if (typeof window === 'undefined' || typeof document === 'undefined') return
  window.setTimeout(() => {
    window.requestAnimationFrame(() => {
      const target = document.querySelector(`[data-demo-anchor="${anchor}"]`)
      if (!target) return
      target.scrollIntoView({ behavior: 'smooth', block })
    })
  }, delay)
}
