<script setup lang="ts">
import { PROPERTY_TYPES, STATUS_BADGES, formatPrice, formatTimeLeft, timeUntil, type Deal, type DealQuery } from '~/composables/useDeals'

const FILTER_KEYS = ['property_type', 'min_price', 'max_price', 'min_yield', 'status', 'outcode'] as const
type FilterKey = (typeof FILTER_KEYS)[number]

const route = useRoute()
const { user } = useAuth()
const { list, photoSrc } = useDeals()
const isOperator = computed(() => user.value?.role === 'operator')

const form = reactive<Record<FilterKey, string | number>>(Object.fromEntries(FILTER_KEYS.map((k) => [k, ''])) as Record<FilterKey, string | number>)
const deals = ref<Deal[]>([])
const state = ref<'loading' | 'ready' | 'invalid' | 'error'>('loading')
const hasFilters = computed(() => FILTER_KEYS.some((key) => typeof route.query[key] === 'string' && route.query[key] !== ''))

function toApiQuery(query: typeof route.query): DealQuery {
  const result: DealQuery = {}
  for (const key of FILTER_KEYS) {
    const value = query[key]
    if (typeof value !== 'string' || value === '') continue
    if (key === 'min_price' || key === 'max_price') {
      result[`${key}_pence`] = Math.round(Number(value) * 100)
    } else {
      result[key] = value
    }
  }
  return result
}

async function load() {
  for (const key of FILTER_KEYS) {
    const value = route.query[key]
    form[key] = typeof value === 'string' ? value : ''
  }
  state.value = 'loading'
  try {
    deals.value = await list(toApiQuery(route.query))
    state.value = 'ready'
  } catch (err) {
    state.value = errorStatus(err) === 422 ? 'invalid' : 'error'
  }
}

watch(() => route.query, load, { immediate: true })

function applyFilters() {
  // Number inputs bound with v-model hold numbers, so stringify before trimming.
  const entries = FILTER_KEYS.map((key) => [key, String(form[key] ?? '').trim()] as const)
  const query = Object.fromEntries(entries.filter(([, value]) => value !== ''))
  navigateTo({ path: '/deals', query })
}

// Select items cannot use an empty value, so "Any" maps to the empty filter string.
const ANY = 'any'
const TYPE_ITEMS = [{ label: 'Any', value: ANY }, ...PROPERTY_TYPES.map((type) => ({ label: type, value: type }))]
const STATUS_ITEMS = [
  { label: 'Any', value: ANY },
  { label: 'Available', value: 'available' },
  { label: 'Reserved', value: 'reserved' },
  { label: 'Sold', value: 'sold' },
]
function anySelect(key: 'property_type' | 'status') {
  return computed({
    get: () => (String(form[key] ?? '') || ANY),
    set: (value: string) => {
      form[key] = value === ANY ? '' : value
    },
  })
}
const typeModel = anySelect('property_type')
const statusModel = anySelect('status')

function clearFilters() {
  navigateTo({ path: '/deals' })
}
</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8">
    <div class="flex items-end justify-between gap-4">
      <div>
        <UButton to="/" variant="link" color="neutral" class="px-0" label="Home" />
        <h1 class="mt-2 text-2xl font-semibold text-highlighted">Deals</h1>
      </div>
      <UButton v-if="isOperator" to="/deals/new" label="New deal" />
    </div>

    <UCard class="mt-6">
      <form class="grid gap-4 sm:grid-cols-3 lg:grid-cols-6" @submit.prevent="applyFilters">
        <UFormField label="Property type" name="property_type">
          <USelect v-model="typeModel" :items="TYPE_ITEMS" class="w-full" />
        </UFormField>
        <UFormField label="Min price (£)" name="min_price">
          <UInput v-model="form.min_price" type="number" :min="0" :step="1" class="w-full" />
        </UFormField>
        <UFormField label="Max price (£)" name="max_price">
          <UInput v-model="form.max_price" type="number" :min="0" :step="1" class="w-full" />
        </UFormField>
        <UFormField label="Min yield (%)" name="min_yield">
          <UInput v-model="form.min_yield" type="number" :min="0" :max="100" :step="0.01" class="w-full" />
        </UFormField>
        <UFormField label="Status" name="status">
          <USelect v-model="statusModel" :items="STATUS_ITEMS" class="w-full" />
        </UFormField>
        <UFormField label="Outcode starts with" name="outcode">
          <UInput v-model="form.outcode" type="text" :maxlength="4" placeholder="e.g. M1" class="w-full" :ui="{ base: 'uppercase' }" />
        </UFormField>
        <div class="flex gap-2 sm:col-span-3 lg:col-span-6">
          <UButton type="submit" label="Apply filters" />
          <UButton color="neutral" variant="outline" label="Clear" @click="clearFilters" />
        </div>
      </form>
    </UCard>

    <section class="mt-6" aria-live="polite">
      <p v-if="state === 'loading'" class="text-sm text-muted">Loading deals...</p>
      <p v-else-if="state === 'invalid'" role="alert" class="text-sm text-error">Some filter values are invalid. Check them and try again.</p>
      <p v-else-if="state === 'error'" role="alert" class="text-sm text-error">{{ UNEXPECTED_ERROR }}</p>
      <UCard v-else-if="deals.length === 0" class="text-center">
        <template v-if="hasFilters">
          <p>No deals match these filters</p>
          <UButton variant="link" class="mt-2" label="Clear" @click="clearFilters" />
        </template>
        <p v-else>No deals yet</p>
      </UCard>
      <ul v-else class="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        <li v-for="deal in deals" :key="deal.id">
          <NuxtLink :to="`/deals/${deal.id}`" class="block h-full rounded-lg focus-visible:outline-2 focus-visible:outline-primary">
            <UCard class="h-full transition hover:ring-accented" :ui="{ body: 'p-0 sm:p-0' }">
              <img
                v-if="deal.photos[0]"
                :src="photoSrc(deal.photos[0])"
                :alt="`${deal.title} photo 1`"
                loading="lazy"
                class="h-44 w-full rounded-t-lg object-cover"
              >
              <div v-else class="flex h-44 items-center justify-center rounded-t-lg bg-elevated text-sm text-muted">No photo</div>
              <div class="p-4">
                <div class="flex items-start justify-between gap-2">
                  <h2 class="font-semibold text-highlighted">{{ deal.title }}</h2>
                  <UBadge class="shrink-0" :color="STATUS_BADGES[deal.status]" variant="subtle" :label="deal.status" />
                </div>
                <p class="mt-2 text-lg font-semibold text-highlighted">{{ formatPrice(deal.price_pence) }}</p>
                <p class="text-sm text-muted">Yield {{ deal.yield_pct }}% · {{ deal.outcode }}</p>
                <p v-if="deal.reservation" class="text-sm text-warning">
                  {{ deal.reservation.is_mine ? 'Your reservation' : 'Back in' }} · {{ formatTimeLeft(Math.max(0, timeUntil(deal.reservation.expires_at))) }}{{ deal.reservation.is_mine ? ' left' : '' }}
                </p>
                <ul class="mt-3 flex flex-wrap gap-1" aria-label="Property types">
                  <li v-for="tag in deal.property_type_tags" :key="tag">
                    <UBadge color="neutral" variant="soft" size="sm" :label="tag" />
                  </li>
                </ul>
              </div>
            </UCard>
          </NuxtLink>
        </li>
      </ul>
    </section>
  </main>
</template>
