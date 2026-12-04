<script setup lang="ts">
import type { DealFieldErrors } from '~/components/DealForm.vue'
import { dealFieldErrors, type DealInput } from '~/composables/useDeals'

const { create } = useDeals()
const submitting = ref(false)
const errors = ref<DealFieldErrors>({})

async function save(payload: DealInput) {
  submitting.value = true
  errors.value = {}
  try {
    const deal = await create(payload)
    await navigateTo(`/deals/${deal.id}/edit`)
  } catch (err) {
    errors.value = errorStatus(err) === 422 ? dealFieldErrors(err) : { form: UNEXPECTED_ERROR }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="mx-auto max-w-3xl px-4 py-8">
    <UButton to="/deals" variant="link" color="neutral" class="px-0" label="All deals" />
    <h1 class="mt-2 text-2xl font-semibold text-highlighted">New deal</h1>
    <p class="mt-1 text-sm text-muted">You can add photos after saving.</p>
    <DealForm class="mt-6" :submitting="submitting" :errors="errors" submit-label="Create deal" @submit="save" />
  </main>
</template>
