const PUBLIC_ROUTES = ['/login', '/auth/verify']
const INVITE_MANAGERS = ['operator', 'partner']

export default defineNuxtRouteMiddleware(async (to) => {
  const { load } = useAuth()
  const user = await load()
  if (user === undefined) return
  const isPublic = PUBLIC_ROUTES.includes(to.path) || to.path.startsWith('/invite/')

  if (isPublic) {
    if (user && to.path === '/login') return navigateTo('/')
    return
  }
  if (!user) return navigateTo('/login')
  if (to.path === '/invites' && !INVITE_MANAGERS.includes(user.role)) return navigateTo('/')
  const isDealAdmin = to.path === '/deals/new' || /^\/deals\/[^/]+\/edit$/.test(to.path)
  if (isDealAdmin && user.role !== 'operator') return navigateTo('/deals')
})
