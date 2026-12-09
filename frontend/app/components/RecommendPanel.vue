<script setup lang="ts">
import type { RecommendTarget } from '~/composables/usePartners'

// Partner recommend / send deal (feature 10). Shown to partners on a deal that isn't sold.
const props = defineProps<{ dealId: string }>()
const { recommendTargets, recommendDeal, sendDeal } = usePartners()

const NOTE_MAX = 500
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

const ERRORS: Record<string, string> = {
  deal_not_found: 'This deal is no longer available.',
  deal_sold: 'This deal has been sold.',
  investor_not_found: 'This investor is no longer linked to you.',
  not_eligible: "This investor can't see this deal.",
  user_exists: "This person already has an account. If they're one of your investors, recommend the deal instead.",
  invite_pending: 'This person already has a pending invite.',
  email_failed: "We couldn't send the email. Try again.",
}

const investors = ref<RecommendTarget[]>([])
const listState = ref<'loading' | 'ready' | 'error'>('loading')
const note = ref('')
const email = ref('')
const emailError = ref('')
const busy = ref<string | null>(null) // investor id, or 'send'
const status = ref('')

async function load() {
  try {
    investors.value = (await recommendTargets(props.dealId)).investors
    listState.value = 'ready'
  } catch {
    listState.value = 'error'
  }
}

onMounted(load)
watch(email, () => {
  emailError.value = ''
})

function messageFor(err: unknown, investor?: RecommendTarget): string {
  const detail = errorDetail(err)
  if (detail === 'already_recommended' && investor) return `You've already recommended this deal to ${investor.name}.`
  return (detail && ERRORS[detail]) || UNEXPECTED_ERROR
}

async function recommend(investor: RecommendTarget) {
  busy.value = investor.id
  status.value = ''
  try {
    await recommendDeal(props.dealId, { investor_id: investor.id, note: note.value })
    status.value = `Recommended to ${investor.name} and emailed them.`
    note.value = ''
  } catch (err) {
    status.value = messageFor(err, investor)
  } finally {
    busy.value = null
    await load()
  }
}

async function send() {
  status.value = ''
  const value = email.value.trim()
  if (!EMAIL_RE.test(value)) {
    emailError.value = 'Enter a valid email address.'
    return
  }
  busy.value = 'send'
  try {
    const sent = await sendDeal(props.dealId, { email: value, note: note.value })
    status.value = `Invite sent to ${sent.email}.`
    email.value = ''
    note.value = ''
  } catch (err) {
    if (errorStatus(err) === 422) emailError.value = 'Enter a valid email address.'
    else status.value = messageFor(err)
  } finally {
    busy.value = null
  }
}

function formatDate(value: string) {
  return new Date(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}
</script>

<template>
  <UCard class="mt-6">
    <section aria-labelledby="recommend-heading">
      <h2 id="recommend-heading" class="font-semibold text-highlighted">Recommend this deal</h2>
      <p class="mt-1 text-sm text-toned">
        Recommend it to one of your investors, or email it to someone new with an invite to join.
      </p>

      <UFormField
        class="mt-4"
        label="Note (optional)"
        name="recommend-note"
        :help="`${note.length} / ${NOTE_MAX} characters`"
      >
        <UTextarea v-model="note" :rows="3" :maxlength="NOTE_MAX" class="w-full" />
      </UFormField>

      <div class="mt-6 grid gap-6 md:grid-cols-2">
        <section aria-labelledby="recommend-investors-heading" class="min-w-0">
          <h3 id="recommend-investors-heading" class="text-sm font-medium text-highlighted">Your investors</h3>
          <p v-if="listState === 'loading'" class="mt-2 text-sm text-muted">Loading investors...</p>
          <p v-else-if="listState === 'error'" class="mt-2 text-sm text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>
          <p v-else-if="!investors.length" class="mt-2 text-sm text-toned">You have no linked investors yet.</p>
          <ul v-else class="mt-2 divide-y divide-default">
            <li v-for="investor in investors" :key="investor.id" class="flex flex-wrap items-center justify-between gap-2 py-2">
              <div class="min-w-0">
                <p class="font-medium text-highlighted">{{ investor.name }}</p>
                <p class="break-all text-sm text-toned">{{ investor.email }}</p>
              </div>
              <p v-if="investor.recommended_at" class="text-sm text-toned">
                Recommended {{ formatDate(investor.recommended_at) }}
              </p>
              <p v-else-if="!investor.eligible" class="text-sm text-toned">Can't see this deal (their requirements)</p>
              <UButton
                v-else
                size="sm"
                label="Recommend"
                :aria-label="`Recommend to ${investor.name}`"
                :loading="busy === investor.id"
                :disabled="busy !== null && busy !== investor.id"
                @click="recommend(investor)"
              />
            </li>
          </ul>
        </section>

        <section aria-labelledby="send-heading" class="min-w-0">
          <h3 id="send-heading" class="text-sm font-medium text-highlighted">Send to someone new</h3>
          <form class="mt-2 space-y-3" novalidate @submit.prevent="send">
            <UFormField label="Email" name="send-email" :error="emailError || undefined">
              <UInput v-model="email" type="email" autocomplete="off" class="w-full" />
              <template #error="{ error: message }">
                <span v-if="message" role="alert">{{ message }}</span>
              </template>
            </UFormField>
            <UButton
              type="submit"
              icon="i-lucide-send"
              label="Send invite with this deal"
              :loading="busy === 'send'"
              :disabled="busy !== null && busy !== 'send'"
            />
          </form>
        </section>
      </div>

      <p class="mt-4 text-sm" aria-live="polite">{{ status }}</p>
    </section>
  </UCard>
</template>
