<script setup lang="ts">
import { formatTimeLeft, timeUntil, type Deal } from '~/composables/useDeals'

type Action = 'reserve' | 'cancel' | 'release' | 'sell'

const CONFIRM: Record<Action, { title: string; button: string }> = {
  reserve: { title: 'Reserve this deal for 72 hours? Nobody else can reserve it while you hold it.', button: 'Reserve for 72 hours' },
  cancel: { title: 'Cancel your reservation? You will not be able to reserve this deal again for 24 hours.', button: 'Cancel reservation' },
  release: { title: 'Release this reservation? The deal becomes available to everyone again.', button: 'Release reservation' },
  sell: { title: 'Mark this deal as sold to the reserving investor? This cannot be undone.', button: 'Mark sold' },
}

const props = defineProps<{ deal: Deal }>()
const emit = defineEmits<{ changed: [] }>()
const { user } = useAuth()
const { reserve, cancelReservation, release, sell } = useDeals()

const isOperator = computed(() => user.value?.role === 'operator')
const isInvestor = computed(() => user.value?.role === 'investor')
const reservation = computed(() => props.deal.reservation)

const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  timer = setInterval(() => {
    now.value = Date.now()
    if (reservation.value && timeUntil(reservation.value.expires_at, now.value) <= 0) emit('changed')
  }, 60_000)
})
onUnmounted(() => clearInterval(timer))

const timeLeft = computed(() =>
  reservation.value ? formatTimeLeft(Math.max(0, timeUntil(reservation.value.expires_at, now.value))) : '',
)

const confirming = ref<Action | null>(null)
const heading = ref<HTMLElement | null>(null)
const confirmButton = ref<HTMLButtonElement | null>(null)

// The trigger button disappears when the confirm opens, so move focus deliberately (F-16).
watch(confirming, async (action, previous) => {
  await nextTick()
  if (action) confirmButton.value?.focus()
  else if (previous) heading.value?.focus()
})
const busy = ref(false)
const status = ref('')

function messageFor(err: unknown): string {
  switch (errorDetail(err)) {
    case 'deal_not_available':
      emit('changed')
      return 'Someone has just reserved this deal.'
    case 'already_reserving':
      return 'You already have an active reservation. Cancel it or let it finish first.'
    case 'cooldown': {
      const retryAfter = (err as { data?: { retry_after?: string } }).data?.retry_after
      return retryAfter
        ? `You can reserve this deal again in ${formatTimeLeft(Math.max(0, timeUntil(retryAfter)))}.`
        : 'You recently held this deal. Try again later.'
    }
    case 'no_active_reservation':
    case 'reservation_not_found':
      emit('changed')
      return 'This reservation has already ended.'
    default:
      return UNEXPECTED_ERROR
  }
}

const DONE: Record<Action, string> = {
  reserve: 'Reserved. You have 72 hours.',
  cancel: 'Your reservation was cancelled.',
  release: 'Reservation released.',
  sell: 'Deal marked as sold.',
}

async function run(action: Action) {
  busy.value = true
  status.value = ''
  try {
    const call = { reserve, cancel: cancelReservation, release, sell }[action]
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
  <section class="mt-6 rounded-lg bg-white p-6 shadow-sm" aria-labelledby="reservation-heading">
    <h2 id="reservation-heading" ref="heading" tabindex="-1" class="font-semibold focus:outline-none">Reservation</h2>

    <template v-if="deal.status === 'sold'">
      <p class="mt-2 text-gray-700">This deal has been sold.</p>
    </template>

    <template v-else-if="reservation">
      <template v-if="reservation.is_mine">
        <p class="mt-2">You hold this deal. <span class="font-semibold">{{ timeLeft }} left</span>.</p>
        <button v-if="!confirming" type="button" class="mt-3 rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium hover:bg-gray-100" @click="confirming = 'cancel'">Cancel reservation</button>
      </template>
      <template v-else-if="isOperator && reservation.reserved_by">
        <p class="mt-2">
          Reserved by <span class="font-medium">{{ reservation.reserved_by.name }}</span>
          ({{ reservation.reserved_by.email }}). {{ timeLeft }} left.
        </p>
        <div v-if="!confirming" class="mt-3 flex flex-wrap gap-2">
          <button type="button" class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700" @click="confirming = 'sell'">Mark sold</button>
          <button type="button" class="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium hover:bg-gray-100" @click="confirming = 'release'">Release</button>
        </div>
      </template>
      <p v-else class="mt-2 text-gray-700">Reserved, available again in {{ timeLeft }} if not completed.</p>
    </template>

    <template v-else>
      <template v-if="isInvestor">
        <p class="mt-2 text-gray-700">Reserving gives you an exclusive 72-hour window on this deal.</p>
        <button v-if="!confirming" type="button" class="mt-3 rounded-md bg-gray-900 px-5 py-2.5 font-medium text-white hover:bg-gray-700" @click="confirming = 'reserve'">Reserve for 72 hours</button>
      </template>
      <p v-else class="mt-2 text-gray-700">Available. Investors can reserve it for 72 hours.</p>
    </template>

    <div v-if="confirming" class="mt-4 rounded-md border border-gray-300 bg-gray-50 p-4" role="alertdialog" aria-labelledby="reservation-confirm-title">
      <p id="reservation-confirm-title" class="font-medium">{{ CONFIRM[confirming].title }}</p>
      <div class="mt-3 flex gap-2">
        <button ref="confirmButton" type="button" class="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50" :disabled="busy" @click="run(confirming)">
          {{ busy ? 'Working...' : CONFIRM[confirming].button }}
        </button>
        <button type="button" class="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium" :disabled="busy" @click="confirming = null">Back</button>
      </div>
    </div>

    <p class="mt-3 text-sm" aria-live="polite">{{ status }}</p>
  </section>
</template>
