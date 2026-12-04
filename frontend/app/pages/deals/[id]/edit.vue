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
  <main class="mx-auto max-w-6xl px-4 py-8">
    <UButton :to="`/deals/${id}`" variant="link" color="neutral" class="px-0" label="Back to deal" />

    <p v-if="state === 'loading'" class="mt-6 text-sm text-muted">Loading deal...</p>
    <p v-else-if="state === 'not-found'" class="mt-6" role="alert">
      Deal not found. <ULink to="/deals" class="font-medium underline">Back to deals</ULink>
    </p>
    <p v-else-if="state === 'error'" class="mt-6 text-error" role="alert">{{ UNEXPECTED_ERROR }}</p>

    <template v-else-if="deal">
      <h1 class="mt-2 text-2xl font-semibold text-highlighted">Edit deal</h1>

      <UCard class="mt-6">
        <section aria-labelledby="photos-heading">
          <h2 id="photos-heading" class="font-semibold text-highlighted">Photos ({{ deal.photos.length }}/20)</h2>
          <ul v-if="deal.photos.length" class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
            <li v-for="(photo, index) in deal.photos" :key="photo.id" class="relative">
              <img :src="photoSrc(photo)" :alt="`${deal.title} photo ${index + 1}`" loading="lazy" class="h-28 w-full rounded-md object-cover">
              <UButton
                class="mt-1 px-0"
                variant="link"
                color="error"
                :disabled="removingId === photo.id"
                :aria-label="`Remove photo ${index + 1}`"
                :label="removingId === photo.id ? 'Removing...' : 'Remove'"
                @click="remove(photo.id)"
              />
            </li>
          </ul>
          <p v-else class="mt-2 text-sm text-muted">No photos yet.</p>
          <div class="mt-4">
            <!-- A native file input keeps the multi-file upload loop; UFormField's generated id would not label it. -->
            <label for="photo-upload" class="mb-1 block text-sm font-medium text-default">Add photos (JPEG, PNG or WebP, up to 10 MB each)</label>
            <input
              id="photo-upload"
              ref="fileInput"
              type="file"
              multiple
              accept="image/jpeg,image/png,image/webp"
              class="text-sm file:mr-3 file:rounded-md file:border-0 file:bg-elevated file:px-3 file:py-1.5 file:text-sm file:font-medium"
              :disabled="uploading || deal.photos.length >= 20"
              @change="upload"
            >
          </div>
          <p aria-live="polite" class="mt-1 text-sm text-muted">{{ uploading ? 'Uploading...' : '' }}</p>
          <ul v-if="uploadErrors.length || photoError" role="alert" class="mt-2 space-y-1 text-sm text-error">
            <li v-for="message in uploadErrors" :key="message">{{ message }}</li>
            <li v-if="photoError">{{ photoError }}</li>
          </ul>
        </section>
      </UCard>

      <DealForm class="mt-6" :initial="deal" :submitting="submitting" :errors="errors" submit-label="Save changes" @submit="save" />
      <p aria-live="polite" class="mt-3 text-sm text-success">
        <template v-if="saved">
          Saved. <ULink :to="`/deals/${id}`" class="font-medium underline">View deal</ULink>
        </template>
      </p>
    </template>
  </main>
</template>
