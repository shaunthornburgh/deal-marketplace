<script setup lang="ts">
import { channelFromVia, validationFields, type PartnerProfile } from '~/composables/usePartners'

definePageMeta({ layout: 'public' })

const FIELD_MESSAGES: Record<string, string> = {
  name: 'Enter your name.',
  email: 'Enter a valid email address.',
  phone: 'Enter a phone number with at least 7 digits.',
}

const route = useRoute()
const { user } = useAuth()
const { landing, requestAccess } = usePartners()
const slug = String(route.params.slug)
// The channel the link was tagged with (?via=link|qr|share); sent with the visit and any request.
const via = typeof route.query.via === 'string' ? route.query.via : undefined
const channel = channelFromVia(via)

const profile = ref<PartnerProfile | null>(null)
const state = ref<'loading' | 'ready' | 'not-found' | 'error'>('loading')
const form = reactive({ name: '', email: '', phone: '' })
const errors = ref<Record<string, string>>({})
const sending = ref(false)
const status = ref('')

onMounted(async () => {
  try {
    profile.value = await landing(slug, via)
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
    await requestAccess(slug, { ...form, channel })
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

</script>

<template>
  <main class="mx-auto max-w-xl px-4 py-8">
    <p v-if="state === 'loading'" class="mt-16 text-center text-sm text-muted">Loading...</p>
    <p v-else-if="state === 'not-found'" class="mt-16 text-center" role="alert">This page doesn't exist.</p>
    <p v-else-if="state === 'error'" class="mt-16 text-center text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <template v-else-if="profile">
      <p class="text-sm uppercase tracking-wide text-muted">Deal Marketplace</p>
      <h1 class="mt-2 text-3xl font-semibold text-highlighted">{{ profile.display_name }}</h1>
      <p v-if="profile.bio" class="mt-4 whitespace-pre-line text-default">{{ profile.bio }}</p>
      <p class="mt-4 text-default">
        Private, invite-only access to analysed UK development and residential property deals.
      </p>

      <UCard v-if="!user" class="mt-8">
        <section aria-labelledby="request-heading">
          <h2 id="request-heading" class="text-lg font-semibold text-highlighted">Request an invite</h2>
          <form class="mt-4 space-y-4" novalidate @submit.prevent="submit">
            <p v-if="errors.form" role="alert" class="text-sm text-error">{{ errors.form }}</p>
            <UFormField label="Name" name="name" :error="errors.name || undefined">
              <UInput v-model="form.name" type="text" autocomplete="name" :maxlength="100" required class="w-full" />
              <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
            </UFormField>
            <UFormField label="Email" name="email" :error="errors.email || undefined">
              <UInput v-model="form.email" type="email" autocomplete="email" required class="w-full" />
              <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
            </UFormField>
            <UFormField label="Phone" name="phone" :error="errors.phone || undefined">
              <UInput v-model="form.phone" type="tel" autocomplete="tel" :maxlength="20" required class="w-full" />
              <template #error="{ error: message }"><span v-if="message" role="alert">{{ message }}</span></template>
            </UFormField>
            <UButton type="submit" block :loading="sending" :label="sending ? 'Sending...' : 'Request an invite'" />
          </form>
          <p class="mt-4 text-sm text-success" aria-live="polite">{{ status }}</p>
        </section>
      </UCard>
    </template>
  </main>
</template>
