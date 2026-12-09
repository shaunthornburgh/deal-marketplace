<script setup lang="ts">
import { formatPrice } from '~/composables/useDeals'
import type { PartnerDashboard } from '~/composables/usePartners'

// Partner home (feature 12): invite tools, recommended deals, referred buyers and attributed deals.
// The fee-share summary waits for feature 11, which records fees.
const KIND_LABELS = { recommend: 'Recommended', send: 'Sent' } as const
const SOURCE_LABELS = { landing_page: 'Landing page', invite: 'Invite', recommend_send: 'Sent deal' } as const

const { dashboard } = usePartners()
const data = ref<PartnerDashboard | null>(null)
const state = ref<'loading' | 'ready' | 'error'>('loading')
const dateFormat = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

function formatDate(value: string) {
  return dateFormat.format(new Date(value))
}

onMounted(async () => {
  try {
    data.value = await dashboard()
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
})
</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8">
    <h1 class="text-2xl font-semibold text-highlighted">Dashboard</h1>

    <InviteTools />

    <p v-if="state === 'loading'" class="mt-6 text-sm text-muted">Loading your dashboard...</p>
    <p v-else-if="state === 'error'" class="mt-6 text-sm text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>
    <template v-else-if="data">
      <UCard class="mt-6">
        <section aria-labelledby="dash-recommendations-heading">
          <h2 id="dash-recommendations-heading" class="text-lg font-semibold text-highlighted">Recommended deals</h2>
          <dl class="mt-3 grid grid-cols-3 gap-4 text-sm">
            <div>
              <dt class="text-toned">Recommended</dt>
              <dd class="text-xl font-semibold text-highlighted">{{ data.recommendations.recommended }}</dd>
            </div>
            <div>
              <dt class="text-toned">Sent</dt>
              <dd class="text-xl font-semibold text-highlighted">{{ data.recommendations.sent }}</dd>
            </div>
            <div>
              <dt class="text-toned">Joined</dt>
              <dd class="text-xl font-semibold text-highlighted">{{ data.recommendations.joined }}</dd>
            </div>
          </dl>
          <p v-if="!data.recommendations.recent.length" class="mt-4 text-sm text-toned">
            You haven't recommended or sent any deals yet.
          </p>
          <ul v-else class="mt-4 divide-y divide-default">
            <li
              v-for="item in data.recommendations.recent"
              :key="`${item.kind}-${item.deal_id}-${item.created_at}`"
              class="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2"
            >
              <div class="min-w-0">
                <p class="font-medium text-highlighted">{{ item.deal_title }}</p>
                <p class="break-all text-sm text-toned">
                  {{ KIND_LABELS[item.kind] }} to {{ item.recipient }}
                </p>
              </div>
              <p class="flex items-center gap-2 text-sm text-toned">
                <UBadge v-if="item.joined" color="success" variant="subtle" label="Joined" />
                {{ formatDate(item.created_at) }}
              </p>
            </li>
          </ul>
        </section>
      </UCard>

      <UCard class="mt-6">
        <section aria-labelledby="dash-buyers-heading">
          <h2 id="dash-buyers-heading" class="text-lg font-semibold text-highlighted">Referred buyers</h2>
          <dl class="mt-3 grid grid-cols-2 gap-4 text-sm">
            <div>
              <dt class="text-toned">Linked to you</dt>
              <dd class="text-xl font-semibold text-highlighted">{{ data.referred_buyers.total }}</dd>
            </div>
            <div>
              <dt class="text-toned">Last 30 days</dt>
              <dd class="text-xl font-semibold text-highlighted">{{ data.referred_buyers.last_30_days }}</dd>
            </div>
          </dl>
          <div v-if="!data.referred_buyers.recent.length" class="mt-4 text-sm text-toned">
            <p>No investors are linked to you yet.</p>
            <UButton to="/invites" variant="link" class="mt-1 px-0" label="Invite an investor" />
          </div>
          <template v-else>
            <ul class="mt-4 divide-y divide-default">
              <li
                v-for="buyer in data.referred_buyers.recent"
                :key="buyer.user_id"
                class="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2"
              >
                <div class="min-w-0">
                  <p class="font-medium text-highlighted">{{ buyer.name }}</p>
                  <p class="break-all text-sm text-toned">{{ buyer.email }}</p>
                </div>
                <p class="text-sm text-toned">{{ SOURCE_LABELS[buyer.source] }} · {{ formatDate(buyer.linked_at) }}</p>
              </li>
            </ul>
            <UButton to="/investors" variant="link" class="mt-2 px-0" label="See all your investors" />
          </template>
        </section>
      </UCard>

      <UCard class="mt-6">
        <section aria-labelledby="dash-deals-heading">
          <h2 id="dash-deals-heading" class="text-lg font-semibold text-highlighted">Attributed deals</h2>
          <p class="mt-1 text-sm text-toned">Deals sold to investors linked to you: {{ data.attributed_deals.total }}</p>
          <p v-if="!data.attributed_deals.deals.length" class="mt-4 text-sm text-toned">
            None of your investors has bought a deal yet.
          </p>
          <ul v-else class="mt-4 divide-y divide-default">
            <li
              v-for="deal in data.attributed_deals.deals"
              :key="deal.deal_id"
              class="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2"
            >
              <div class="min-w-0">
                <p class="font-medium text-highlighted">{{ deal.title }}</p>
                <p class="text-sm text-toned">Bought by {{ deal.buyer_name }}</p>
              </div>
              <p class="text-sm text-toned">{{ formatPrice(deal.price_pence) }} · sold {{ formatDate(deal.sold_at) }}</p>
            </li>
          </ul>
        </section>
      </UCard>
    </template>
  </main>
</template>
