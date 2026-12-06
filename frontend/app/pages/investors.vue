<script setup lang="ts">
import { describeLocation, describeTypes, type InvestorRequirements, type LinkedInvestor } from '~/composables/usePartners'

const { myInvestors, updateInvestorRequirements } = usePartners()
const investors = ref<LinkedInvestor[]>([])
const state = ref<'loading' | 'ready' | 'error'>('loading')
const dateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium' })

onMounted(async () => {
  try {
    investors.value = await myInvestors()
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
})

async function saveRequirements(investor: LinkedInvestor, body: Partial<InvestorRequirements>) {
  const updated = await updateInvestorRequirements(investor.user_id, body)
  Object.assign(investor, updated)
  return updated.requirements
}
</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8">
    <h1 class="text-2xl font-semibold text-highlighted">Investors</h1>
    <p class="mt-1 text-sm text-muted">Investors linked to you. Their requirements narrow the deals they see, within your specialisms.</p>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-muted">Loading investors...</p>
    <p v-else-if="state === 'error'" class="mt-6 text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>
    <UCard v-else-if="investors.length === 0" class="mt-6 text-center">
      <p>No investors are linked to you yet.</p>
      <UButton to="/invites" variant="link" class="mt-2" label="Invite an investor" />
    </UCard>
    <ul v-else class="mt-6 grid gap-4">
      <li v-for="investor in investors" :key="investor.user_id">
        <UCard>
          <section :aria-labelledby="`investor-${investor.user_id}`">
            <header class="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <div class="min-w-0">
                <h2 :id="`investor-${investor.user_id}`" class="font-semibold text-highlighted">{{ investor.name }}</h2>
                <p class="break-all text-sm text-muted">{{ investor.email }}</p>
              </div>
              <p class="text-sm text-muted">Linked {{ dateFormat.format(new Date(investor.linked_at)) }}</p>
            </header>
            <dl class="mt-4 grid gap-4 border-t border-default pt-4 text-sm md:grid-cols-2">
              <div>
                <dt class="text-muted">Property types</dt>
                <dd class="mt-1">{{ describeTypes(investor.requirements, 'Any property type') }}</dd>
              </div>
              <div>
                <dt class="text-muted">Location</dt>
                <dd class="mt-1">{{ describeLocation(investor.requirements, 'Any location') }}</dd>
              </div>
            </dl>
            <details class="mt-4">
              <summary class="cursor-pointer text-sm font-medium text-primary underline">Edit requirements</summary>
              <CriteriaEditor
                :id="investor.user_id"
                :criteria="investor.requirements"
                :save="(body) => saveRequirements(investor, body)"
                :allow-uk-wide="false"
                noun="requirements"
                types-legend="Property types (none = any)"
                cleared-message="Requirements cleared. This investor sees all your matching deals."
              />
            </details>
          </section>
        </UCard>
      </li>
    </ul>
  </main>
</template>
