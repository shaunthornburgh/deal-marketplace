<script setup lang="ts">
import type { Role, User } from '~/composables/useAuth'

interface InvitePreview {
  email: string
  role: Role
  invited_by_name: string
}

const api = useApi()
const { setUser } = useAuth()
const route = useRoute()
const token = String(route.params.token)

const state = ref<'loading' | 'ready' | 'invalid' | 'error'>('loading')
const invite = ref<InvitePreview | null>(null)
const name = ref('')
const submitting = ref(false)
const formError = ref('')
const accountExists = ref(false)

onMounted(async () => {
  try {
    invite.value = await api<InvitePreview>(`/invites/${encodeURIComponent(token)}`)
    state.value = 'ready'
  } catch (err) {
    state.value = errorStatus(err) === 404 ? 'invalid' : 'error'
  }
})

async function accept() {
  submitting.value = true
  formError.value = ''
  accountExists.value = false
  try {
    const user = await api<User>(`/invites/${encodeURIComponent(token)}/accept`, {
      method: 'POST',
      body: { name: name.value },
    })
    setUser(user)
    await navigateTo('/')
  } catch (err) {
    const status = errorStatus(err)
    if (status === 404) state.value = 'invalid'
    else if (status === 409) accountExists.value = true
    else if (status === 422) formError.value = 'Enter your name (up to 100 characters).'
    else formError.value = UNEXPECTED_ERROR
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="mx-auto mt-24 max-w-sm rounded-lg bg-white p-8 shadow-sm">
    <p v-if="state === 'loading'" aria-live="polite">Loading invite...</p>
    <div v-else-if="state === 'invalid'" role="alert">
      <p>This invite is invalid or has expired.</p>
      <NuxtLink to="/login" class="mt-4 inline-block text-sm font-medium underline">Go to sign in</NuxtLink>
    </div>
    <p v-else-if="state === 'error'" role="alert">{{ UNEXPECTED_ERROR }}</p>
    <template v-else-if="invite">
      <h1 class="text-xl font-semibold">Join Deal Marketplace</h1>
      <p class="mt-1 text-sm text-gray-600">
        {{ invite.invited_by_name }} invited {{ invite.email }} to join as {{ invite.role }}.
      </p>
      <form class="mt-6 space-y-4" novalidate @submit.prevent="accept">
        <div>
          <label for="name" class="block text-sm font-medium">Your name</label>
          <input
            id="name"
            v-model="name"
            type="text"
            autocomplete="name"
            maxlength="100"
            required
            class="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
            :aria-invalid="formError ? 'true' : undefined"
            :aria-describedby="formError ? 'name-error' : undefined"
          >
          <p v-if="formError" id="name-error" role="alert" class="mt-1 text-sm text-red-600">{{ formError }}</p>
        </div>
        <button
          type="submit"
          class="w-full rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"
          :disabled="submitting"
        >
          {{ submitting ? 'Joining...' : 'Accept invite' }}
        </button>
      </form>
      <p v-if="accountExists" role="alert" class="mt-4 text-sm">
        An account already exists for this email.
        <NuxtLink to="/login" class="font-medium underline">Sign in</NuxtLink>
      </p>
    </template>
  </main>
</template>
