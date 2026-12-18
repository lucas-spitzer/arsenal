/** Citation clicks may only open an Academy path. */
export function isAcademyCitation(link: string): boolean {
  if (!link.startsWith('/app/') || link.includes('\\') || link.includes('//')) return false
  const path = link.split('?')[0] ?? ''
  return !path.split('/').includes('..')
}
