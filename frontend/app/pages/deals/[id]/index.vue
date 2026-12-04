<script setup lang="ts">
import { STATUS_BADGES, formatPrice, type Deal } from '~/composables/useDeals'

const route = useRoute()
const { user } = useAuth()
const { get, remove, photoSrc } = useDeals()
const isOperator = computed(() => user.value?.role === 'operator')
const id = String(route.params.id)

const deal = ref<Deal | null>(null)
const state = ref<'loading' | 'ready' | 'not-found' | 'error'>('loading')
const confirming = ref(false)
const deleting = ref(false)
const deleteError = ref('')

async function load() {
  try {
    deal.value = await get(id)
    state.value = 'ready'
  } catch (err) {
    const status = errorStatus(err)
    state.value = status === 404 || status === 422 ? 'not-found' : 'error'
  }
}

onMounted(load)

async function confirmDelete() {
  deleting.value = true
  deleteError.value = ''
  try {
    await remove(id)
    await navigateTo('/deals')
  } catch (err) {
    deleteError.value = errorDetail(err) === 'deal_locked' ? "Reserved or sold deals can't be deleted." : UNEXPECTED_ERROR
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8">
    <UButton to="/deals" variant="link" color="neutral" class="px-0" label="All deals" />

    <p v-if="state === 'loading'" class="mt-6 text-sm text-muted">Loading deal...</p>
    <p v-else-if="state === 'not-found'" class="mt-6" role="alert">
      Deal not found. <ULink to="/deals" class="font-medium underline">Back to deals</ULink>
    </p>
    <p v-else-if="state === 'error'" class="mt-6 text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <article v-else-if="deal" class="mt-4">
      <div class="flex flex-wrap items-start justify-between gap-4">
        <h1 class="text-2xl font-semibold text-highlighted">{{ deal.title }}</h1>
        <div v-if="isOperator" class="flex gap-2">
          <UButton :to="`/deals/${deal.id}/edit`" color="neutral" variant="outline" label="Edit" />
          <UButton color="error" variant="outline" label="Delete" @click="confirming = true" />
        </div>
      </div>

      <UAlert
        v-if="confirming"
        class="mt-4"
        color="error"
        variant="subtle"
        role="alertdialog"
        aria-labelledby="confirm-title"
      >
        <template #title>
          <span id="confirm-title">Delete this deal and its photos? This can't be undone.</span>
        </template>
        <template #description>
          <div class="mt-2 flex gap-2">
            <UButton color="error" :loading="deleting" :label="deleting ? 'Deleting...' : 'Delete deal'" @click="confirmDelete" />
            <UButton color="neutral" variant="outline" label="Cancel" :disabled="deleting" @click="confirming = false" />
          </div>
          <p v-if="deleteError" role="alert" class="mt-2 text-sm">{{ deleteError }}</p>
        </template>
      </UAlert>

      <div v-if="deal.photos.length" class="mt-6 grid gap-3 sm:grid-cols-2">
        <img
          v-for="(photo, index) in deal.photos"
          :key="photo.id"
          :src="photoSrc(photo)"
          :alt="`${deal.title} photo ${index + 1}`"
          loading="lazy"
          class="h-56 w-full rounded-lg object-cover"
        >
      </div>
      <div v-else class="mt-6 flex h-40 items-center justify-center rounded-lg bg-elevated text-sm text-toned">No photos</div>

      <ReservationPanel :deal="deal" @changed="load" />

      <UCard class="mt-6">
        <dl class="grid gap-4 sm:grid-cols-3">
          <div>
            <dt class="text-sm text-muted">Price</dt>
            <dd class="text-xl font-semibold text-highlighted">{{ formatPrice(deal.price_pence) }}</dd>
          </div>
          <div>
            <dt class="text-sm text-muted">Yield</dt>
            <dd class="text-xl font-semibold text-highlighted">{{ deal.yield_pct }}%</dd>
          </div>
          <div>
            <dt class="text-sm text-muted">Status</dt>
            <dd><UBadge :color="STATUS_BADGES[deal.status]" variant="subtle" :label="deal.status" /></dd>
          </div>
          <div>
            <dt class="text-sm text-muted">Property types</dt>
            <dd class="mt-1 flex flex-wrap gap-1">
              <UBadge v-for="tag in deal.property_type_tags" :key="tag" color="neutral" variant="soft" size="sm" :label="tag" />
            </dd>
          </div>
          <div>
            <dt class="text-sm text-muted">Location</dt>
            <dd>
              {{ deal.outcode }}
              <span v-if="deal.lat !== null && deal.lng !== null" class="text-sm text-muted">({{ deal.lat }}, {{ deal.lng }})</span>
            </dd>
          </div>
          <div v-if="isOperator && deal.source_reference">
            <dt class="text-sm text-muted">Source reference</dt>
            <dd>{{ deal.source_reference }}</dd>
          </div>
        </dl>
      </UCard>

      <UCard class="mt-6">
        <section aria-labelledby="analysis-heading">
          <h2 id="analysis-heading" class="font-semibold text-highlighted">Analysis summary</h2>
          <p v-if="deal.analysis_summary" class="mt-2 whitespace-pre-line text-default">{{ deal.analysis_summary }}</p>
          <p v-else class="mt-2 text-sm text-muted">No analysis summary yet.</p>
        </section>
      </UCard>
    </article>
  </main>
</template>
