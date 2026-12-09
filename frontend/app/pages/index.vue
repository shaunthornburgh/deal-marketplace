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
  <PartnerDashboard v-if="isPartner" />
  <main v-else class="mx-auto max-w-6xl px-4 py-10">
    <UCard>
      <h1 class="text-2xl font-semibold text-highlighted">Deal Marketplace</h1>
      <p v-if="user" class="mt-2 text-muted">
        Signed in as <span class="font-medium text-highlighted">{{ user.name }}</span> ({{ user.role }})
      </p>
      <div class="mt-6 flex flex-wrap gap-3">
        <UButton to="/deals" label="Deals" />
        <UButton v-if="canInvite" to="/invites" label="Invites" />
        <UButton v-if="isPartner" to="/profile" label="My profile" />
        <UButton v-if="isOperator" to="/partners" label="Partners" />
        <UButton color="neutral" variant="outline" label="Sign out" :loading="signingOut" @click="signOut" />
      </div>
      <p v-if="signOutError" role="alert" class="mt-4 text-sm text-error">{{ signOutError }}</p>
    </UCard>
  </main>
</template>
