<script setup lang="ts">
import { typeBadgeLabel } from '~/composables/useDeals'
import { describeLocation, describeTypes, landingUrl, validationFields, type PartnerCriteria } from '~/composables/usePartners'

const FIELD_MESSAGES: Record<string, string> = {
  display_name: 'Enter a display name (up to 100 characters).',
  bio: 'Keep your bio under 1,000 characters.',
}

const { myProfile, updateMyProfile } = usePartners()
const state = ref<'loading' | 'ready' | 'error'>('loading')
const slug = ref('')
const criteria = ref<PartnerCriteria | null>(null)
const form = reactive({ display_name: '', bio: '' })
// The header shows the saved name, so it does not follow the input while typing.
const savedName = ref('')
const errors = ref<Record<string, string>>({})
const saving = ref(false)
const status = ref('')
const copyStatus = ref('')
const url = computed(() => (slug.value ? landingUrl(slug.value) : ''))

onMounted(async () => {
  try {
    const profile = await myProfile()
    slug.value = profile.slug
    criteria.value = profile.criteria
    Object.assign(form, { display_name: profile.display_name, bio: profile.bio })
    savedName.value = profile.display_name
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
})

async function save() {
  saving.value = true
  errors.value = {}
  status.value = ''
  try {
    const profile = await updateMyProfile({ ...form })
    Object.assign(form, { display_name: profile.display_name, bio: profile.bio })
    savedName.value = profile.display_name
    status.value = 'Profile saved.'
  } catch (err) {
    errors.value = errorStatus(err) === 422 ? validationFields(err, FIELD_MESSAGES) : { form: UNEXPECTED_ERROR }
  } finally {
    saving.value = false
  }
}

async function copy() {
  try {
    await navigator.clipboard.writeText(url.value)
    copyStatus.value = 'Link copied.'
  } catch {
    copyStatus.value = 'Copy failed, select the link instead.'
  }
}

</script>

<template>
  <main class="mx-auto max-w-6xl px-4 py-8">
    <h1 class="text-2xl font-semibold text-highlighted">My profile</h1>
    <p class="mt-1 text-sm text-muted">Your partner identity and landing page.</p>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-muted">Loading...</p>
    <p v-else-if="state === 'error'" class="mt-6 text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <UCard v-else class="mt-6">
      <section aria-labelledby="identity-heading" class="space-y-6">
        <header class="flex flex-col gap-4 border-b border-default pb-6 sm:flex-row sm:items-center">
          <UAvatar :alt="savedName" size="3xl" />
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-2">
              <h2 id="identity-heading" class="text-xl font-semibold text-highlighted">{{ savedName }}</h2>
              <UBadge color="neutral" variant="subtle" label="Partner" />
            </div>
            <div class="mt-1 flex flex-wrap items-center gap-3">
              <ULink :to="url" target="_blank" rel="noopener" class="break-all text-sm underline">{{ url }}</ULink>
              <UButton size="sm" color="neutral" variant="outline" label="Copy" @click="copy" />
            </div>
            <p class="mt-1 text-sm text-muted" aria-live="polite">{{ copyStatus }}</p>
          </div>
        </header>

        <div v-if="criteria">
          <dl class="grid gap-4 text-sm md:grid-cols-2">
            <div>
              <dt class="text-muted">Property types</dt>
              <dd class="mt-1">
                <ul v-if="criteria.property_type_tags.length" class="flex flex-wrap gap-1" aria-label="Property types">
                  <li v-for="tag in criteria.property_type_tags" :key="tag">
                    <UBadge color="neutral" variant="outline" :label="typeBadgeLabel(tag, criteria.pd_subtypes)" />
                  </li>
                </ul>
                <span v-else>{{ describeTypes(criteria) }}</span>
              </dd>
            </div>
            <div>
              <dt class="text-muted">Location</dt>
              <dd class="mt-1">{{ describeLocation(criteria) }}</dd>
            </div>
          </dl>
          <p class="mt-3 text-sm text-muted">Set by the Deal Marketplace team. You and your investors see deals that match these.</p>
        </div>

        <form class="grid gap-5 border-t border-default pt-6 md:grid-cols-2" novalidate @submit.prevent="save">
          <p v-if="errors.form" role="alert" class="text-sm text-error md:col-span-2">{{ errors.form }}</p>
          <UFormField label="Display name" name="display_name" :error="errors.display_name || undefined">
            <UInput v-model="form.display_name" type="text" :maxlength="100" required class="w-full" />
            <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
          </UFormField>
          <UFormField label="Bio" name="bio" help="Shown on your landing page. Up to 1,000 characters." :error="errors.bio || undefined" class="md:col-span-2">
            <UTextarea v-model="form.bio" :rows="5" :maxlength="1000" class="w-full" />
            <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
          </UFormField>
          <div class="flex flex-wrap items-center justify-between gap-3 md:col-span-2">
            <p class="text-sm text-success" aria-live="polite">{{ status }}</p>
            <UButton type="submit" class="ms-auto" :loading="saving" :label="saving ? 'Saving...' : 'Save profile changes'" />
          </div>
        </form>
      </section>
    </UCard>
  </main>
</template>
