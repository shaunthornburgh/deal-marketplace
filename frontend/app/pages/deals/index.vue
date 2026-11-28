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

function clearFilters() {
  navigateTo({ path: '/deals' })
}
</script>

<template>
  <main class="mx-auto max-w-6xl p-8">
    <div class="flex items-center justify-between gap-4">
      <div>
        <NuxtLink to="/" class="text-sm text-gray-600 underline">Home</NuxtLink>
        <h1 class="mt-2 text-2xl font-semibold">Deals</h1>
      </div>
      <NuxtLink
        v-if="isOperator"
        to="/deals/new"
        class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700"
      >
        New deal
      </NuxtLink>
    </div>

    <form class="mt-6 grid gap-4 rounded-lg bg-white p-4 shadow-sm sm:grid-cols-3 lg:grid-cols-6" @submit.prevent="applyFilters">
      <div>
        <label for="f-type" class="block text-sm font-medium">Property type</label>
        <select id="f-type" v-model="form.property_type" class="mt-1 w-full rounded-md border border-gray-300 px-2 py-2">
          <option value="">Any</option>
          <option v-for="type in PROPERTY_TYPES" :key="type" :value="type">{{ type }}</option>
        </select>
      </div>
      <div>
        <label for="f-min-price" class="block text-sm font-medium">Min price (£)</label>
        <input id="f-min-price" v-model="form.min_price" type="number" min="0" step="1" class="mt-1 w-full rounded-md border border-gray-300 px-2 py-2">
      </div>
      <div>
        <label for="f-max-price" class="block text-sm font-medium">Max price (£)</label>
        <input id="f-max-price" v-model="form.max_price" type="number" min="0" step="1" class="mt-1 w-full rounded-md border border-gray-300 px-2 py-2">
      </div>
      <div>
        <label for="f-yield" class="block text-sm font-medium">Min yield (%)</label>
        <input id="f-yield" v-model="form.min_yield" type="number" min="0" max="100" step="0.01" class="mt-1 w-full rounded-md border border-gray-300 px-2 py-2">
      </div>
      <div>
        <label for="f-status" class="block text-sm font-medium">Status</label>
        <select id="f-status" v-model="form.status" class="mt-1 w-full rounded-md border border-gray-300 px-2 py-2">
          <option value="">Any</option>
          <option value="available">Available</option>
          <option value="reserved">Reserved</option>
          <option value="sold">Sold</option>
        </select>
      </div>
      <div>
        <label for="f-outcode" class="block text-sm font-medium">Outcode starts with</label>
        <input id="f-outcode" v-model="form.outcode" type="text" maxlength="4" placeholder="e.g. M1" class="mt-1 w-full rounded-md border border-gray-300 px-2 py-2 uppercase">
      </div>
      <div class="flex gap-2 sm:col-span-3 lg:col-span-6">
        <button type="submit" class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700">Apply filters</button>
        <button type="button" class="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium hover:bg-gray-100" @click="clearFilters">Clear</button>
      </div>
    </form>

    <section class="mt-6" aria-live="polite">
      <p v-if="state === 'loading'" class="text-sm text-gray-600">Loading deals...</p>
      <p v-else-if="state === 'invalid'" role="alert" class="text-sm text-red-600">Some filter values are invalid. Check them and try again.</p>
      <p v-else-if="state === 'error'" role="alert" class="text-sm text-red-600">{{ UNEXPECTED_ERROR }}</p>
      <div v-else-if="deals.length === 0" class="rounded-lg bg-white p-8 text-center shadow-sm">
        <template v-if="hasFilters">
          <p>No deals match these filters</p>
          <button type="button" class="mt-3 text-sm font-medium underline" @click="clearFilters">Clear</button>
        </template>
        <p v-else>No deals yet</p>
      </div>
      <ul v-else class="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        <li v-for="deal in deals" :key="deal.id">
          <NuxtLink :to="`/deals/${deal.id}`" class="block overflow-hidden rounded-lg bg-white shadow-sm hover:shadow-md">
            <img
              v-if="deal.photos[0]"
              :src="photoSrc(deal.photos[0])"
              :alt="`${deal.title} photo 1`"
              loading="lazy"
              class="h-44 w-full object-cover"
            >
            <div v-else class="flex h-44 items-center justify-center bg-gray-100 text-sm text-gray-500">No photo</div>
            <div class="p-4">
              <div class="flex items-start justify-between gap-2">
                <h2 class="font-semibold">{{ deal.title }}</h2>
                <span class="shrink-0 rounded-full px-2 py-0.5 text-xs font-medium" :class="STATUS_BADGES[deal.status]">{{ deal.status }}</span>
              </div>
              <p class="mt-2 text-lg font-semibold">{{ formatPrice(deal.price_pence) }}</p>
              <p class="text-sm text-gray-600">Yield {{ deal.yield_pct }}% · {{ deal.outcode }}</p>
              <p v-if="deal.reservation" class="text-sm text-amber-800">
                {{ deal.reservation.is_mine ? 'Your reservation' : 'Back in' }} · {{ formatTimeLeft(Math.max(0, timeUntil(deal.reservation.expires_at))) }}{{ deal.reservation.is_mine ? ' left' : '' }}
              </p>
              <ul class="mt-3 flex flex-wrap gap-1" aria-label="Property types">
                <li v-for="tag in deal.property_type_tags" :key="tag" class="rounded bg-gray-100 px-2 py-0.5 text-xs">{{ tag }}</li>
              </ul>
            </div>
          </NuxtLink>
        </li>
      </ul>
    </section>
  </main>
</template>
