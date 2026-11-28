<script setup lang="ts">
import { PROPERTY_TYPES, type Deal, type DealInput, type PropertyType } from '~/composables/useDeals'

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

const inputClass = 'mt-1 w-full rounded-md border border-gray-300 px-3 py-2'
const describedBy = (field: FormField) => (props.errors[field] ? `${field}-error` : undefined)
</script>

<template>
  <form class="space-y-5 rounded-lg bg-white p-6 shadow-sm" novalidate @submit.prevent="submit">
    <p v-if="errors.form" role="alert" class="text-sm text-red-600">{{ errors.form }}</p>

    <div>
      <label for="title" class="block text-sm font-medium">Title</label>
      <input id="title" v-model="form.title" type="text" maxlength="200" required :class="inputClass" :aria-invalid="errors.title ? 'true' : undefined" :aria-describedby="describedBy('title')">
      <p v-if="errors.title" id="title-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.title }}</p>
    </div>

    <div class="grid gap-5 sm:grid-cols-2">
      <div>
        <label for="price" class="block text-sm font-medium">Price (£)</label>
        <input id="price" v-model="form.price" type="number" min="1" step="1" required :class="inputClass" :aria-invalid="errors.price ? 'true' : undefined" :aria-describedby="describedBy('price')">
        <p v-if="errors.price" id="price-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.price }}</p>
      </div>
      <div>
        <label for="yield_pct" class="block text-sm font-medium">Yield (%)</label>
        <input id="yield_pct" v-model="form.yield_pct" type="number" min="0" max="100" step="0.01" required :class="inputClass" :aria-invalid="errors.yield_pct ? 'true' : undefined" :aria-describedby="describedBy('yield_pct')">
        <p v-if="errors.yield_pct" id="yield_pct-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.yield_pct }}</p>
      </div>
    </div>

    <fieldset :aria-describedby="describedBy('property_type_tags')">
      <legend class="text-sm font-medium">Property types</legend>
      <div class="mt-2 flex flex-wrap gap-4">
        <label v-for="type in PROPERTY_TYPES" :key="type" class="flex items-center gap-2 text-sm">
          <input v-model="form.property_type_tags" type="checkbox" :value="type">
          {{ type }}
        </label>
      </div>
      <p v-if="errors.property_type_tags" id="property_type_tags-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.property_type_tags }}</p>
    </fieldset>

    <div class="grid gap-5 sm:grid-cols-3">
      <div>
        <label for="outcode" class="block text-sm font-medium">Outcode</label>
        <input id="outcode" v-model="form.outcode" type="text" maxlength="4" required placeholder="e.g. M1" :class="[inputClass, 'uppercase']" :aria-invalid="errors.outcode ? 'true' : undefined" :aria-describedby="describedBy('outcode')">
        <p v-if="errors.outcode" id="outcode-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.outcode }}</p>
      </div>
      <div>
        <label for="lat" class="block text-sm font-medium">Latitude (optional)</label>
        <input id="lat" v-model="form.lat" type="number" step="any" :class="inputClass" :aria-invalid="errors.lat ? 'true' : undefined" :aria-describedby="describedBy('lat')">
        <p v-if="errors.lat" id="lat-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.lat }}</p>
      </div>
      <div>
        <label for="lng" class="block text-sm font-medium">Longitude (optional)</label>
        <input id="lng" v-model="form.lng" type="number" step="any" :class="inputClass" :aria-invalid="errors.lng ? 'true' : undefined" :aria-describedby="describedBy('lng')">
        <p v-if="errors.lng" id="lng-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.lng }}</p>
      </div>
    </div>

    <div>
      <label for="analysis_summary" class="block text-sm font-medium">Analysis summary</label>
      <textarea id="analysis_summary" v-model="form.analysis_summary" rows="6" maxlength="10000" :class="inputClass" :aria-invalid="errors.analysis_summary ? 'true' : undefined" :aria-describedby="describedBy('analysis_summary')" />
      <p v-if="errors.analysis_summary" id="analysis_summary-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.analysis_summary }}</p>
    </div>

    <div>
      <label for="source_reference" class="block text-sm font-medium">Source reference (optional)</label>
      <input id="source_reference" v-model="form.source_reference" type="text" maxlength="100" :class="inputClass" :aria-invalid="errors.source_reference ? 'true' : undefined" :aria-describedby="describedBy('source_reference')">
      <p v-if="errors.source_reference" id="source_reference-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.source_reference }}</p>
    </div>

    <button type="submit" class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50" :disabled="submitting">
      {{ submitting ? 'Saving...' : submitLabel }}
    </button>
  </form>
</template>
