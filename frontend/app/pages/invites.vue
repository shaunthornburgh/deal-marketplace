<script setup lang="ts">
import type { Role } from '~/composables/useAuth'

interface Invite {
  id: string
  email: string
  role: Role
  status: 'pending' | 'accepted' | 'expired'
  created_at: string
  expires_at: string
  invited_by: { id: string; name: string }
}

const ERRORS: Record<string, string> = {
  user_exists: 'That person already has an account.',
  invite_pending: 'That email already has a pending invite.',
  email_failed: "We couldn't send the invite email. Please try again.",
}

const BADGES = {
  pending: 'warning',
  accepted: 'success',
  expired: 'neutral',
} as const satisfies Record<Invite['status'], string>

const ROLE_ITEMS = [
  { label: 'Investor', value: 'investor' },
  { label: 'Partner', value: 'partner' },
]

const api = useApi()
const { user } = useAuth()
const isOperator = computed(() => user.value?.role === 'operator')
const isPartner = computed(() => user.value?.role === 'partner')

const email = ref('')
const role = ref<'partner' | 'investor'>('investor')
const sending = ref(false)
const formError = ref('')
const sentTo = ref('')

const invites = ref<Invite[]>([])
const listState = ref<'loading' | 'ready' | 'error'>('loading')

async function loadInvites() {
  try {
    invites.value = await api<Invite[]>('/invites')
    listState.value = 'ready'
  } catch {
    listState.value = 'error'
  }
}

onMounted(loadInvites)

async function send() {
  sending.value = true
  formError.value = ''
  sentTo.value = ''
  try {
    const invite = await api<Invite>('/invites', {
      method: 'POST',
      body: { email: email.value, role: isOperator.value ? role.value : 'investor' },
    })
    invites.value = [invite, ...invites.value]
    sentTo.value = invite.email
    email.value = ''
  } catch (err) {
    const detail = errorDetail(err)
    if (errorStatus(err) === 422) formError.value = 'Enter a valid email address.'
    else formError.value = (detail && ERRORS[detail]) || UNEXPECTED_ERROR
  } finally {
    sending.value = false
  }
}

function addInvite(invite: unknown) {
  invites.value = [invite as Invite, ...invites.value]
}

function formatDate(value: string) {
  return new Date(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}
</script>

<template>
  <main class="mx-auto max-w-2xl px-4 py-8">
    <UButton to="/" variant="link" color="neutral" class="px-0" label="Home" />
    <h1 class="mt-2 text-2xl font-semibold text-highlighted">Invites</h1>

    <UCard class="mt-6">
      <form class="space-y-4" novalidate @submit.prevent="send">
        <UFormField label="Email" name="email" :error="formError || undefined">
          <UInput v-model="email" type="email" required class="w-full" />
          <template #error="{ error: message }">
            <span v-if="message" role="alert">{{ message }}</span>
          </template>
        </UFormField>
        <UFormField v-if="isOperator" label="Role" name="role">
          <USelect v-model="role" :items="ROLE_ITEMS" class="w-full" />
        </UFormField>
        <p v-else class="text-sm text-muted">You can invite investors.</p>
        <p aria-live="polite" class="text-sm text-success">{{ sentTo ? `Invite sent to ${sentTo}.` : '' }}</p>
        <UButton type="submit" :loading="sending" :label="sending ? 'Sending...' : 'Send invite'" />
      </form>
    </UCard>

    <AccessRequests v-if="isPartner" @invited="addInvite" />

    <section class="mt-8" aria-labelledby="sent-heading">
      <h2 id="sent-heading" class="text-lg font-semibold text-highlighted">Sent invites</h2>
      <p v-if="listState === 'loading'" class="mt-2 text-sm text-muted">Loading...</p>
      <p v-else-if="listState === 'error'" role="alert" class="mt-2 text-sm text-error">{{ UNEXPECTED_ERROR }}</p>
      <p v-else-if="invites.length === 0" class="mt-2 text-sm text-muted">No invites yet</p>
      <UCard v-else class="mt-2" :ui="{ body: 'p-0 sm:p-0' }">
        <ul class="divide-y divide-default">
          <li v-for="invite in invites" :key="invite.id" class="flex items-center justify-between gap-4 px-4 py-3">
            <div>
              <p class="font-medium text-highlighted">{{ invite.email }}</p>
              <p class="text-sm text-muted">
                {{ invite.role }} · sent {{ formatDate(invite.created_at) }}
                <template v-if="isOperator"> by {{ invite.invited_by.name }}</template>
              </p>
            </div>
            <UBadge :color="BADGES[invite.status]" variant="subtle" :label="invite.status" />
          </li>
        </ul>
      </UCard>
    </section>
  </main>
</template>
