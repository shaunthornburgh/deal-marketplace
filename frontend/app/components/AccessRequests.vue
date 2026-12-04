<script setup lang="ts">
import { REQUEST_BADGES, type AccessRequest } from '~/composables/usePartners'

const ERRORS: Record<string, string> = {
  user_exists: 'already has an account.',
  invite_pending: 'already has a pending invite.',
  request_not_pending: 'was already handled.',
  email_failed: "couldn't be emailed. Please try again.",
}

const emit = defineEmits<{ invited: [invite: unknown] }>()
const { listRequests, approve, dismiss } = usePartners()

const requests = ref<AccessRequest[]>([])
const state = ref<'loading' | 'ready' | 'error'>('loading')
const busyId = ref<string | null>(null)
const status = ref('')
const pending = computed(() => requests.value.filter((r) => r.status === 'pending'))
const handled = computed(() => requests.value.filter((r) => r.status !== 'pending'))

async function load() {
  try {
    requests.value = await listRequests()
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}

onMounted(load)

async function act(request: AccessRequest, action: 'approve' | 'dismiss') {
  busyId.value = request.id
  status.value = ''
  try {
    if (action === 'approve') {
      emit('invited', await approve(request.id))
      status.value = `Invite sent to ${request.email}.`
    } else {
      await dismiss(request.id)
      status.value = `Dismissed ${request.name}'s request.`
    }
    await load()
  } catch (err) {
    const detail = errorDetail(err)
    status.value = detail && ERRORS[detail] ? `${request.email} ${ERRORS[detail]}` : UNEXPECTED_ERROR
    if (detail === 'request_not_pending') await load()
  } finally {
    busyId.value = null
  }
}

function formatDate(value: string) {
  return new Date(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}
</script>

<template>
  <section class="mt-8" aria-labelledby="requests-heading">
    <h2 id="requests-heading" class="text-lg font-semibold text-highlighted">Access requests</h2>
    <p class="mt-1 text-sm" aria-live="polite">{{ status }}</p>
    <p v-if="state === 'loading'" class="mt-2 text-sm text-muted">Loading...</p>
    <p v-else-if="state === 'error'" role="alert" class="mt-2 text-sm text-error">{{ UNEXPECTED_ERROR }}</p>
    <p v-else-if="requests.length === 0" class="mt-2 text-sm text-muted">No access requests yet</p>
    <UCard v-else class="mt-2" :ui="{ body: 'p-0 sm:p-0' }">
      <ul class="divide-y divide-default">
        <li v-for="request in [...pending, ...handled]" :key="request.id" class="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div>
            <p class="font-medium text-highlighted">{{ request.name }}</p>
            <p class="text-sm text-muted">{{ request.email }} · {{ request.phone }} · {{ formatDate(request.created_at) }}</p>
          </div>
          <div class="flex items-center gap-2">
            <template v-if="request.status === 'pending'">
              <UButton size="sm" label="Approve" :disabled="busyId === request.id" :aria-label="`Approve ${request.name}`" @click="act(request, 'approve')" />
              <UButton size="sm" color="neutral" variant="outline" label="Dismiss" :disabled="busyId === request.id" :aria-label="`Dismiss ${request.name}`" @click="act(request, 'dismiss')" />
            </template>
            <UBadge v-else :color="REQUEST_BADGES[request.status]" variant="subtle" :label="request.status" />
          </div>
        </li>
      </ul>
    </UCard>
  </section>
</template>
