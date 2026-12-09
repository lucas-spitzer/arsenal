const PLATOON_WORKSPACE_NAME = 'the basic school'

export function isAdminAccess(role: string | null | undefined): boolean {
  return role === 'admin'
}

export function isObserverAccess(role: string | null | undefined): boolean {
  return role === 'observer'
}

/** Platoon library workspace. Case-insensitive match on the workspace name. */
export function isPlatoonWorkspace(name: string | null | undefined): boolean {
  return (name ?? '').trim().toLowerCase().replace(/\s+/g, ' ') === PLATOON_WORKSPACE_NAME
}
