<script setup lang="ts">
import type { ChannelActivity, InviteChannel, WindowCount } from '~/composables/usePartners'

// Partner invite tools (feature 9): personal link, QR code, share sheet and the invite funnel.
const CHANNEL_LABELS: Record<InviteChannel, string> = {
  link: 'Link',
  qr: 'QR code',
  share: 'Share',
  direct: 'Direct / other',
}

const { inviteLink, inviteActivity, inviteQrSrc, inviteQrDownload } = usePartners()

const baseUrl = ref('')
const linkState = ref<'loading' | 'ready' | 'error'>('loading')
const activity = ref<ChannelActivity[]>([])
const activityState = ref<'loading' | 'ready' | 'error'>('loading')
const status = ref('')

const linkUrl = computed(() => `${baseUrl.value}?via=link`)
const shareUrl = computed(() => `${baseUrl.value}?via=share`)
const noActivity = computed(() =>
  activity.value.every(c => [c.visits, c.requests, c.joined].every(w => w.all_time === 0)),
)

onMounted(async () => {
  const [link, counts] = await Promise.allSettled([inviteLink(), inviteActivity()])
  if (link.status === 'fulfilled') {
    baseUrl.value = link.value.url
    linkState.value = 'ready'
  } else {
    linkState.value = 'error'
  }
  if (counts.status === 'fulfilled') {
    activity.value = counts.value.channels
    activityState.value = 'ready'
  } else {
    activityState.value = 'error'
  }
})

async function copy(url: string, done: string) {
  status.value = ''
  try {
    await navigator.clipboard.writeText(url)
    status.value = done
  } catch {
    status.value = "Couldn't copy. Select the link and copy it."
  }
}

async function share() {
  status.value = ''
  if (typeof navigator.share !== 'function') {
    await copy(shareUrl.value, 'Share link copied.')
    return
  }
  try {
    await navigator.share({ title: 'Deal Marketplace', text: 'Join me on Deal Marketplace', url: shareUrl.value })
  } catch (err) {
    // Closing the share sheet is not an error worth reporting.
    if (!(err instanceof DOMException && err.name === 'AbortError')) {
      await copy(shareUrl.value, 'Share link copied.')
    }
  }
}

function pair(count: WindowCount) {
  return `${count.last_30_days} / ${count.all_time}`
}
</script>

<template>
  <UCard class="mt-6">
    <section aria-labelledby="invite-tools-heading">
      <h2 id="invite-tools-heading" class="text-lg font-semibold text-highlighted">Your invite link</h2>
      <p class="mt-1 text-sm text-toned">
        Share your personal page. People who request access through it are linked to you when they join.
      </p>

      <p v-if="linkState === 'loading'" class="mt-4 text-sm text-muted">Loading your link...</p>
      <p v-else-if="linkState === 'error'" class="mt-4 text-sm text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>
      <div v-else class="mt-4 grid gap-6 md:grid-cols-[minmax(0,1fr)_auto]">
        <div class="min-w-0 space-y-4">
          <UFormField label="Invite link" name="invite-link">
            <div class="flex flex-wrap gap-2">
              <UInput :model-value="linkUrl" readonly class="min-w-0 flex-1" @focus="($event.target as HTMLInputElement).select()" />
              <UButton icon="i-lucide-copy" label="Copy link" @click="copy(linkUrl, 'Link copied.')" />
            </div>
          </UFormField>
          <UButton color="neutral" variant="outline" icon="i-lucide-share-2" label="Share" @click="share" />
        </div>

        <figure class="flex flex-col items-start gap-2 md:items-center">
          <!-- Always dark on white, in both colour modes, so phones can scan it. -->
          <img :src="inviteQrSrc" alt="QR code for your invite link" width="192" height="192" class="size-48 rounded-md bg-white p-2 ring ring-default">
          <UButton :to="inviteQrDownload" external variant="link" icon="i-lucide-download" label="Download QR code" />
        </figure>
      </div>

      <p class="mt-3 text-sm" aria-live="polite">{{ status }}</p>

      <div class="mt-6">
        <p v-if="activityState === 'loading'" class="text-sm text-muted">Loading activity...</p>
        <p v-else-if="activityState === 'error'" class="text-sm text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>
        <template v-else>
          <div class="overflow-x-auto">
            <table class="w-full text-left text-sm">
              <caption class="mb-2 text-left font-medium text-highlighted">
                Invite activity <span class="font-normal text-toned">(last 30 days / all time)</span>
              </caption>
              <thead class="border-b border-default text-toned">
                <tr>
                  <th scope="col" class="py-2 pe-4 font-medium">Channel</th>
                  <th scope="col" class="py-2 pe-4 font-medium">Visits</th>
                  <th scope="col" class="py-2 pe-4 font-medium">Requests</th>
                  <th scope="col" class="py-2 font-medium">Joined</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-default">
                <tr v-for="row in activity" :key="row.channel">
                  <th scope="row" class="py-2 pe-4 font-medium text-highlighted">{{ CHANNEL_LABELS[row.channel] }}</th>
                  <td class="py-2 pe-4 tabular-nums">{{ pair(row.visits) }}</td>
                  <td class="py-2 pe-4 tabular-nums">{{ pair(row.requests) }}</td>
                  <td class="py-2 tabular-nums">{{ pair(row.joined) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="noActivity" class="mt-2 text-sm text-toned">No activity yet. Share your link to get started.</p>
        </template>
      </div>
    </section>
  </UCard>
</template>
