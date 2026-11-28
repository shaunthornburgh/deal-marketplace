<script setup lang="ts">
import { describeLocation, describeTypes, type PartnerRow } from '~/composables/usePartners'

const SLUG_ERRORS: Record<string, string> = {
  slug_taken: 'That slug is already taken.',
}

const { listPartners, updateSlug } = usePartners()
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
  <main class="mx-auto max-w-6xl p-8">
    <NuxtLink to="/" class="text-sm text-gray-600 underline">Home</NuxtLink>
    <h1 class="mt-2 text-2xl font-semibold">Partners</h1>
    <p class="mt-1 text-sm" aria-live="polite">{{ status }}</p>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-gray-600">Loading...</p>
    <p v-else-if="state === 'error'" class="mt-6 text-red-600" role="alert">{{ UNEXPECTED_ERROR }}</p>
    <p v-else-if="partners.length === 0" class="mt-6 text-sm text-gray-600">No partners yet</p>
    <table v-else class="mt-6 w-full rounded-lg bg-white text-left text-sm shadow-sm">
      <thead class="border-b border-gray-200 text-gray-600">
        <tr>
          <th scope="col" class="px-4 py-3 font-medium">Partner</th>
          <th scope="col" class="px-4 py-3 font-medium">Landing page slug</th>
          <th scope="col" class="px-4 py-3 font-medium">Deal criteria</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-gray-200">
        <tr v-for="partner in partners" :key="partner.user_id">
          <td class="px-4 py-3 align-top">
            <p class="font-medium">{{ partner.display_name }}</p>
            <p class="text-gray-600">{{ partner.email }}</p>
          </td>
          <td class="px-4 py-3">
            <form class="flex flex-wrap items-center gap-2" novalidate @submit.prevent="save(partner)">
              <label :for="`slug-${partner.user_id}`" class="sr-only">Slug for {{ partner.display_name }}</label>
              <span class="text-gray-500">/s/</span>
              <input
                :id="`slug-${partner.user_id}`"
                v-model="drafts[partner.user_id]"
                type="text"
                maxlength="50"
                class="w-56 rounded-md border border-gray-300 px-2 py-1.5"
                :aria-invalid="rowErrors[partner.user_id] ? 'true' : undefined"
                :aria-describedby="rowErrors[partner.user_id] ? `slug-error-${partner.user_id}` : undefined"
              >
              <button type="submit" class="rounded-md border border-gray-300 bg-white px-3 py-1.5 font-medium hover:bg-gray-100 disabled:opacity-50" :disabled="savingId === partner.user_id">
                {{ savingId === partner.user_id ? 'Saving...' : 'Save' }}
              </button>
              <p v-if="rowErrors[partner.user_id]" :id="`slug-error-${partner.user_id}`" role="alert" class="w-full text-red-600">{{ rowErrors[partner.user_id] }}</p>
            </form>
          </td>
          <td class="px-4 py-3 align-top">
            <p>{{ describeTypes(partner.criteria) }}</p>
            <p class="text-gray-600">{{ describeLocation(partner.criteria) }}</p>
            <details class="mt-2">
              <summary class="cursor-pointer font-medium underline">Edit criteria</summary>
              <CriteriaEditor :partner="partner" @saved="(row) => Object.assign(partner, row)" />
            </details>
          </td>
        </tr>
      </tbody>
    </table>
  </main>
</template>
