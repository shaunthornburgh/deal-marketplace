<script setup lang="ts">
import { PROPERTY_TYPE_ITEMS } from '~/composables/useDeals'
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
</script>

<template>
  <form class="mt-3 space-y-4 rounded-md border border-default bg-elevated p-4" novalidate @submit.prevent="save(payload(), 'Criteria saved.')">
    <p v-if="errors.form" role="alert" class="text-error">{{ errors.form }}</p>
    <div>
      <UCheckboxGroup
        v-model="form.property_type_tags"
        :items="PROPERTY_TYPE_ITEMS"
        legend="Property types (none = all)"
        orientation="horizontal"
        :aria-describedby="errors.property_type_tags ? `types-error-${id}` : undefined"
        :ui="{ fieldset: 'flex-wrap gap-x-3 gap-y-2' }"
      />
      <p v-if="errors.property_type_tags" :id="`types-error-${id}`" role="alert" class="mt-1 text-error">{{ errors.property_type_tags }}</p>
    </div>

    <UCheckbox v-model="form.uk_wide" label="UK-wide (matches every location)" />

    <UFormField
      label="Outcodes or postcode areas"
      :name="`outcodes-${id}`"
      help='Separate with commas or spaces. "M" covers M1, M20 and so on; "M1" is exact.'
      :error="errors.outcodes || undefined"
    >
      <UInput v-model="form.outcodes" type="text" placeholder="e.g. M, SK1, LS10" class="w-full" />
      <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
    </UFormField>

    <fieldset :aria-describedby="radiusError ? `radius-error-${id}` : undefined">
      <legend class="text-sm font-medium text-default">Radius (optional)</legend>
      <div class="mt-1 grid gap-3 sm:grid-cols-3">
        <UFormField label="Centre latitude" :name="`lat-${id}`">
          <UInput v-model="form.centre_lat" type="number" step="any" class="w-full" :aria-invalid="radiusError ? 'true' : undefined" />
        </UFormField>
        <UFormField label="Centre longitude" :name="`lng-${id}`">
          <UInput v-model="form.centre_lng" type="number" step="any" class="w-full" :aria-invalid="radiusError ? 'true' : undefined" />
        </UFormField>
        <UFormField label="Radius (km)" :name="`radius-${id}`">
          <UInput v-model="form.radius_km" type="number" :min="1" :max="1000" step="any" class="w-full" :aria-invalid="radiusError ? 'true' : undefined" />
        </UFormField>
      </div>
      <p v-if="radiusError" :id="`radius-error-${id}`" role="alert" class="mt-1 text-sm text-error">{{ radiusError }}</p>
    </fieldset>

    <div class="flex flex-wrap gap-2">
      <UButton type="submit" :loading="saving" :label="saving ? 'Saving...' : 'Save criteria'" />
      <UButton color="neutral" variant="outline" label="Clear criteria" :disabled="saving" @click="clear" />
    </div>
    <p class="text-success" aria-live="polite">{{ status }}</p>
  </form>
</template>
