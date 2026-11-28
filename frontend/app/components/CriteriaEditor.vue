<script setup lang="ts">
import { PROPERTY_TYPES } from '~/composables/useDeals'
import { validationFields, type PartnerCriteria, type PartnerRow } from '~/composables/usePartners'

const FIELD_MESSAGES: Record<string, string> = {
  property_type_tags: 'Choose from the listed property types.',
  outcodes: 'Use outcodes or postcode areas such as M, SW or M1, up to 50.',
  centre_lat: 'Enter latitude, longitude and radius together (radius 0-1000 km), or leave all three blank.',
  centre_lng: 'Enter latitude, longitude and radius together (radius 0-1000 km), or leave all three blank.',
  radius_km: 'Enter latitude, longitude and radius together (radius 0-1000 km), or leave all three blank.',
}

const props = defineProps<{ partner: PartnerRow }>()
const emit = defineEmits<{ saved: [row: PartnerRow] }>()
const { updateCriteria } = usePartners()

const id = props.partner.user_id
const form = reactive({
  property_type_tags: [...props.partner.criteria.property_type_tags],
  outcodes: props.partner.criteria.outcodes.join(', '),
  uk_wide: props.partner.criteria.uk_wide,
  centre_lat: props.partner.criteria.centre_lat?.toString() ?? '',
  centre_lng: props.partner.criteria.centre_lng?.toString() ?? '',
  radius_km: props.partner.criteria.radius_km?.toString() ?? '',
})
const errors = ref<Record<string, string>>({})
const saving = ref(false)
const status = ref('')

// v-model on number inputs yields numbers (or ''), so normalise through String first.
function optionalNumber(value: string | number): number | null {
  const text = String(value ?? '').trim()
  return text === '' ? null : Number(text)
}

function payload(): Partial<PartnerCriteria> {
  return {
    property_type_tags: form.property_type_tags,
    outcodes: form.outcodes.split(/[\s,]+/).filter(Boolean),
    uk_wide: form.uk_wide,
    centre_lat: optionalNumber(form.centre_lat),
    centre_lng: optionalNumber(form.centre_lng),
    radius_km: optionalNumber(form.radius_km),
  }
}

async function save(body: Partial<PartnerCriteria>, message: string) {
  saving.value = true
  errors.value = {}
  status.value = ''
  try {
    const row = await updateCriteria(id, body)
    Object.assign(form, {
      property_type_tags: [...row.criteria.property_type_tags],
      outcodes: row.criteria.outcodes.join(', '),
      uk_wide: row.criteria.uk_wide,
      centre_lat: row.criteria.centre_lat?.toString() ?? '',
      centre_lng: row.criteria.centre_lng?.toString() ?? '',
      radius_km: row.criteria.radius_km?.toString() ?? '',
    })
    emit('saved', row)
    status.value = message
  } catch (err) {
    errors.value = errorStatus(err) === 422 ? validationFields(err, FIELD_MESSAGES) : { form: UNEXPECTED_ERROR }
    if (errors.value.body) errors.value = { centre_lat: FIELD_MESSAGES.centre_lat }
  } finally {
    saving.value = false
  }
}

function clear() {
  save(
    { property_type_tags: [], outcodes: [], uk_wide: false, centre_lat: null, centre_lng: null, radius_km: null },
    'Criteria cleared. This partner now sees all deals.',
  )
}

const radiusError = computed(() => errors.value.centre_lat || errors.value.centre_lng || errors.value.radius_km)
const inputClass = 'mt-1 w-full rounded-md border border-gray-300 px-2 py-1.5'
</script>

<template>
  <form class="mt-3 space-y-4 rounded-md border border-gray-200 bg-gray-50 p-4" novalidate @submit.prevent="save(payload(), 'Criteria saved.')">
    <p v-if="errors.form" role="alert" class="text-red-600">{{ errors.form }}</p>
    <fieldset :aria-describedby="errors.property_type_tags ? `types-error-${id}` : undefined">
      <legend class="font-medium">Property types (none = all)</legend>
      <div class="mt-2 flex flex-wrap gap-3">
        <label v-for="type in PROPERTY_TYPES" :key="type" class="flex items-center gap-1.5">
          <input v-model="form.property_type_tags" type="checkbox" :value="type">
          {{ type }}
        </label>
      </div>
      <p v-if="errors.property_type_tags" :id="`types-error-${id}`" role="alert" class="mt-1 text-red-600">{{ errors.property_type_tags }}</p>
    </fieldset>

    <label class="flex items-center gap-2">
      <input v-model="form.uk_wide" type="checkbox">
      UK-wide (matches every location)
    </label>

    <div>
      <label :for="`outcodes-${id}`" class="block font-medium">Outcodes or postcode areas</label>
      <input
        :id="`outcodes-${id}`"
        v-model="form.outcodes"
        type="text"
        placeholder="e.g. M, SK1, LS10"
        :class="inputClass"
        :aria-invalid="errors.outcodes ? 'true' : undefined"
        :aria-describedby="errors.outcodes ? `outcodes-error-${id}` : `outcodes-hint-${id}`"
      >
      <p :id="`outcodes-hint-${id}`" class="mt-1 text-gray-600">Separate with commas or spaces. "M" covers M1, M20 and so on; "M1" is exact.</p>
      <p v-if="errors.outcodes" :id="`outcodes-error-${id}`" role="alert" class="mt-1 text-red-600">{{ errors.outcodes }}</p>
    </div>

    <fieldset :aria-describedby="radiusError ? `radius-error-${id}` : undefined">
      <legend class="font-medium">Radius (optional)</legend>
      <div class="mt-1 grid gap-3 sm:grid-cols-3">
        <div>
          <label :for="`lat-${id}`" class="block">Centre latitude</label>
          <input :id="`lat-${id}`" v-model="form.centre_lat" type="number" step="any" :class="inputClass" :aria-invalid="radiusError ? 'true' : undefined">
        </div>
        <div>
          <label :for="`lng-${id}`" class="block">Centre longitude</label>
          <input :id="`lng-${id}`" v-model="form.centre_lng" type="number" step="any" :class="inputClass" :aria-invalid="radiusError ? 'true' : undefined">
        </div>
        <div>
          <label :for="`radius-${id}`" class="block">Radius (km)</label>
          <input :id="`radius-${id}`" v-model="form.radius_km" type="number" min="1" max="1000" step="any" :class="inputClass" :aria-invalid="radiusError ? 'true' : undefined">
        </div>
      </div>
      <p v-if="radiusError" :id="`radius-error-${id}`" role="alert" class="mt-1 text-red-600">{{ radiusError }}</p>
    </fieldset>

    <div class="flex flex-wrap gap-2">
      <button type="submit" class="rounded-md bg-gray-900 px-3 py-1.5 font-medium text-white hover:bg-gray-700 disabled:opacity-50" :disabled="saving">
        {{ saving ? 'Saving...' : 'Save criteria' }}
      </button>
      <button type="button" class="rounded-md border border-gray-300 bg-white px-3 py-1.5 font-medium hover:bg-gray-100 disabled:opacity-50" :disabled="saving" @click="clear">
        Clear criteria
      </button>
    </div>
    <p class="text-green-700" aria-live="polite">{{ status }}</p>
  </form>
</template>
