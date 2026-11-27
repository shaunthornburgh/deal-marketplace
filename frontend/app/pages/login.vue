<script setup lang="ts">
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
  <main class="mx-auto mt-24 max-w-sm rounded-lg bg-white p-8 shadow-sm">
    <h1 class="text-xl font-semibold">Sign in</h1>
    <p class="mt-1 text-sm text-gray-600">We'll email you a sign-in link.</p>
    <form class="mt-6 space-y-4" novalidate @submit.prevent="submit">
      <div>
        <label for="email" class="block text-sm font-medium">Email</label>
        <input
          id="email"
          v-model="email"
          type="email"
          autocomplete="email"
          required
          class="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
          :aria-invalid="error ? 'true' : undefined"
          :aria-describedby="error ? 'email-error' : undefined"
        >
        <p v-if="error" id="email-error" role="alert" class="mt-1 text-sm text-red-600">{{ error }}</p>
      </div>
      <button
        type="submit"
        class="w-full rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"
        :disabled="sending"
      >
        {{ sending ? 'Sending...' : 'Email me a link' }}
      </button>
    </form>
    <p v-if="message" aria-live="polite" class="mt-4 text-sm text-green-700">{{ message }}</p>
  </main>
</template>
