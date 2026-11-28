<script setup lang="ts">
import { validationFields, type PartnerProfile } from '~/composables/usePartners'

const FIELD_MESSAGES: Record<string, string> = {
  name: 'Enter your name.',
  email: 'Enter a valid email address.',
  phone: 'Enter a phone number with at least 7 digits.',
}

const route = useRoute()
const { user } = useAuth()
const { landing, requestAccess } = usePartners()
const slug = String(route.params.slug)

const profile = ref<PartnerProfile | null>(null)
const state = ref<'loading' | 'ready' | 'not-found' | 'error'>('loading')
const form = reactive({ name: '', email: '', phone: '' })
const errors = ref<Record<string, string>>({})
const sending = ref(false)
const status = ref('')

onMounted(async () => {
  try {
    profile.value = await landing(slug)
    state.value = 'ready'
  } catch (err) {
    state.value = errorStatus(err) === 404 ? 'not-found' : 'error'
  }
})

async function submit() {
  if (!profile.value) return
  sending.value = true
  errors.value = {}
  status.value = ''
  try {
    await requestAccess(slug, { ...form })
    status.value = `Thanks, ${profile.value.display_name} will be in touch.`
    Object.assign(form, { name: '', email: '', phone: '' })
  } catch (err) {
    const code = errorStatus(err)
    if (code === 422) errors.value = validationFields(err, FIELD_MESSAGES)
    else if (code === 404) state.value = 'not-found'
    else errors.value = { form: UNEXPECTED_ERROR }
  } finally {
    sending.value = false
  }
}

const inputClass = 'mt-1 w-full rounded-md border border-gray-300 px-3 py-2'
</script>

<template>
  <main class="mx-auto max-w-xl p-8">
    <p v-if="state === 'loading'" class="mt-16 text-center text-sm text-gray-600">Loading...</p>
    <p v-else-if="state === 'not-found'" class="mt-16 text-center" role="alert">This page doesn't exist.</p>
    <p v-else-if="state === 'error'" class="mt-16 text-center text-red-600" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <template v-else-if="profile">
      <p class="text-sm uppercase tracking-wide text-gray-500">Deal Marketplace</p>
      <h1 class="mt-2 text-3xl font-semibold">{{ profile.display_name }}</h1>
      <p v-if="profile.bio" class="mt-4 whitespace-pre-line text-gray-700">{{ profile.bio }}</p>
      <p class="mt-4 text-gray-700">
        Private, invite-only access to analysed UK commercial and mixed-use property deals.
      </p>

      <section v-if="!user" class="mt-8 rounded-lg bg-white p-6 shadow-sm" aria-labelledby="request-heading">
        <h2 id="request-heading" class="text-lg font-semibold">Request an invite</h2>
        <form class="mt-4 space-y-4" novalidate @submit.prevent="submit">
          <p v-if="errors.form" role="alert" class="text-sm text-red-600">{{ errors.form }}</p>
          <div>
            <label for="req-name" class="block text-sm font-medium">Name</label>
            <input id="req-name" v-model="form.name" type="text" autocomplete="name" maxlength="100" required :class="inputClass" :aria-invalid="errors.name ? 'true' : undefined" :aria-describedby="errors.name ? 'req-name-error' : undefined">
            <p v-if="errors.name" id="req-name-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.name }}</p>
          </div>
          <div>
            <label for="req-email" class="block text-sm font-medium">Email</label>
            <input id="req-email" v-model="form.email" type="email" autocomplete="email" required :class="inputClass" :aria-invalid="errors.email ? 'true' : undefined" :aria-describedby="errors.email ? 'req-email-error' : undefined">
            <p v-if="errors.email" id="req-email-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.email }}</p>
          </div>
          <div>
            <label for="req-phone" class="block text-sm font-medium">Phone</label>
            <input id="req-phone" v-model="form.phone" type="tel" autocomplete="tel" maxlength="20" required :class="inputClass" :aria-invalid="errors.phone ? 'true' : undefined" :aria-describedby="errors.phone ? 'req-phone-error' : undefined">
            <p v-if="errors.phone" id="req-phone-error" role="alert" class="mt-1 text-sm text-red-600">{{ errors.phone }}</p>
          </div>
          <button type="submit" class="w-full rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50" :disabled="sending">
            {{ sending ? 'Sending...' : 'Request an invite' }}
          </button>
        </form>
        <p class="mt-4 text-sm text-green-700" aria-live="polite">{{ status }}</p>
      </section>
    </template>
  </main>
</template>
