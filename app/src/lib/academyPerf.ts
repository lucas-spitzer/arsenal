/** DevTools marks for Academy first paint. No console output. */
export function markAcademy(name: string): void {
  if (typeof performance === 'undefined' || typeof performance.mark !== 'function') return
  performance.mark(`arsenal.${name}`)
}
