<script setup lang="ts">
const { user, logout } = useAuth()
const canInvite = computed(() => user.value?.role === 'operator' || user.value?.role === 'partner')
const isPartner = computed(() => user.value?.role === 'partner')
const isOperator = computed(() => user.value?.role === 'operator')
const signingOut = ref(false)
const signOutError = ref('')

async function signOut() {
  signingOut.value = true
  signOutError.value = ''
  try {
    await logout()
  } catch {
    signOutError.value = UNEXPECTED_ERROR
  } finally {
    signingOut.value = false
  }
}
</script>

<template>
  <main class="mx-auto max-w-2xl p-8">
    <h1 class="text-2xl font-semibold">Deal Marketplace</h1>
    <p v-if="user" class="mt-2 text-gray-600">
      Signed in as <span class="font-medium text-gray-900">{{ user.name }}</span> ({{ user.role }})
    </p>
    <div class="mt-6 flex gap-3">
      <NuxtLink
        to="/deals"
        class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700"
      >
        Deals
      </NuxtLink>
      <NuxtLink
        v-if="canInvite"
        to="/invites"
        class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700"
      >
        Invites
      </NuxtLink>
      <NuxtLink
        v-if="isPartner"
        to="/profile"
        class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700"
      >
        My profile
      </NuxtLink>
      <NuxtLink
        v-if="isOperator"
        to="/partners"
        class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700"
      >
        Partners
      </NuxtLink>
      <button
        type="button"
        class="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium hover:bg-gray-100 disabled:opacity-50"
        :disabled="signingOut"
        @click="signOut"
      >
        Sign out
      </button>
    </div>
    <p v-if="signOutError" role="alert" class="mt-4 text-sm text-red-600">{{ signOutError }}</p>
  </main>
</template>
