export const PROPERTY_TYPES = [
  'retail',
  'office',
  'industrial',
  'mixed-use',
  'leisure',
  'hospitality',
  'land',
] as const

export type PropertyType = (typeof PROPERTY_TYPES)[number]
export type DealStatus = 'available' | 'reserved' | 'sold'

export interface DealPhoto {
  id: string
  url: string
  content_type: string
}

export interface Deal {
  id: string
  title: string
  price_pence: number
  yield_pct: string
  analysis_summary: string
  status: DealStatus
  property_type_tags: PropertyType[]
  outcode: string
  lat: number | null
  lng: number | null
  source_reference: string | null
  photos: DealPhoto[]
  created_at: string
  updated_at: string
}

export interface DealInput {
  title: string
  price_pence: number
  yield_pct: string
  property_type_tags: PropertyType[]
  outcode: string
  lat: number | null
  lng: number | null
  analysis_summary: string
  source_reference: string | null
}

export type DealQuery = Record<string, string | number>

export const STATUS_BADGES: Record<DealStatus, string> = {
  available: 'bg-green-100 text-green-800',
  reserved: 'bg-amber-100 text-amber-800',
  sold: 'bg-gray-200 text-gray-700',
}

const priceFormat = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'GBP',
  maximumFractionDigits: 0,
})

export function formatPrice(pence: number): string {
  return priceFormat.format(pence / 100)
}

export function useDeals() {
  const api = useApi()
  const { apiBase } = useRuntimeConfig().public

  return {
    photoSrc: (photo: DealPhoto) => `${apiBase}${photo.url}`,
    list: (query: DealQuery) => api<Deal[]>('/deals', { query }),
    get: (id: string) => api<Deal>(`/deals/${encodeURIComponent(id)}`),
    create: (body: DealInput) => api<Deal>('/deals', { method: 'POST', body }),
    update: (id: string, body: DealInput) =>
      api<Deal>(`/deals/${encodeURIComponent(id)}`, { method: 'PATCH', body }),
    remove: (id: string) => api(`/deals/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    uploadPhoto: (id: string, file: File) => {
      const body = new FormData()
      body.append('file', file)
      return api<DealPhoto>(`/deals/${encodeURIComponent(id)}/photos`, { method: 'POST', body })
    },
    removePhoto: (id: string, photoId: string) =>
      api(`/deals/${encodeURIComponent(id)}/photos/${encodeURIComponent(photoId)}`, {
        method: 'DELETE',
      }),
  }
}

const FIELD_MESSAGES: Record<string, string> = {
  title: 'Enter a title (up to 200 characters).',
  price: 'Enter a price of at least £1.',
  yield_pct: 'Enter a yield between 0 and 100 with up to 2 decimal places.',
  property_type_tags: 'Choose at least one property type.',
  outcode: 'Enter a UK outcode such as M1 or SW1A.',
  lat: 'Enter latitude and longitude together, or leave both blank.',
  lng: 'Enter latitude and longitude together, or leave both blank.',
  analysis_summary: 'Keep the summary under 10,000 characters.',
  source_reference: 'Keep the source reference under 100 characters.',
}

interface ValidationIssue {
  loc: (string | number)[]
}

/** Map a FastAPI 422 body to form field messages. Model-level errors (the lat/lng pair) land on lat. */
export function dealFieldErrors(error: unknown): Record<string, string> {
  const detail = error instanceof Object && 'data' in error ? (error as { data?: { detail?: unknown } }).data?.detail : undefined
  const errors: Record<string, string> = {}
  if (!Array.isArray(detail)) return { form: UNEXPECTED_ERROR }
  for (const issue of detail as ValidationIssue[]) {
    const raw = String(issue.loc[1] ?? 'lat')
    const field = raw === 'price_pence' ? 'price' : raw
    errors[field] = FIELD_MESSAGES[field] ?? 'Check this value.'
  }
  return errors
}
