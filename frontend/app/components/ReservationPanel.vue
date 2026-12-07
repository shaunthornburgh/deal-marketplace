<script setup lang="ts">
import { formatTimeLeft, timeUntil, type Deal } from '~/composables/useDeals'

type Action = 'reserve' | 'cancel' | 'stop' | 'release' | 'sell'

const CONFIRM: Record<Action, { title: string; button: string }> = {
  reserve: { title: "Reserve this deal? You'll continue to Stripe's secure page to place a £1,000 hold on your card.", button: 'Continue to payment' },
  cancel: { title: 'Cancel your reservation? Your £1,000 hold is released, and you will not be able to reserve this deal again for 24 hours.', button: 'Cancel reservation' },
  stop: { title: 'Stop reserving? The deal becomes available to others again.', button: 'Stop reserving' },
  release: { title: 'Release this reservation? The deal becomes available to everyone again.', button: 'Release reservation' },
  sell: { title: 'Mark this deal as sold to the reserving investor? This cannot be undone.', button: 'Mark sold' },
}

const props = defineProps<{ deal: Deal }>()
const emit = defineEmits<{ changed: [] }>()
const { user } = useAuth()
const { reserve, cancelReservation, release, sell } = useDeals()
const route = useRoute()
const router = useRouter()

const isOperator = computed(() => user.value?.role === 'operator')
const isInvestor = computed(() => user.value?.role === 'investor')
const reservation = computed(() => props.deal.reservation)
const mineStatus = computed(() => (reservation.value?.is_mine ? reservation.value.status : null))

const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | undefined
let poll: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  timer = setInterval(() => {
    now.value = Date.now()
    if (reservation.value && timeUntil(reservation.value.expires_at, now.value) <= 0) emit('changed')
  }, 60_000)
  handleReturn()
})
onUnmounted(() => {
  clearInterval(timer)
  clearInterval(poll)
})

const timeLeft = computed(() =>
  reservation.value ? formatTimeLeft(Math.max(0, timeUntil(reservation.value.expires_at, now.value))) : '',
)

const confirming = ref<Action | null>(null)
const heading = ref<HTMLElement | null>(null)
// UButton is a component, so its ref is an instance; focus its root element.
const confirmButton = ref<{ $el: HTMLElement } | null>(null)

// The trigger button disappears when the confirm opens, so move focus deliberately (F-16).
watch(confirming, async (action, previous) => {
  await nextTick()
  if (action) confirmButton.value?.$el?.focus()
  else if (previous) heading.value?.focus()
})
const busy = ref(false)
const redirecting = ref(false)
const status = ref('')

/** Back from Stripe Checkout: say what happened, then drop the query so a refresh doesn't repeat it. */
function handleReturn() {
  const outcome = route.query.reserve
  if (outcome !== 'success' && outcome !== 'cancelled') return
  const { reserve: _, ...query } = route.query
  router.replace({ path: route.path, query, hash: route.hash })
  if (outcome === 'cancelled') {
    status.value = mineStatus.value === 'pending'
      ? `Payment not completed. This deal is held for you for ${timeLeft.value}.`
      : 'Payment not completed.'
    return
  }
  if (mineStatus.value === 'active') {
    status.value = 'Reserved. You have 72 hours.'
    return
  }
  // The webhook usually lands within seconds; reload the deal until it does.
  status.value = 'Payment authorised. Confirming your reservation...'
  let attempts = 0
  poll = setInterval(() => {
    attempts += 1
    if (mineStatus.value === 'active') {
      clearInterval(poll)
      status.value = 'Reserved. You have 72 hours.'
    } else if (attempts > 10) {
      clearInterval(poll)
      status.value = 'Still confirming your payment. Refresh this page in a minute.'
    } else {
      emit('changed')
    }
  }, 2_000)
}

function messageFor(err: unknown): string {
  switch (errorDetail(err)) {
    case 'deal_not_available':
      emit('changed')
      return 'Someone has just reserved this deal.'
    case 'already_reserving':
      return 'You already have a reservation in progress. Cancel it or let it finish first.'
    case 'cooldown': {
      const retryAfter = (err as { data?: { retry_after?: string } }).data?.retry_after
      return retryAfter
        ? `You can reserve this deal again in ${formatTimeLeft(Math.max(0, timeUntil(retryAfter)))}.`
        : 'You recently held this deal. Try again later.'
    }
    case 'payments_unavailable':
      return "Payments aren't set up yet. Try again later."
    case 'payment_provider_error':
      return "We couldn't reach the payment provider. Try again."
    case 'no_active_reservation':
    case 'reservation_not_found':
      emit('changed')
      return 'This reservation has already ended.'
    default:
      return UNEXPECTED_ERROR
  }
}

const DONE: Record<Exclude<Action, 'reserve'>, string> = {
  cancel: 'Your reservation was cancelled.',
  stop: 'You stopped reserving this deal.',
  release: 'Reservation released.',
  sell: 'Deal marked as sold.',
}

/** Start or resume the deposit hold, then hand over to Stripe's hosted page. */
async function toCheckout() {
  busy.value = true
  status.value = ''
  try {
    const { checkout_url } = await reserve(props.deal.id)
    redirecting.value = true
    window.location.href = checkout_url
  } catch (err) {
    confirming.value = null
    status.value = messageFor(err)
    busy.value = false
  }
}

async function run(action: Action) {
  if (action === 'reserve') return toCheckout()
  busy.value = true
  status.value = ''
  try {
    const call = { cancel: cancelReservation, stop: cancelReservation, release, sell }[action]
    await call(props.deal.id)
    confirming.value = null
    status.value = DONE[action]
    emit('changed')
  } catch (err) {
    confirming.value = null
    status.value = messageFor(err)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UCard class="mt-6">
    <section aria-labelledby="reservation-heading">
      <h2 id="reservation-heading" ref="heading" tabindex="-1" class="font-semibold text-highlighted focus:outline-none">Reservation</h2>

      <template v-if="deal.status === 'sold'">
        <p class="mt-2 text-muted">This deal has been sold.</p>
      </template>

      <template v-else-if="reservation">
        <template v-if="mineStatus === 'pending'">
          <p class="mt-2">Waiting for your payment. This deal is held for you for <span class="font-semibold">{{ timeLeft }}</span>.</p>
          <div v-if="!confirming" class="mt-3 flex flex-wrap gap-2">
            <UButton :loading="busy" :label="redirecting ? 'Opening Stripe...' : 'Continue to payment'" @click="toCheckout" />
            <UButton color="neutral" variant="outline" label="Cancel" :disabled="busy" @click="confirming = 'stop'" />
          </div>
        </template>
        <template v-else-if="mineStatus === 'active'">
          <p class="mt-2">You hold this deal. <span class="font-semibold">{{ timeLeft }} left</span>.</p>
          <p class="mt-1 text-sm text-toned">Your £1,000 deposit is held on your card.</p>
          <UButton v-if="!confirming" class="mt-3" color="neutral" variant="outline" label="Cancel reservation" @click="confirming = 'cancel'" />
        </template>
        <template v-else-if="isOperator && reservation.reserved_by && reservation.status === 'pending'">
          <p class="mt-2">
            Payment in progress by <span class="font-medium">{{ reservation.reserved_by.name }}</span>
            ({{ reservation.reserved_by.email }}). Held for {{ timeLeft }}.
          </p>
        </template>
        <template v-else-if="isOperator && reservation.reserved_by">
          <p class="mt-2">
            Reserved by <span class="font-medium">{{ reservation.reserved_by.name }}</span>
            ({{ reservation.reserved_by.email }}). {{ timeLeft }} left.
          </p>
          <div v-if="!confirming" class="mt-3 flex flex-wrap gap-2">
            <UButton label="Mark sold" @click="confirming = 'sell'" />
            <UButton color="neutral" variant="outline" label="Release" @click="confirming = 'release'" />
          </div>
        </template>
        <p v-else class="mt-2 text-muted">Reserved, available again in {{ timeLeft }} if not completed.</p>
      </template>

      <template v-else>
        <template v-if="isInvestor">
          <p class="mt-2 text-muted">
            Reserving gives you an exclusive 72-hour window. You authorise a £1,000 hold on your card through Stripe.
            It is only charged if the sale completes, and released otherwise.
          </p>
          <UButton v-if="!confirming" class="mt-3" size="lg" label="Reserve for 72 hours" @click="confirming = 'reserve'" />
        </template>
        <p v-else class="mt-2 text-muted">Available. Investors can reserve it for 72 hours.</p>
      </template>

      <UAlert
        v-if="confirming"
        class="mt-4"
        color="neutral"
        variant="subtle"
        role="alertdialog"
        aria-labelledby="reservation-confirm-title"
      >
        <template #title>
          <span id="reservation-confirm-title">{{ CONFIRM[confirming].title }}</span>
        </template>
        <template #description>
          <div class="mt-2 flex gap-2">
            <UButton
              ref="confirmButton"
              :loading="busy"
              :label="redirecting ? 'Opening Stripe...' : busy ? 'Working...' : CONFIRM[confirming].button"
              @click="run(confirming)"
            />
            <UButton color="neutral" variant="outline" label="Back" :disabled="busy" @click="confirming = null" />
          </div>
        </template>
      </UAlert>

      <p class="mt-3 text-sm" aria-live="polite">{{ status }}</p>
    </section>
  </UCard>
</template>
