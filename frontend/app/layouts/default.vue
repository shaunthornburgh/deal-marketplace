<script setup lang="ts">
import type { NavigationMenuItem } from '@nuxt/ui'
import type { Role } from '~/composables/useAuth'

const { user, logout } = useAuth()
const route = useRoute()
const sidebarOpen = ref(false)
const signOutError = ref('')

const NAV: (NavigationMenuItem & { to: string, roles?: Role[] })[] = [
  { label: 'Home', to: '/', icon: 'i-lucide-house' },
  { label: 'Deals', to: '/deals', icon: 'i-lucide-building-2' },
  { label: 'Invites', to: '/invites', icon: 'i-lucide-mail-plus', roles: ['operator', 'partner'] },
  { label: 'Partners', to: '/partners', icon: 'i-lucide-handshake', roles: ['operator'] },
]

// Shows only links the auth middleware allows for this role; the middleware stays the authority.
const navItems = computed(() => {
  const role = user.value?.role
  return NAV.filter(item => !item.roles || (role && item.roles.includes(role)))
    .map(({ roles: _roles, ...item }) => ({
      ...item,
      // Home must match exactly, or it would be active on every page.
      active: item.to === '/' ? route.path === '/' : route.path.startsWith(item.to),
    }))
})

const pageTitle = computed(() =>
  navItems.value.find(item => item.active)?.label
  ?? (route.path.startsWith('/profile') ? 'My profile' : 'Deal Marketplace'))
const isOperator = computed(() => user.value?.role === 'operator')

async function signOut() {
  signOutError.value = ''
  try {
    await logout()
  } catch {
    signOutError.value = UNEXPECTED_ERROR
  }
}

// My profile is partner-only, matching the auth middleware's /profile rule.
const accountMenu = computed(() => [
  [{ label: user.value?.name ?? 'Account', description: user.value?.role, type: 'label' as const }],
  ...(user.value?.role === 'partner' ? [[{ label: 'My profile', icon: 'i-lucide-user', to: '/profile' }]] : []),
  [{ label: 'Sign out', icon: 'i-lucide-log-out', onSelect: signOut }],
])

// The mobile slideover stays open after a link is chosen unless it is closed on navigation.
watch(() => route.fullPath, () => { sidebarOpen.value = false })
</script>

<template>
  <UDashboardGroup>
    <UDashboardSidebar v-model:open="sidebarOpen" :ui="{ footer: 'flex-col items-stretch' }">
      <template #header>
        <NuxtLink to="/" class="px-2.5 text-lg font-semibold text-highlighted">Deal Marketplace</NuxtLink>
      </template>

      <UNavigationMenu :items="navItems" orientation="vertical" aria-label="Main" />

      <template #footer>
        <UDropdownMenu :items="accountMenu" :content="{ align: 'start', side: 'top' }">
          <UButton
            color="neutral"
            variant="ghost"
            block
            icon="i-lucide-circle-user"
            trailing-icon="i-lucide-chevrons-up-down"
            :label="user?.name"
            :aria-label="`Account menu for ${user?.name ?? 'you'}`"
            class="justify-start"
            :ui="{ trailingIcon: 'ms-auto' }"
          />
        </UDropdownMenu>
        <p v-if="signOutError" role="alert" class="px-2.5 text-sm text-error">{{ signOutError }}</p>
      </template>
    </UDashboardSidebar>

    <UDashboardPanel :ui="{ body: 'p-0 sm:p-0' }">
      <template #header>
        <UDashboardNavbar :title="pageTitle" :as="{ title: 'p' }">
          <template #right>
            <UButton v-if="isOperator" to="/deals/new" icon="i-lucide-plus" label="New deal" />
            <UColorModeButton color="neutral" variant="ghost" />
          </template>
        </UDashboardNavbar>
      </template>

      <template #body>
        <!-- The panel body is a flex column; a block wrapper lets each page's mx-auto max-w-* main fill up to its cap. -->
        <div>
          <slot />
        </div>
      </template>
    </UDashboardPanel>
  </UDashboardGroup>
</template>
