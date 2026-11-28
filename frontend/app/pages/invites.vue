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

const BADGES: Record<Invite['status'], string> = {
  pending: 'bg-amber-100 text-amber-800',
  accepted: 'bg-green-100 text-green-800',
  expired: 'bg-gray-200 text-gray-700',
}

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
  <main class="mx-auto max-w-2xl p-8">
    <NuxtLink to="/" class="text-sm text-gray-600 underline">Home</NuxtLink>
    <h1 class="mt-2 text-2xl font-semibold">Invites</h1>

    <form class="mt-6 space-y-4 rounded-lg bg-white p-6 shadow-sm" novalidate @submit.prevent="send">
      <div>
        <label for="invite-email" class="block text-sm font-medium">Email</label>
        <input
          id="invite-email"
          v-model="email"
          type="email"
          required
          class="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
          :aria-invalid="formError ? 'true' : undefined"
          :aria-describedby="formError ? 'invite-error' : undefined"
        >
      </div>
      <div v-if="isOperator">
        <label for="invite-role" class="block text-sm font-medium">Role</label>
        <select id="invite-role" v-model="role" class="mt-1 w-full rounded-md border border-gray-300 px-3 py-2">
          <option value="investor">Investor</option>
          <option value="partner">Partner</option>
        </select>
      </div>
      <p v-else class="text-sm text-gray-600">You can invite investors.</p>
      <p v-if="formError" id="invite-error" role="alert" class="text-sm text-red-600">{{ formError }}</p>
      <p v-if="sentTo" aria-live="polite" class="text-sm text-green-700">Invite sent to {{ sentTo }}.</p>
      <button
        type="submit"
        class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"
        :disabled="sending"
      >
        {{ sending ? 'Sending...' : 'Send invite' }}
      </button>
    </form>

    <AccessRequests v-if="isPartner" @invited="addInvite" />

    <section class="mt-8" aria-labelledby="sent-heading">
      <h2 id="sent-heading" class="text-lg font-semibold">Sent invites</h2>
      <p v-if="listState === 'loading'" class="mt-2 text-sm text-gray-600">Loading...</p>
      <p v-else-if="listState === 'error'" role="alert" class="mt-2 text-sm text-red-600">{{ UNEXPECTED_ERROR }}</p>
      <p v-else-if="invites.length === 0" class="mt-2 text-sm text-gray-600">No invites yet</p>
      <ul v-else class="mt-2 divide-y divide-gray-200 rounded-lg bg-white shadow-sm">
        <li v-for="invite in invites" :key="invite.id" class="flex items-center justify-between gap-4 px-4 py-3">
          <div>
            <p class="font-medium">{{ invite.email }}</p>
            <p class="text-sm text-gray-600">
              {{ invite.role }} · sent {{ formatDate(invite.created_at) }}
              <template v-if="isOperator"> by {{ invite.invited_by.name }}</template>
            </p>
          </div>
          <span class="rounded-full px-2 py-0.5 text-xs font-medium" :class="BADGES[invite.status]">
            {{ invite.status }}
          </span>
        </li>
      </ul>
    </section>
  </main>
</template>
