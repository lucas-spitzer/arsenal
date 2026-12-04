export function isAdminAccess(role: string | null | undefined): boolean {
  return role === 'admin'
}

export function isObserverAccess(role: string | null | undefined): boolean {
  return role === 'observer'
}
