<script setup lang="ts">
import { describeLocation, describeTypes, type EditableCriteria, type PartnerRow } from '~/composables/usePartners'

const SLUG_ERRORS: Record<string, string> = {
  slug_taken: 'That slug is already taken.',
}

const { listPartners, updateSlug, updateCriteria } = usePartners()
const partners = ref<PartnerRow[]>([])
const drafts = reactive<Record<string, string>>({})
const rowErrors = reactive<Record<string, string>>({})
const savingId = ref<string | null>(null)
const state = ref<'loading' | 'ready' | 'error'>('loading')
const status = ref('')

onMounted(async () => {
  try {
    partners.value = await listPartners()
    for (const partner of partners.value) drafts[partner.user_id] = partner.slug
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
})

async function saveCriteria(partner: PartnerRow, body: Partial<EditableCriteria>) {
  const updated = await updateCriteria(partner.user_id, body)
  Object.assign(partner, updated)
  return updated.criteria
}

async function save(partner: PartnerRow) {
  const slug = (drafts[partner.user_id] ?? '').trim()
  savingId.value = partner.user_id
  rowErrors[partner.user_id] = ''
  status.value = ''
  try {
    const updated = await updateSlug(partner.user_id, slug)
    Object.assign(partner, updated)
    drafts[partner.user_id] = updated.slug
    status.value = `${updated.display_name}'s landing page is now /s/${updated.slug}.`
  } catch (err) {
    const code = errorStatus(err)
    const detail = errorDetail(err)
    rowErrors[partner.user_id] =
      code === 422
        ? 'Use 3-50 lowercase letters, digits and single hyphens.'
        : (detail && SLUG_ERRORS[detail]) || UNEXPECTED_ERROR
  } finally {
    savingId.value = null
  }
}
</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8">
    <h1 class="text-2xl font-semibold text-highlighted">Partners</h1>
    <p class="mt-1 text-sm" aria-live="polite">{{ status }}</p>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-muted">Loading...</p>
    <p v-else-if="state === 'error'" class="mt-6 text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>
    <p v-else-if="partners.length === 0" class="mt-6 text-sm text-muted">No partners yet</p>
    <UCard v-else class="mt-6" :ui="{ body: 'p-0 sm:p-0' }">
      <table class="w-full text-left text-sm">
        <thead class="border-b border-default text-muted">
          <tr>
            <th scope="col" class="px-4 py-3 font-medium">Partner</th>
            <th scope="col" class="px-4 py-3 font-medium">Landing page slug</th>
            <th scope="col" class="px-4 py-3 font-medium">Deal criteria</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-default">
          <tr v-for="partner in partners" :key="partner.user_id">
            <td class="px-4 py-3 align-top">
              <p class="font-medium text-highlighted">{{ partner.display_name }}</p>
              <p class="text-muted">{{ partner.email }}</p>
            </td>
            <td class="px-4 py-3 align-top">
              <form class="flex flex-wrap items-center gap-2" novalidate @submit.prevent="save(partner)">
                <label :for="`slug-${partner.user_id}`" class="sr-only">Slug for {{ partner.display_name }}</label>
                <span class="text-muted">/s/</span>
                <UInput
                  :id="`slug-${partner.user_id}`"
                  v-model="drafts[partner.user_id]"
                  type="text"
                  :maxlength="50"
                  class="w-56"
                  :color="rowErrors[partner.user_id] ? 'error' : undefined"
                  :highlight="!!rowErrors[partner.user_id]"
                  :aria-invalid="rowErrors[partner.user_id] ? 'true' : undefined"
                  :aria-describedby="rowErrors[partner.user_id] ? `slug-error-${partner.user_id}` : undefined"
                />
                <UButton type="submit" color="neutral" variant="outline" :loading="savingId === partner.user_id" :label="savingId === partner.user_id ? 'Saving...' : 'Save'" />
                <p v-if="rowErrors[partner.user_id]" :id="`slug-error-${partner.user_id}`" role="alert" class="w-full text-error">{{ rowErrors[partner.user_id] }}</p>
              </form>
            </td>
            <td class="px-4 py-3 align-top">
              <p>{{ describeTypes(partner.criteria) }}</p>
              <p class="text-muted">{{ describeLocation(partner.criteria) }}</p>
              <details class="mt-2">
                <summary class="cursor-pointer font-medium text-primary underline">Edit criteria</summary>
                <CriteriaEditor :id="partner.user_id" :criteria="partner.criteria" :save="(body) => saveCriteria(partner, body)" />
              </details>
            </td>
          </tr>
        </tbody>
      </table>
    </UCard>
  </main>
</template>
