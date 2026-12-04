<script setup lang="ts">
definePageMeta({ layout: 'public' })

const api = useApi()
const email = ref('')
const sending = ref(false)
const message = ref('')
const error = ref('')

async function submit() {
  sending.value = true
  message.value = ''
  error.value = ''
  try {
    const result = await api<{ detail: string }>('/auth/magic-link', {
      method: 'POST',
      body: { email: email.value },
    })
    message.value = result.detail
  } catch (err) {
    error.value = errorStatus(err) === 422 ? 'Enter a valid email address.' : UNEXPECTED_ERROR
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <main class="mx-auto max-w-sm px-4 pt-24">
    <UCard>
      <h1 class="text-xl font-semibold text-highlighted">Sign in</h1>
      <p class="mt-1 text-sm text-muted">We'll email you a sign-in link.</p>
      <form class="mt-6 space-y-4" novalidate @submit.prevent="submit">
        <UFormField label="Email" name="email" :error="error || undefined">
          <UInput v-model="email" type="email" autocomplete="email" required class="w-full" />
          <template #error="{ error: message }">
            <span v-if="message" role="alert">{{ message }}</span>
          </template>
        </UFormField>
        <UButton type="submit" block :loading="sending" :label="sending ? 'Sending...' : 'Email me a link'" />
      </form>
      <p aria-live="polite" class="mt-4 text-sm text-success">{{ message }}</p>
    </UCard>
  </main>
</template>
