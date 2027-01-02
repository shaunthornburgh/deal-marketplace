<script setup lang="ts">
import { STATUS_BADGES, formatPrice, typeBadgeLabel, type DealDetail } from '~/composables/useDeals'

const route = useRoute()
const { user } = useAuth()
const { get, remove, photoSrc } = useDeals()
const isOperator = computed(() => user.value?.role === 'operator')
const isPartner = computed(() => user.value?.role === 'partner')
const id = String(route.params.id)

const deal = ref<DealDetail | null>(null)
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
      <section aria-label="Deal overview" class="grid gap-6 lg:grid-cols-12">
        <div class="lg:col-span-5">
          <div class="relative aspect-[4/3] overflow-hidden rounded-lg bg-elevated">
            <img
              v-if="deal.photos[0]"
              :src="photoSrc(deal.photos[0])"
              :alt="`${deal.title} photo 1`"
              loading="lazy"
              class="size-full object-cover"
            >
            <div v-else class="flex size-full items-center justify-center text-sm text-toned">No photos</div>
            <!-- Opaque badges so they stay readable over any photo. -->
            <ul v-if="deal.property_type_tags.length" class="absolute inset-x-3 top-3 flex flex-wrap gap-1" aria-label="Property types">
              <li v-for="tag in deal.property_type_tags" :key="tag">
                <UBadge color="neutral" variant="outline" class="bg-default" :label="typeBadgeLabel(tag, deal.pd_subtype)" />
              </li>
            </ul>
          </div>
          <div v-if="deal.photos.length > 1" class="mt-2 grid grid-cols-4 gap-2">
            <img
              v-for="(photo, index) in deal.photos.slice(1)"
              :key="photo.id"
              :src="photoSrc(photo)"
              :alt="`${deal.title} photo ${index + 2}`"
              loading="lazy"
              class="aspect-square w-full rounded-md object-cover"
            >
          </div>
        </div>

        <div class="flex flex-col gap-4 lg:col-span-7">
          <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-sm text-muted tabular-nums">
            <p>{{ deal.outcode }}</p>
            <p v-if="isOperator && (deal.source_reference || deal.origin === 'agent')">
              <span v-if="deal.source_reference">Ref {{ deal.source_reference }}</span>
              <span v-if="deal.origin === 'agent'"><span v-if="deal.source_reference" aria-hidden="true"> · </span>Added by agent</span>
            </p>
          </div>

          <div class="flex flex-wrap items-start justify-between gap-4">
            <h1 class="text-2xl font-semibold text-highlighted">{{ deal.title }}</h1>
            <div v-if="isOperator" class="flex gap-2">
              <UButton :to="`/deals/${deal.id}/edit`" color="neutral" variant="outline" label="Edit" />
              <UButton color="error" variant="outline" label="Delete" @click="confirming = true" />
            </div>
          </div>

          <div v-if="deal.recommendation" class="space-y-2">
            <UBadge color="primary" variant="subtle" icon="i-lucide-thumbs-up" :label="`Recommended by ${deal.recommendation.partner_name}`" />
            <blockquote
              v-if="deal.recommendation.note"
              class="whitespace-pre-line border-s-4 border-primary ps-3 text-default"
            >{{ deal.recommendation.note }}</blockquote>
          </div>

          <UAlert
            v-if="confirming"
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

          <section aria-labelledby="analysis-heading">
            <h2 id="analysis-heading" class="text-sm font-medium text-muted">Analysis summary</h2>
            <p v-if="deal.analysis_summary" class="mt-1 whitespace-pre-line text-default">{{ deal.analysis_summary }}</p>
            <p v-else class="mt-1 text-sm text-muted">No analysis summary yet.</p>
          </section>
        </div>
      </section>

      <section aria-label="Headline metrics" class="mt-6 grid gap-4 sm:grid-cols-3">
        <UCard>
          <dl>
            <dt class="text-sm text-muted">Asking price</dt>
            <dd class="mt-1 text-2xl font-semibold text-highlighted tabular-nums">{{ formatPrice(deal.price_pence) }}</dd>
          </dl>
        </UCard>
        <UCard>
          <dl>
            <dt class="text-sm text-muted">Yield</dt>
            <dd v-if="deal.yield_pct !== null" class="mt-1 text-2xl font-semibold text-primary tabular-nums">{{ deal.yield_pct }}%</dd>
            <dd v-else class="mt-1 text-base text-muted">Yield not provided</dd>
          </dl>
        </UCard>
        <UCard>
          <dl>
            <dt class="text-sm text-muted">Status</dt>
            <dd class="mt-2"><UBadge :color="STATUS_BADGES[deal.status]" variant="subtle" size="lg" :label="deal.status" /></dd>
          </dl>
        </UCard>
      </section>

      <DealScenarios v-if="deal.analysis" :analysis="deal.analysis" :deal-id="deal.id" class="mt-6" />

      <ReservationPanel :deal="deal" @changed="load" />
      <RecommendPanel v-if="isPartner && deal.status !== 'sold'" :deal-id="deal.id" />
    </article>
  </main>
</template>
