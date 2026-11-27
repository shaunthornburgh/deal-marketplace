export type Role = 'operator' | 'partner' | 'investor'

export interface User {
  id: string
  email: string
  name: string
  role: Role
}

export function useAuth() {
  const api = useApi()
  const user = useState<User | null>('auth-user', () => null)
  const loaded = useState<boolean>('auth-loaded', () => false)
  const loadFailed = useState<boolean>('auth-load-failed', () => false)

  // Resolves to undefined when the session could not be checked (network or 5xx),
  // so callers can show the generic error instead of treating the user as signed out.
  async function load(): Promise<User | null | undefined> {
    if (loaded.value) return user.value
    try {
      user.value = await api<User>('/auth/me')
    } catch (error) {
      if (errorStatus(error) !== 401) {
        loadFailed.value = true
        return undefined
      }
      user.value = null
    }
    loaded.value = true
    loadFailed.value = false
    return user.value
  }

  function setUser(value: User) {
    user.value = value
    loaded.value = true
  }

  async function logout() {
    await api('/auth/logout', { method: 'POST' })
    user.value = null
    await navigateTo('/login')
  }

  return { user, loadFailed, load, setUser, logout }
}
