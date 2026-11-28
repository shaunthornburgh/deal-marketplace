<script setup lang="ts">
import type { DealFieldErrors } from '~/components/DealForm.vue'
import { dealFieldErrors, type Deal, type DealInput } from '~/composables/useDeals'

const UPLOAD_ERRORS: Record<number, string> = {
  409: 'This deal already has the maximum of 20 photos.',
  413: 'is larger than 10 MB.',
  415: "isn't a JPEG, PNG or WebP image.",
}

const route = useRoute()
const { get, update, uploadPhoto, removePhoto, photoSrc } = useDeals()
const id = String(route.params.id)

const deal = ref<Deal | null>(null)
const state = ref<'loading' | 'ready' | 'not-found' | 'error'>('loading')
const submitting = ref(false)
const errors = ref<DealFieldErrors>({})
const saved = ref(false)

const uploading = ref(false)
const uploadErrors = ref<string[]>([])
const removingId = ref<string | null>(null)
const photoError = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

onMounted(async () => {
  try {
    deal.value = await get(id)
    state.value = 'ready'
  } catch (err) {
    const status = errorStatus(err)
    state.value = status === 404 || status === 422 ? 'not-found' : 'error'
  }
})

async function save(payload: DealInput) {
  submitting.value = true
  errors.value = {}
  saved.value = false
  try {
    deal.value = await update(id, payload)
    saved.value = true
  } catch (err) {
    errors.value = errorStatus(err) === 422 ? dealFieldErrors(err) : { form: UNEXPECTED_ERROR }
  } finally {
    submitting.value = false
  }
}

async function upload(event: Event) {
  const files = Array.from((event.target as HTMLInputElement).files ?? [])
  if (!files.length || !deal.value) return
  uploading.value = true
  uploadErrors.value = []
  for (const file of files) {
    try {
      const photo = await uploadPhoto(id, file)
      deal.value.photos.push(photo)
    } catch (err) {
      const status = errorStatus(err)
      const message = status !== undefined ? UPLOAD_ERRORS[status] : undefined
      if (status === 409 && message) {
        uploadErrors.value.push(message)
        break
      }
      uploadErrors.value.push(message ? `${file.name} ${message}` : `${file.name}: ${UNEXPECTED_ERROR}`)
    }
  }
  uploading.value = false
  if (fileInput.value) fileInput.value.value = ''
}

async function remove(photoId: string) {
  if (!deal.value) return
  removingId.value = photoId
  photoError.value = ''
  try {
    await removePhoto(id, photoId)
    deal.value.photos = deal.value.photos.filter((photo) => photo.id !== photoId)
  } catch {
    photoError.value = UNEXPECTED_ERROR
  } finally {
    removingId.value = null
  }
}
</script>

<template>
  <main class="mx-auto max-w-3xl p-8">
    <NuxtLink :to="`/deals/${id}`" class="text-sm text-gray-600 underline">Back to deal</NuxtLink>

    <p v-if="state === 'loading'" class="mt-6 text-sm text-gray-600" aria-live="polite">Loading deal...</p>
    <p v-else-if="state === 'not-found'" class="mt-6" role="alert">
      Deal not found. <NuxtLink to="/deals" class="font-medium underline">Back to deals</NuxtLink>
    </p>
    <p v-else-if="state === 'error'" class="mt-6 text-red-600" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <template v-else-if="deal">
      <h1 class="mt-2 text-2xl font-semibold">Edit deal</h1>

      <section class="mt-6 rounded-lg bg-white p-6 shadow-sm" aria-labelledby="photos-heading">
        <h2 id="photos-heading" class="font-semibold">Photos ({{ deal.photos.length }}/20)</h2>
        <ul v-if="deal.photos.length" class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <li v-for="(photo, index) in deal.photos" :key="photo.id" class="relative">
            <img :src="photoSrc(photo)" :alt="`${deal.title} photo ${index + 1}`" loading="lazy" class="h-28 w-full rounded-md object-cover">
            <button
              type="button"
              class="mt-1 text-sm text-red-700 underline disabled:opacity-50"
              :disabled="removingId === photo.id"
              :aria-label="`Remove photo ${index + 1}`"
              @click="remove(photo.id)"
            >
              {{ removingId === photo.id ? 'Removing...' : 'Remove' }}
            </button>
          </li>
        </ul>
        <p v-else class="mt-2 text-sm text-gray-600">No photos yet.</p>
        <div class="mt-4">
          <label for="photo-upload" class="block text-sm font-medium">Add photos (JPEG, PNG or WebP, up to 10 MB each)</label>
          <input
            id="photo-upload"
            ref="fileInput"
            type="file"
            multiple
            accept="image/jpeg,image/png,image/webp"
            class="mt-1 text-sm"
            :disabled="uploading || deal.photos.length >= 20"
            @change="upload"
          >
          <p v-if="uploading" aria-live="polite" class="mt-1 text-sm text-gray-600">Uploading...</p>
        </div>
        <ul v-if="uploadErrors.length || photoError" role="alert" class="mt-2 space-y-1 text-sm text-red-600">
          <li v-for="message in uploadErrors" :key="message">{{ message }}</li>
          <li v-if="photoError">{{ photoError }}</li>
        </ul>
      </section>

      <DealForm class="mt-6" :initial="deal" :submitting="submitting" :errors="errors" submit-label="Save changes" @submit="save" />
      <p v-if="saved" aria-live="polite" class="mt-3 text-sm text-green-700">
        Saved. <NuxtLink :to="`/deals/${id}`" class="font-medium underline">View deal</NuxtLink>
      </p>
    </template>
  </main>
</template>
