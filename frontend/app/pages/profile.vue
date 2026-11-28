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

const inputClass = 'mt-1 w-full rounded-md border border-gray-300 px-3 py-2'
</script>

<template>
  <main class="mx-auto max-w-2xl p-8">
    <NuxtLink to="/" class="text-sm text-gray-600 underline">Home</NuxtLink>
    <h1 class="mt-2 text-2xl font-semibold">My profile</h1>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-gray-600">Loading...</p>
    <p v-else-if="state === 'error'" class="mt-6 text-red-600" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <template v-else>
      <section class="mt-6 rounded-lg bg-white p-6 shadow-sm" aria-labelledby="link-heading">
        <h2 id="link-heading" class="font-semibold">Your landing page</h2>
        <div class="mt-2 flex flex-wrap items-center gap-3">
          <a :href="url" class="break-all text-sm underline" target="_blank" rel="noopener">{{ url }}</a>
          <button type="button" class="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium hover:bg-gray-100" @click="copy">Copy</button>
        </div>
        <p class="mt-1 text-sm text-gray-600" aria-live="polite">{{ copyStatus }}</p>
      </section>

      <section v-if="criteria" class="mt-6 rounded-lg bg-white p-6 shadow-sm" aria-labelledby="specialisms-heading">
        <h2 id="specialisms-heading" class="font-semibold">Your specialisms</h2>
        <dl class="mt-2 grid gap-2 text-sm sm:grid-cols-[10rem_1fr]">
          <dt class="text-gray-600">Property types</dt>
          <dd>{{ describeTypes(criteria) }}</dd>
          <dt class="text-gray-600">Location</dt>
          <dd>{{ describeLocation(criteria) }}</dd>
        </dl>
        <p class="mt-3 text-sm text-gray-600">Set by the Deal Marketplace team. You and your investors see deals that match these.</p>
      </section>

      <form class="mt-6 space-y-5 rounded-lg bg-white p-6 shadow-sm" novalidate @submit.prevent="save">
        <p v-if="errors.form" role="alert" class="text-sm text-red-600">{{ errors.form }}</p>
        <div>
          <label for="display_name" class="block text-sm font-medium">Display name</label>
          <input id="display_name" v-model="form.display_name" type="text" maxlength="100" required :class="inputClass" :aria-invalid="errors.display_name ? 'true' : undefined" :aria-describedby="errors.display_name ? 'display_name-error' : undefined">
          <p v-if="errors.display_name" id="display_name-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.display_name }}</p>
        </div>
        <div>
          <label for="bio" class="block text-sm font-medium">Bio</label>
          <textarea id="bio" v-model="form.bio" rows="5" maxlength="1000" :class="inputClass" :aria-invalid="errors.bio ? 'true' : undefined" :aria-describedby="errors.bio ? 'bio-hint bio-error' : 'bio-hint'" />
          <p id="bio-hint" class="mt-1 text-sm text-gray-600">Shown on your landing page. Up to 1,000 characters.</p>
          <p v-if="errors.bio" id="bio-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.bio }}</p>
        </div>
        <button type="submit" class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50" :disabled="saving">
          {{ saving ? 'Saving...' : 'Save profile' }}
        </button>
        <p class="text-sm text-green-700" aria-live="polite">{{ status }}</p>
      </form>
    </template>
  </main>
</template>
