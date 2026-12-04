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
// UButton is a component, so its ref is an instance; focus its root element.
const confirmButton = ref<{ $el: HTMLElement } | null>(null)

// The trigger button disappears when the confirm opens, so move focus deliberately (F-16).
watch(confirming, async (action, previous) => {
  await nextTick()
  if (action) confirmButton.value?.$el?.focus()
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
  <UCard class="mt-6">
    <section aria-labelledby="reservation-heading">
      <h2 id="reservation-heading" ref="heading" tabindex="-1" class="font-semibold text-highlighted focus:outline-none">Reservation</h2>

      <template v-if="deal.status === 'sold'">
        <p class="mt-2 text-muted">This deal has been sold.</p>
      </template>

      <template v-else-if="reservation">
        <template v-if="reservation.is_mine">
          <p class="mt-2">You hold this deal. <span class="font-semibold">{{ timeLeft }} left</span>.</p>
          <UButton v-if="!confirming" class="mt-3" color="neutral" variant="outline" label="Cancel reservation" @click="confirming = 'cancel'" />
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
          <p class="mt-2 text-muted">Reserving gives you an exclusive 72-hour window on this deal.</p>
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
            <UButton ref="confirmButton" :loading="busy" :label="busy ? 'Working...' : CONFIRM[confirming].button" @click="run(confirming)" />
            <UButton color="neutral" variant="outline" label="Back" :disabled="busy" @click="confirming = null" />
          </div>
        </template>
      </UAlert>

      <p class="mt-3 text-sm" aria-live="polite">{{ status }}</p>
    </section>
  </UCard>
</template>
