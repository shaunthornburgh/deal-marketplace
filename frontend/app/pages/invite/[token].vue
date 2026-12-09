<script setup lang="ts">
import type { Role, User } from '~/composables/useAuth'

definePageMeta({ layout: 'public' })

interface InvitePreview {
  email: string
  role: Role
  invited_by_name: string
  /** The deal a partner shared with this invite (feature 10). */
  deal: { id: string; title: string } | null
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
    await navigateTo(invite.value?.deal ? `/deals/${invite.value.deal.id}` : '/')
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
  <main class="mx-auto max-w-sm px-4 pt-24">
    <UCard>
      <p v-if="state === 'loading'" class="text-sm text-muted">Loading invite...</p>
      <div v-else-if="state === 'invalid'" role="alert">
        <p>This invite is invalid or has expired.</p>
        <UButton to="/login" variant="link" class="mt-2 px-0" label="Go to sign in" />
      </div>
      <p v-else-if="state === 'error'" role="alert" class="text-error">{{ UNEXPECTED_ERROR }}</p>
      <template v-else-if="invite">
        <h1 class="text-xl font-semibold text-highlighted">Join Deal Marketplace</h1>
        <p class="mt-1 text-sm text-muted">
          {{ invite.invited_by_name }} invited {{ invite.email }} to join as {{ invite.role }}.
        </p>
        <p v-if="invite.deal" class="mt-3 text-sm text-default">
          {{ invite.invited_by_name }} has shared a deal with you:
          <span class="font-medium text-highlighted">{{ invite.deal.title }}</span>
        </p>
        <form class="mt-6 space-y-4" novalidate @submit.prevent="accept">
          <UFormField label="Your name" name="name" :error="formError || undefined">
            <UInput v-model="name" type="text" autocomplete="name" :maxlength="100" required class="w-full" />
            <template #error="{ error: message }">
              <span v-if="message" role="alert">{{ message }}</span>
            </template>
          </UFormField>
          <UButton type="submit" block :loading="submitting" :label="submitting ? 'Joining...' : 'Accept invite'" />
        </form>
        <p v-if="accountExists" role="alert" class="mt-4 text-sm">
          An account already exists for this email.
          <ULink to="/login" class="font-medium underline">Sign in</ULink>
        </p>
      </template>
    </UCard>
  </main>
</template>
