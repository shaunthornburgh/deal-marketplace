<script setup lang="ts">
import { typeBadgeLabel } from '~/composables/useDeals'
import { describeLocation, type MyRequirements } from '~/composables/usePartners'

const { myRequirements } = usePartners()
const data = ref<MyRequirements | null>(null)
const state = ref<'loading' | 'ready' | 'no-partner' | 'error'>('loading')

onMounted(async () => {
  try {
    data.value = await myRequirements()
    state.value = 'ready'
  } catch (err) {
    state.value = errorStatus(err) === 404 && errorDetail(err) === 'no_partner' ? 'no-partner' : 'error'
  }
})
</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8">
    <h1 class="text-2xl font-semibold text-highlighted">My requirements</h1>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-muted">Loading...</p>
    <p v-else-if="state === 'error'" class="mt-6 text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>
    <UCard v-else-if="state === 'no-partner'" class="mt-6">
      <p>You were invited by the Deal Marketplace team, so you see all available deals.</p>
    </UCard>
    <UCard v-else-if="data" class="mt-6">
      <p class="text-sm text-muted">
        Set by {{ data.partner_display_name }}. You see deals that match these and {{ data.partner_display_name }}'s specialisms.
      </p>
      <dl class="mt-4 grid gap-4 border-t border-default pt-4 text-sm md:grid-cols-2">
        <div>
          <dt class="text-muted">Property types</dt>
          <dd class="mt-1">
            <ul v-if="data.requirements.property_type_tags.length" class="flex flex-wrap gap-1" aria-label="Property types">
              <li v-for="tag in data.requirements.property_type_tags" :key="tag">
                <UBadge color="neutral" variant="outline" :label="typeBadgeLabel(tag, data.requirements.pd_subtypes)" />
              </li>
            </ul>
            <span v-else>Any property type</span>
          </dd>
        </div>
        <div>
          <dt class="text-muted">Location</dt>
          <dd class="mt-1">{{ describeLocation(data.requirements, 'Any location') }}</dd>
        </div>
      </dl>
    </UCard>
  </main>
</template>
