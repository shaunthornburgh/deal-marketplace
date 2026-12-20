<script setup lang="ts">
import { PD_SUBTYPE_ITEMS, PERMITTED_DEVELOPMENT, PROPERTY_TYPE_ITEMS, STATUS_BADGES, typeBadgeLabel, formatPrice, formatTimeLeft, timeUntil, type Deal, type DealQuery } from '~/composables/useDeals'

const FILTER_KEYS = ['property_type', 'pd_subtype', 'min_price', 'max_price', 'min_yield', 'status', 'outcode'] as const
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

// Recommended deals (feature 10) get their own section above the full list, and stay in it.
const groups = computed(() => {
  const recommended = deals.value.filter((deal) => deal.recommendation)
  if (!recommended.length) return [{ key: 'all', heading: '', deals: deals.value }]
  return [
    { key: 'recommended', heading: 'Recommended for you', deals: recommended },
    { key: 'all', heading: 'All deals', deals: deals.value },
  ]
})

function applyFilters() {
  // Number inputs bound with v-model hold numbers, so stringify before trimming.
  // A PD subtype filter only applies while the type filter is Permitted Development.
  if (form.property_type !== PERMITTED_DEVELOPMENT) form.pd_subtype = ''
  const entries = FILTER_KEYS.map((key) => [key, String(form[key] ?? '').trim()] as const)
  const query = Object.fromEntries(entries.filter(([, value]) => value !== ''))
  navigateTo({ path: '/deals', query })
}

// Select items cannot use an empty value, so "Any" maps to the empty filter string.
const ANY = 'any'
const TYPE_ITEMS = [{ label: 'Any', value: ANY }, ...PROPERTY_TYPE_ITEMS]
const STATUS_ITEMS = [
  { label: 'Any', value: ANY },
  { label: 'Available', value: 'available' },
  { label: 'Reserved', value: 'reserved' },
  { label: 'Sold', value: 'sold' },
]
const SUBTYPE_ITEMS = [{ label: 'Any', value: ANY }, ...PD_SUBTYPE_ITEMS]
function anySelect(key: 'property_type' | 'pd_subtype' | 'status') {
  return computed({
    get: () => (String(form[key] ?? '') || ANY),
    set: (value: string) => {
      form[key] = value === ANY ? '' : value
    },
  })
}
const typeModel = anySelect('property_type')
const subtypeModel = anySelect('pd_subtype')
const statusModel = anySelect('status')

function clearFilters() {
  navigateTo({ path: '/deals' })
}
</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8">
    <div class="flex items-end justify-between gap-4">
      <div>
        <h1 class="text-2xl font-semibold text-highlighted">Deals</h1>
      </div>
      <UButton v-if="isOperator" to="/deals/new" label="New deal" />
    </div>

    <UCard class="mt-6">
      <form class="grid gap-4 sm:grid-cols-3 lg:grid-cols-6" @submit.prevent="applyFilters">
        <UFormField label="Property type" name="property_type">
          <USelect v-model="typeModel" :items="TYPE_ITEMS" class="w-full" :ui="{ content: 'min-w-fit' }" />
        </UFormField>
        <UFormField v-if="form.property_type === PERMITTED_DEVELOPMENT" label="PD subtype" name="pd_subtype">
          <USelect v-model="subtypeModel" :items="SUBTYPE_ITEMS" class="w-full" :ui="{ content: 'min-w-fit' }" />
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
      <div v-else class="space-y-8">
        <section
          v-for="group in groups"
          :key="group.key"
          :aria-labelledby="group.heading ? `deals-${group.key}-heading` : undefined"
        >
          <h2 v-if="group.heading" :id="`deals-${group.key}-heading`" class="mb-3 text-lg font-semibold text-highlighted">
            {{ group.heading }}
          </h2>
          <ul class="grid grid-cols-1 items-stretch gap-6 md:grid-cols-2 xl:grid-cols-3">
            <li v-for="deal in group.deals" :key="deal.id">
              <NuxtLink :to="`/deals/${deal.id}`" class="block h-full rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
                <UCard class="flex h-full flex-col overflow-hidden transition hover:ring-accented" :ui="{ body: 'flex flex-1 flex-col p-0 sm:p-0' }">
                  <div class="relative aspect-[16/10] bg-elevated">
                    <img
                      v-if="deal.photos[0]"
                      :src="photoSrc(deal.photos[0])"
                      :alt="`${deal.title} photo 1`"
                      loading="lazy"
                      class="size-full object-cover"
                    >
                    <div v-else class="flex size-full items-center justify-center text-sm text-toned">No photo</div>
                    <!-- Solid and opaque badges so they stay readable over any photo. -->
                    <div class="absolute inset-x-3 top-3 flex flex-wrap items-center gap-1">
                      <UBadge :color="STATUS_BADGES[deal.status]" variant="solid" :label="deal.status" />
                      <ul class="flex flex-wrap gap-1" aria-label="Property types">
                        <li v-for="tag in deal.property_type_tags" :key="tag">
                          <UBadge color="neutral" variant="outline" class="bg-default" :label="typeBadgeLabel(tag, deal.pd_subtype)" />
                        </li>
                      </ul>
                    </div>
                  </div>

                  <div class="flex flex-1 flex-col gap-4 p-4">
                    <header>
                      <p class="text-xs text-muted tabular-nums">{{ deal.outcode }}</p>
                      <component :is="group.heading ? 'h3' : 'h2'" class="mt-1 line-clamp-2 font-semibold text-highlighted">{{ deal.title }}</component>
                      <UBadge
                        v-if="deal.recommendation"
                        class="mt-2"
                        color="primary"
                        variant="subtle"
                        icon="i-lucide-thumbs-up"
                        :label="`Recommended by ${deal.recommendation.partner_name}`"
                      />
                    </header>

                    <dl class="grid grid-cols-2 gap-3 border-t border-default pt-3">
                      <div>
                        <dt class="text-xs text-muted">Asking</dt>
                        <dd class="font-semibold text-highlighted tabular-nums">{{ formatPrice(deal.price_pence) }}</dd>
                      </div>
                      <div>
                        <dt class="text-xs text-muted">Yield</dt>
                        <dd v-if="deal.yield_pct !== null" class="font-semibold text-primary tabular-nums">{{ deal.yield_pct }}%</dd>
                        <dd v-else class="text-muted">Yield not provided</dd>
                      </div>
                    </dl>

                    <footer class="mt-auto flex items-center justify-between gap-3 border-t border-default pt-3 text-sm">
                      <p v-if="deal.reservation" class="text-warning tabular-nums">
                        {{ deal.reservation.is_mine ? 'Your reservation' : 'Back in' }} · {{ formatTimeLeft(Math.max(0, timeUntil(deal.reservation.expires_at))) }}{{ deal.reservation.is_mine ? ' left' : '' }}
                      </p>
                      <span class="ms-auto inline-flex shrink-0 items-center gap-1 font-medium text-toned">
                        View deal
                        <UIcon name="i-lucide-arrow-right" class="size-4" aria-hidden="true" />
                      </span>
                    </footer>
                  </div>
                </UCard>
              </NuxtLink>
            </li>
          </ul>
        </section>
      </div>
    </section>
  </main>
</template>
