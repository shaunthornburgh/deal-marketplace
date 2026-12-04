<script setup lang="ts">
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
  <main class="mx-auto max-w-2xl px-4 py-8">
    <UButton to="/" variant="link" color="neutral" class="px-0" label="Home" />
    <h1 class="mt-2 text-2xl font-semibold text-highlighted">My profile</h1>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-muted">Loading...</p>
    <p v-else-if="state === 'error'" class="mt-6 text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <template v-else>
      <UCard class="mt-6">
        <section aria-labelledby="link-heading">
          <h2 id="link-heading" class="font-semibold text-highlighted">Your landing page</h2>
          <div class="mt-2 flex flex-wrap items-center gap-3">
            <ULink :to="url" target="_blank" rel="noopener" class="break-all text-sm underline">{{ url }}</ULink>
            <UButton size="sm" color="neutral" variant="outline" label="Copy" @click="copy" />
          </div>
          <p class="mt-1 text-sm text-muted" aria-live="polite">{{ copyStatus }}</p>
        </section>
      </UCard>

      <UCard v-if="criteria" class="mt-6">
        <section aria-labelledby="specialisms-heading">
          <h2 id="specialisms-heading" class="font-semibold text-highlighted">Your specialisms</h2>
          <dl class="mt-2 grid gap-2 text-sm sm:grid-cols-[10rem_1fr]">
            <dt class="text-muted">Property types</dt>
            <dd>{{ describeTypes(criteria) }}</dd>
            <dt class="text-muted">Location</dt>
            <dd>{{ describeLocation(criteria) }}</dd>
          </dl>
          <p class="mt-3 text-sm text-muted">Set by the Deal Marketplace team. You and your investors see deals that match these.</p>
        </section>
      </UCard>

      <UCard class="mt-6">
        <form class="space-y-5" novalidate @submit.prevent="save">
          <p v-if="errors.form" role="alert" class="text-sm text-error">{{ errors.form }}</p>
          <UFormField label="Display name" name="display_name" :error="errors.display_name || undefined">
            <UInput v-model="form.display_name" type="text" :maxlength="100" required class="w-full" />
            <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
          </UFormField>
          <UFormField label="Bio" name="bio" help="Shown on your landing page. Up to 1,000 characters." :error="errors.bio || undefined">
            <UTextarea v-model="form.bio" :rows="5" :maxlength="1000" class="w-full" />
            <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
          </UFormField>
          <UButton type="submit" :loading="saving" :label="saving ? 'Saving...' : 'Save profile'" />
          <p class="text-sm text-success" aria-live="polite">{{ status }}</p>
        </form>
      </UCard>
    </template>
  </main>
</template>
