// Keep in the same order as PROPERTY_TYPES in backend/app/deals.py (the canonical order).
export const PROPERTY_TYPES = [
  'consented-sites',
  'permitted-development',
  'short-leases',
  'residential-blocks',
] as const

export type PropertyType = (typeof PROPERTY_TYPES)[number]

export const PROPERTY_TYPE_LABELS: Record<PropertyType, string> = {
  'consented-sites': 'Consented Sites',
  'permitted-development': 'Permitted Development',
  'short-leases': 'Short Leases',
  'residential-blocks': 'Residential Blocks',
}

/** Display label for a stored type slug; an unknown slug is shown as-is. */
export function propertyTypeLabel(slug: string): string {
  return PROPERTY_TYPE_LABELS[slug as PropertyType] ?? slug
}

/** Checkbox and select items: label shown, slug stored. */
export const PROPERTY_TYPE_ITEMS = PROPERTY_TYPES.map((value) => ({ label: PROPERTY_TYPE_LABELS[value], value }))

export const PERMITTED_DEVELOPMENT: PropertyType = 'permitted-development'

// Keep in the same order as PD_SUBTYPES in backend/app/deals.py (feature 14).
export const PD_SUBTYPES = ['shops-with-uppers', 'office-blocks', 'other-class-e'] as const
export type PdSubtype = (typeof PD_SUBTYPES)[number]

export const PD_SUBTYPE_LABELS: Record<PdSubtype, string> = {
  'shops-with-uppers': 'Shops with uppers',
  'office-blocks': 'Office blocks',
  'other-class-e': 'Other Class E',
}

export function pdSubtypeLabel(slug: string): string {
  return PD_SUBTYPE_LABELS[slug as PdSubtype] ?? slug
}

export const PD_SUBTYPE_ITEMS = PD_SUBTYPES.map((value) => ({ label: PD_SUBTYPE_LABELS[value], value }))

/** A type badge label, with the PD subtypes appended to Permitted Development ("… · Office blocks"). */
export function typeBadgeLabel(tag: string, subtypes: readonly string[] | string | null | undefined): string {
  const list = typeof subtypes === 'string' ? [subtypes] : subtypes ?? []
  if (tag !== PERMITTED_DEVELOPMENT || !list.length) return propertyTypeLabel(tag)
  return `${propertyTypeLabel(tag)} · ${list.map(pdSubtypeLabel).join(', ')}`
}
export type DealStatus = 'available' | 'reserved' | 'sold'

export interface DealPhoto {
  id: string
  url: string
  content_type: string
}

export interface DealReservation {
  /** `pending` while the investor is placing the deposit hold on Stripe. */
  status: 'pending' | 'active'
  expires_at: string
  is_mine: boolean
  reserved_by: { id: string; name: string; email: string } | null
}

/** Present only for the investor a partner recommended or sent the deal to (feature 10). */
export interface DealRecommendation {
  partner_name: string
  note: string
  created_at: string
}

export type DealOrigin = 'manual' | 'agent'

export interface Deal {
  id: string
  title: string
  price_pence: number
  yield_pct: string | null
  analysis_summary: string
  status: DealStatus
  property_type_tags: PropertyType[]
  pd_subtype: PdSubtype | null
  outcode: string
  source_reference: string | null
  origin: DealOrigin
  photos: DealPhoto[]
  reservation: DealReservation | null
  recommendation: DealRecommendation | null
  created_at: string
  updated_at: string
}

// Structured analysis (feature 17): display strings written by the analyst; never calculated with.
export interface AnalysisRow {
  label: string
  value: string
}

export interface AnalysisScenario {
  name: string
  summary: string
  metrics: AnalysisRow[]
  inputs: AnalysisRow[]
  assumptions: string[]
  risks: string[]
  comps: { columns: string[], rows: string[][] } | null
  // Plain-text prose (feature 20); may be empty.
  narrative: string
  exit_logic: string
  methodology: string
}

export interface DealAnalysis {
  scenarios: AnalysisScenario[]
  notes: string
}

// GET /deals/{id} only; list and write responses have no `analysis`.
export interface DealDetail extends Deal {
  analysis: DealAnalysis | null
}

export interface DealInput {
  title: string
  price_pence: number
  yield_pct: string
  property_type_tags: PropertyType[]
  pd_subtype: PdSubtype | null
  outcode: string
  analysis_summary: string
  source_reference: string | null
}

export type DealQuery = Record<string, string | number>

export const STATUS_BADGES = {
  available: 'success',
  reserved: 'warning',
  sold: 'neutral',
} as const satisfies Record<DealStatus, string>

/** "2d 4h 13m"; days dropped at 0; under a minute reads "less than a minute". */
export function formatTimeLeft(ms: number): string {
  if (ms < 60_000) return 'less than a minute'
  const totalMinutes = Math.floor(ms / 60_000)
  const days = Math.floor(totalMinutes / 1440)
  const hours = Math.floor((totalMinutes % 1440) / 60)
  const minutes = totalMinutes % 60
  return days > 0 ? `${days}d ${hours}h ${minutes}m` : `${hours}h ${minutes}m`
}

export function timeUntil(iso: string, now = Date.now()): number {
  return new Date(iso).getTime() - now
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
    analysisPdfSrc: (id: string) => `${apiBase}/deals/${encodeURIComponent(id)}/analysis.pdf`,
    list: (query: DealQuery) => api<Deal[]>('/deals', { query }),
    get: (id: string) => api<DealDetail>(`/deals/${encodeURIComponent(id)}`),
    create: (body: DealInput) => api<Deal>('/deals', { method: 'POST', body }),
    update: (id: string, body: DealInput) =>
      api<Deal>(`/deals/${encodeURIComponent(id)}`, { method: 'PATCH', body }),
    remove: (id: string) => api(`/deals/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    reserve: (id: string) =>
      api<{ checkout_url: string }>(`/deals/${encodeURIComponent(id)}/reservation`, { method: 'POST' }),
    cancelReservation: (id: string) => api(`/deals/${encodeURIComponent(id)}/reservation`, { method: 'DELETE' }),
    release: (id: string) => api(`/deals/${encodeURIComponent(id)}/reservation/release`, { method: 'POST' }),
    sell: (id: string) => api(`/deals/${encodeURIComponent(id)}/sell`, { method: 'POST' }),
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
  pd_subtype: 'Choose a PD subtype for a Permitted Development deal.',
  outcode: 'Enter a UK outcode such as M1 or SW1A.',
  analysis_summary: 'Keep the summary under 10,000 characters.',
  source_reference: 'Keep the source reference under 100 characters.',
}

interface ValidationIssue {
  loc: (string | number)[]
  type?: string
}

/** Map a FastAPI 422 body to form field messages. Model-level errors land on the form. */
export function dealFieldErrors(error: unknown): Record<string, string> {
  const detail = error instanceof Object && 'data' in error ? (error as { data?: { detail?: unknown } }).data?.detail : undefined
  const errors: Record<string, string> = {}
  if (!Array.isArray(detail)) return { form: UNEXPECTED_ERROR }
  for (const issue of detail as ValidationIssue[]) {
    const raw = String(issue.loc[1] ?? 'form')
    const field = raw === 'price_pence' ? 'price' : raw
    errors[field] = issue.type === 'duplicate_source_reference'
      ? 'Another agent deal already uses this source reference.'
      : FIELD_MESSAGES[field] ?? 'Check this value.'
  }
  return errors
}
