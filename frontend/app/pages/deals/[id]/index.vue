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
  <main class="mx-auto max-w-4xl p-8">
    <NuxtLink to="/deals" class="text-sm text-gray-600 underline">All deals</NuxtLink>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-gray-600" aria-live="polite">Loading deal...</p>
    <p v-else-if="state === 'not-found'" class="mt-6" role="alert">
      Deal not found. <NuxtLink to="/deals" class="font-medium underline">Back to deals</NuxtLink>
    </p>
    <p v-else-if="state === 'error'" class="mt-6 text-red-600" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <article v-else-if="deal" class="mt-4">
      <div class="flex flex-wrap items-start justify-between gap-4">
        <h1 class="text-2xl font-semibold">{{ deal.title }}</h1>
        <div v-if="isOperator" class="flex gap-2">
          <NuxtLink :to="`/deals/${deal.id}/edit`" class="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium hover:bg-gray-100">Edit</NuxtLink>
          <button type="button" class="rounded-md border border-red-300 bg-white px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50" @click="confirming = true">Delete</button>
        </div>
      </div>

      <div v-if="confirming" class="mt-4 rounded-lg border border-red-200 bg-red-50 p-4" role="alertdialog" aria-labelledby="confirm-title">
        <p id="confirm-title" class="font-medium">Delete this deal and its photos? This can't be undone.</p>
        <div class="mt-3 flex gap-2">
          <button type="button" class="rounded-md bg-red-700 px-4 py-2 text-sm font-medium text-white hover:bg-red-600 disabled:opacity-50" :disabled="deleting" @click="confirmDelete">
            {{ deleting ? 'Deleting...' : 'Delete deal' }}
          </button>
          <button type="button" class="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium" :disabled="deleting" @click="confirming = false">Cancel</button>
        </div>
        <p v-if="deleteError" role="alert" class="mt-2 text-sm text-red-700">{{ deleteError }}</p>
      </div>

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
      <div v-else class="mt-6 flex h-40 items-center justify-center rounded-lg bg-gray-100 text-sm text-gray-500">No photos</div>

      <ReservationPanel :deal="deal" @changed="load" />

      <dl class="mt-6 grid gap-4 rounded-lg bg-white p-6 shadow-sm sm:grid-cols-3">
        <div>
          <dt class="text-sm text-gray-600">Price</dt>
          <dd class="text-xl font-semibold">{{ formatPrice(deal.price_pence) }}</dd>
        </div>
        <div>
          <dt class="text-sm text-gray-600">Yield</dt>
          <dd class="text-xl font-semibold">{{ deal.yield_pct }}%</dd>
        </div>
        <div>
          <dt class="text-sm text-gray-600">Status</dt>
          <dd><span class="rounded-full px-2 py-0.5 text-sm font-medium" :class="STATUS_BADGES[deal.status]">{{ deal.status }}</span></dd>
        </div>
        <div>
          <dt class="text-sm text-gray-600">Property types</dt>
          <dd class="mt-1 flex flex-wrap gap-1">
            <span v-for="tag in deal.property_type_tags" :key="tag" class="rounded bg-gray-100 px-2 py-0.5 text-xs">{{ tag }}</span>
          </dd>
        </div>
        <div>
          <dt class="text-sm text-gray-600">Location</dt>
          <dd>
            {{ deal.outcode }}
            <span v-if="deal.lat !== null && deal.lng !== null" class="text-sm text-gray-600">({{ deal.lat }}, {{ deal.lng }})</span>
          </dd>
        </div>
        <div v-if="isOperator && deal.source_reference">
          <dt class="text-sm text-gray-600">Source reference</dt>
          <dd>{{ deal.source_reference }}</dd>
        </div>
      </dl>

      <section class="mt-6 rounded-lg bg-white p-6 shadow-sm" aria-labelledby="analysis-heading">
        <h2 id="analysis-heading" class="font-semibold">Analysis summary</h2>
        <p v-if="deal.analysis_summary" class="mt-2 whitespace-pre-line text-gray-800">{{ deal.analysis_summary }}</p>
        <p v-else class="mt-2 text-sm text-gray-600">No analysis summary yet.</p>
      </section>
    </article>
  </main>
</template>
