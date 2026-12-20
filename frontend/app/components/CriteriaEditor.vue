<script setup lang="ts">
import { PD_SUBTYPE_ITEMS, PERMITTED_DEVELOPMENT, PROPERTY_TYPE_ITEMS } from '~/composables/useDeals'
import type { EditableCriteria, LocationEntry } from '~/composables/usePartners'

const TYPES_MESSAGE = 'Choose from the listed property types.'
const SUBTYPES_MESSAGE = 'PD subtypes need Permitted Development to be ticked.'
const LOCATIONS_MESSAGE = 'Check your locations: list each one once, up to 50.'
function locationMessage(index: number) {
  return `Check location ${index + 1}: use an outcode such as M1 or an area such as M; a radius (1–1000 km) needs a known outcode.`
}

// Shared by partner criteria (/partners) and investor requirements (/investors); the parent owns the request.
const props = withDefaults(defineProps<{
  id: string
  criteria: EditableCriteria
  save: (body: Partial<EditableCriteria>) => Promise<EditableCriteria>
  allowUkWide?: boolean
  noun?: string
  typesLegend?: string
  clearedMessage?: string
}>(), {
  allowUkWide: true,
  noun: 'criteria',
  typesLegend: 'Property types (none = all)',
  clearedMessage: 'Criteria cleared. This partner now sees all deals.',
})

const id = props.id
const capitalisedNoun = props.noun.charAt(0).toUpperCase() + props.noun.slice(1)

interface LocationRow { key: number, code: string, radius: string }
let nextKey = 0
function row(entry?: LocationEntry): LocationRow {
  return { key: nextKey++, code: entry?.code ?? '', radius: entry?.radius_km?.toString() ?? '' }
}

function toForm(criteria: EditableCriteria) {
  return {
    property_type_tags: [...criteria.property_type_tags],
    pd_subtypes: [...(criteria.pd_subtypes ?? [])],
    // An empty list still shows one blank row to type into.
    locations: criteria.locations.length ? criteria.locations.map(row) : [row()],
    uk_wide: criteria.uk_wide ?? false,
  }
}
const form = reactive(toForm(props.criteria))
const errors = ref<Record<string, string>>({})

// Feature 14: PD subtypes only narrow Permitted Development, so unticking PD clears them.
const isPd = computed(() => form.property_type_tags.includes(PERMITTED_DEVELOPMENT))
watch(isPd, (pd) => {
  if (!pd) form.pd_subtypes = []
})
const saving = ref(false)
const status = ref('')

// v-model on number inputs yields numbers (or ''), so normalise through String first.
function text(value: string | number | null | undefined): string {
  return String(value ?? '').trim()
}

// On-screen row number (0-based) of each location sent, so a 422 index names the row the user sees (F-21).
let sentRows: number[] = []

function payload(): Partial<EditableCriteria> {
  // Rows with no outcode and no radius are ignored, so a stray empty row never fails validation.
  sentRows = form.locations.flatMap((entry, index) => (text(entry.code) === '' ? [] : [index]))
  return {
    property_type_tags: form.property_type_tags,
    pd_subtypes: isPd.value ? form.pd_subtypes : [],
    locations: sentRows.map((index) => {
      const entry = form.locations[index]!
      return { code: text(entry.code), radius_km: text(entry.radius) === '' ? null : Number(text(entry.radius)) }
    }),
    ...(props.allowUkWide ? { uk_wide: form.uk_wide } : {}),
  }
}

function saveForm() {
  // A radius without an outcode would otherwise be dropped silently.
  const radiusOnly = form.locations.findIndex(entry => text(entry.code) === '' && text(entry.radius) !== '')
  if (radiusOnly !== -1) {
    status.value = ''
    errors.value = { locations: `Check location ${radiusOnly + 1}: enter an outcode for this radius.` }
    return
  }
  submit(payload(), `${capitalisedNoun} saved.`)
}

/** Map a FastAPI 422 body to this form's messages; anything unexpected reaches the form alert. */
function fieldErrors(err: unknown): Record<string, string> {
  const detail = err instanceof Object && 'data' in err ? (err as { data?: { detail?: unknown } }).data?.detail : undefined
  if (!Array.isArray(detail)) return { form: UNEXPECTED_ERROR }
  const found: Record<string, string> = {}
  for (const issue of detail as { loc: (string | number)[] }[]) {
    const [, field, index] = issue.loc
    if (field === 'property_type_tags') found.property_type_tags = TYPES_MESSAGE
    else if (field === 'pd_subtypes') found.pd_subtypes = SUBTYPES_MESSAGE
    else if (field === 'locations') found.locations ??= typeof index === 'number' ? locationMessage(sentRows[index] ?? index) : LOCATIONS_MESSAGE
    else found.form = UNEXPECTED_ERROR
  }
  return found
}

async function submit(body: Partial<EditableCriteria>, message: string) {
  saving.value = true
  errors.value = {}
  status.value = ''
  try {
    Object.assign(form, toForm(await props.save(body)))
    status.value = message
  } catch (err) {
    errors.value = errorStatus(err) === 422 ? fieldErrors(err) : { form: UNEXPECTED_ERROR }
  } finally {
    saving.value = false
  }
}

function clear() {
  sentRows = []
  submit(
    {
      property_type_tags: [],
      pd_subtypes: [],
      locations: [],
      ...(props.allowUkWide ? { uk_wide: false } : {}),
    },
    props.clearedMessage,
  )
}

function removeRow(index: number) {
  form.locations.splice(index, 1)
  if (!form.locations.length) form.locations.push(row())
}
</script>

<template>
  <form class="mt-3 space-y-4 rounded-md border border-default bg-elevated p-4" novalidate @submit.prevent="saveForm">
    <p v-if="errors.form" role="alert" class="text-error">{{ errors.form }}</p>
    <div>
      <UCheckboxGroup
        v-model="form.property_type_tags"
        :items="PROPERTY_TYPE_ITEMS"
        :legend="typesLegend"
        orientation="horizontal"
        :aria-describedby="errors.property_type_tags ? `types-error-${id}` : undefined"
        :ui="{ fieldset: 'flex-wrap gap-x-3 gap-y-2' }"
      />
      <p v-if="errors.property_type_tags" :id="`types-error-${id}`" role="alert" class="mt-1 text-error">{{ errors.property_type_tags }}</p>
    </div>

    <div v-if="isPd">
      <UCheckboxGroup
        v-model="form.pd_subtypes"
        :items="PD_SUBTYPE_ITEMS"
        legend="PD subtypes"
        orientation="horizontal"
        :aria-describedby="`subtypes-help-${id}${errors.pd_subtypes ? ` subtypes-error-${id}` : ''}`"
        :ui="{ fieldset: 'flex-wrap gap-x-3 gap-y-2' }"
      />
      <p :id="`subtypes-help-${id}`" class="mt-1 text-sm text-toned">None ticked means every subtype.</p>
      <p v-if="errors.pd_subtypes" :id="`subtypes-error-${id}`" role="alert" class="mt-1 text-error">{{ errors.pd_subtypes }}</p>
    </div>

    <UCheckbox v-if="allowUkWide" v-model="form.uk_wide" label="UK-wide (matches every location)" />

    <fieldset :aria-describedby="`locations-help-${id}${errors.locations ? ` locations-error-${id}` : ''}`">
      <legend class="text-sm font-medium text-default">Locations</legend>
      <p :id="`locations-help-${id}`" class="mt-1 text-sm text-toned">
        An outcode such as M1, optionally with a radius, or a postcode area such as M (the whole area). Leave empty to match every location.
      </p>
      <ul class="mt-2 space-y-2">
        <li v-for="(entry, index) in form.locations" :key="entry.key" class="grid items-end gap-2 sm:grid-cols-[minmax(0,1fr)_10rem_auto]">
          <UFormField :label="`Location ${index + 1}`" :name="`location-${id}-${entry.key}`">
            <UInput
              v-model="entry.code"
              type="text"
              :maxlength="4"
              placeholder="e.g. M1"
              class="w-full"
              :ui="{ base: 'uppercase' }"
              :aria-invalid="errors.locations ? 'true' : undefined"
            />
          </UFormField>
          <UFormField :label="`Radius ${index + 1} (km, optional)`" :name="`radius-${id}-${entry.key}`">
            <UInput v-model="entry.radius" type="number" :min="1" :max="1000" step="any" class="w-full" :aria-invalid="errors.locations ? 'true' : undefined" />
          </UFormField>
          <UButton color="neutral" variant="outline" :label="`Remove location ${index + 1}`" :ui="{ base: 'justify-center' }" @click="removeRow(index)" />
        </li>
      </ul>
      <UButton class="mt-2" color="neutral" variant="outline" icon="i-lucide-plus" label="Add location" @click="form.locations.push(row())" />
      <p v-if="errors.locations" :id="`locations-error-${id}`" role="alert" class="mt-1 text-sm text-error">{{ errors.locations }}</p>
    </fieldset>

    <div class="flex flex-wrap gap-2">
      <UButton type="submit" :loading="saving" :label="saving ? 'Saving...' : `Save ${noun}`" />
      <UButton color="neutral" variant="outline" :label="`Clear ${noun}`" :disabled="saving" @click="clear" />
    </div>
    <p class="text-success" aria-live="polite">{{ status }}</p>
  </form>
</template>
