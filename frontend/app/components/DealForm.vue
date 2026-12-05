<script setup lang="ts">
import { PROPERTY_TYPE_ITEMS, type Deal, type DealInput, type PropertyType } from '~/composables/useDeals'

export type DealFieldErrors = Partial<Record<FormField | 'form', string>>
type FormField = 'title' | 'price' | 'yield_pct' | 'property_type_tags' | 'outcode' | 'lat' | 'lng' | 'analysis_summary' | 'source_reference'

const props = defineProps<{
  initial?: Deal | null
  submitting: boolean
  errors: DealFieldErrors
  submitLabel: string
}>()

const emit = defineEmits<{ submit: [payload: DealInput] }>()

const form = reactive({
  title: props.initial?.title ?? '',
  price: props.initial ? String(Math.round(props.initial.price_pence / 100)) : '',
  yield_pct: props.initial?.yield_pct ?? '',
  property_type_tags: [...(props.initial?.property_type_tags ?? [])] as PropertyType[],
  outcode: props.initial?.outcode ?? '',
  lat: props.initial?.lat?.toString() ?? '',
  lng: props.initial?.lng?.toString() ?? '',
  analysis_summary: props.initial?.analysis_summary ?? '',
  source_reference: props.initial?.source_reference ?? '',
})

// v-model on number inputs yields numbers (or '' when empty), so normalise to text first.
function text(value: string | number | null | undefined): string {
  return String(value ?? '').trim()
}

function optionalNumber(value: string | number): number | null {
  return text(value) === '' ? null : Number(value)
}

function submit() {
  emit('submit', {
    title: form.title,
    price_pence: Math.round(Number(text(form.price)) * 100),
    yield_pct: text(form.yield_pct),
    property_type_tags: form.property_type_tags,
    outcode: form.outcode,
    lat: optionalNumber(form.lat),
    lng: optionalNumber(form.lng),
    analysis_summary: form.analysis_summary,
    source_reference: text(form.source_reference) || null,
  })
}

</script>

<template>
  <UCard>
    <form class="space-y-5" novalidate @submit.prevent="submit">
      <p v-if="errors.form" role="alert" class="text-sm text-error">{{ errors.form }}</p>

      <UFormField label="Title" name="title" :error="errors.title || undefined">
        <UInput v-model="form.title" type="text" :maxlength="200" required class="w-full" />
        <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
      </UFormField>

      <div class="grid gap-5 sm:grid-cols-2">
        <UFormField label="Price (£)" name="price" :error="errors.price || undefined">
          <UInput v-model="form.price" type="number" :min="1" :step="1" required class="w-full" />
          <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
        </UFormField>
        <UFormField label="Yield (%)" name="yield_pct" :error="errors.yield_pct || undefined">
          <UInput v-model="form.yield_pct" type="number" :min="0" :max="100" :step="0.01" required class="w-full" />
          <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
        </UFormField>
      </div>

      <div>
        <UCheckboxGroup
          v-model="form.property_type_tags"
          :items="PROPERTY_TYPE_ITEMS"
          legend="Property types"
          orientation="horizontal"
          :aria-describedby="errors.property_type_tags ? 'property_type_tags-error' : undefined"
          :ui="{ fieldset: 'flex-wrap gap-x-4 gap-y-2' }"
        />
        <p v-if="errors.property_type_tags" id="property_type_tags-error" role="alert" class="mt-1 text-sm text-error">{{ errors.property_type_tags }}</p>
      </div>

      <div class="grid gap-5 sm:grid-cols-3">
        <UFormField label="Outcode" name="outcode" :error="errors.outcode || undefined">
          <UInput v-model="form.outcode" type="text" :maxlength="4" required placeholder="e.g. M1" class="w-full" :ui="{ base: 'uppercase' }" />
          <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
        </UFormField>
        <UFormField label="Latitude (optional)" name="lat" :error="errors.lat || undefined">
          <UInput v-model="form.lat" type="number" step="any" class="w-full" />
          <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
        </UFormField>
        <UFormField label="Longitude (optional)" name="lng" :error="errors.lng || undefined">
          <UInput v-model="form.lng" type="number" step="any" class="w-full" />
          <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
        </UFormField>
      </div>

      <UFormField label="Analysis summary" name="analysis_summary" :error="errors.analysis_summary || undefined">
        <UTextarea v-model="form.analysis_summary" :rows="6" :maxlength="10000" class="w-full" />
        <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
      </UFormField>

      <UFormField label="Source reference (optional)" name="source_reference" :error="errors.source_reference || undefined">
        <UInput v-model="form.source_reference" type="text" :maxlength="100" class="w-full" />
        <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
      </UFormField>

      <UButton type="submit" :loading="submitting" :label="submitting ? 'Saving...' : submitLabel" />
    </form>
  </UCard>
</template>
