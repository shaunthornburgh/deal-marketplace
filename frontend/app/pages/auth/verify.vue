<script setup lang="ts">
import type { User } from '~/composables/useAuth'

definePageMeta({ layout: 'public' })

const api = useApi()
const { setUser } = useAuth()
const route = useRoute()
const state = ref<'verifying' | 'invalid' | 'error'>('verifying')

onMounted(async () => {
  const token = route.query.token
  if (typeof token !== 'string' || !token) {
    state.value = 'invalid'
    return
  }
  try {
    setUser(await api<User>('/auth/verify', { method: 'POST', body: { token } }))
    await navigateTo('/')
  } catch (err) {
    state.value = errorStatus(err) === 400 ? 'invalid' : 'error'
  }
})
</script>

<template>
  <main class="mx-auto max-w-sm px-4 pt-24">
    <UCard class="text-center">
      <p aria-live="polite">{{ state === 'verifying' ? 'Signing you in...' : '' }}</p>
      <div v-if="state !== 'verifying'" role="alert">
        <p v-if="state === 'invalid'">This link is invalid or has expired.</p>
        <p v-else>{{ UNEXPECTED_ERROR }}</p>
        <UButton to="/login" variant="link" class="mt-2" label="Back to sign in" />
      </div>
    </UCard>
  </main>
</template>
