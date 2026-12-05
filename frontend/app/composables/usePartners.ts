import { propertyTypeLabel } from '~/composables/useDeals'

export interface PartnerProfile {
  slug: string
  display_name: string
  bio: string
}

export type AccessRequestStatus = 'pending' | 'approved' | 'dismissed'

export interface AccessRequest {
  id: string
  name: string
  email: string
  phone: string
  status: AccessRequestStatus
  created_at: string
  decided_at: string | null
}

export interface AccessRequestInput {
  name: string
  email: string
  phone: string
}

export interface PartnerCriteria {
  property_type_tags: string[]
  outcodes: string[]
  uk_wide: boolean
  centre_lat: number | null
  centre_lng: number | null
  radius_km: number | null
}

export interface MyPartnerProfile extends PartnerProfile {
  criteria: PartnerCriteria
}

export interface PartnerRow {
  user_id: string
  email: string
  display_name: string
  slug: string
  created_at: string
  criteria: PartnerCriteria
}

export function describeTypes(criteria: PartnerCriteria): string {
  return criteria.property_type_tags.length ? criteria.property_type_tags.map(propertyTypeLabel).join(', ') : 'All property types'
}

export function describeLocation(criteria: PartnerCriteria): string {
  if (criteria.uk_wide) return 'Anywhere in the UK'
  const parts: string[] = []
  if (criteria.outcodes.length) parts.push(criteria.outcodes.join(', '))
  if (criteria.radius_km !== null) {
    parts.push(`${criteria.radius_km} km around ${criteria.centre_lat}, ${criteria.centre_lng}`)
  }
  return parts.length ? parts.join(' or ') : 'Not set (all locations)'
}

export const REQUEST_BADGES = {
  pending: 'warning',
  approved: 'success',
  dismissed: 'neutral',
} as const satisfies Record<AccessRequestStatus, string>

/** Field name -> message for a FastAPI 422 body, using the last `loc` segment as the field. */
export function validationFields(error: unknown, messages: Record<string, string>): Record<string, string> {
  const detail = error instanceof Object && 'data' in error ? (error as { data?: { detail?: unknown } }).data?.detail : undefined
  if (!Array.isArray(detail)) return { form: UNEXPECTED_ERROR }
  const fields: Record<string, string> = {}
  for (const issue of detail as { loc: (string | number)[] }[]) {
    const field = String(issue.loc[issue.loc.length - 1] ?? 'form')
    fields[field] = messages[field] ?? 'Check this value.'
  }
  return fields
}

export function landingUrl(slug: string): string {
  return `${window.location.origin}/s/${slug}`
}

export function usePartners() {
  const api = useApi()
  const slugPath = (slug: string) => encodeURIComponent(slug)

  return {
    landing: (slug: string) => api<PartnerProfile>(`/landing/${slugPath(slug)}`),
    requestAccess: (slug: string, body: AccessRequestInput) =>
      api<{ detail: string }>(`/landing/${slugPath(slug)}/access-requests`, { method: 'POST', body }),
    listRequests: () => api<AccessRequest[]>('/access-requests'),
    approve: <T>(id: string) => api<T>(`/access-requests/${encodeURIComponent(id)}/approve`, { method: 'POST' }),
    dismiss: (id: string) => api<AccessRequest>(`/access-requests/${encodeURIComponent(id)}/dismiss`, { method: 'POST' }),
    myProfile: () => api<MyPartnerProfile>('/me/partner-profile'),
    updateMyProfile: (body: Partial<Pick<PartnerProfile, 'display_name' | 'bio'>>) =>
      api<MyPartnerProfile>('/me/partner-profile', { method: 'PATCH', body }),
    listPartners: () => api<PartnerRow[]>('/partners'),
    updateCriteria: (userId: string, body: Partial<PartnerCriteria>) =>
      api<PartnerRow>(`/partners/${encodeURIComponent(userId)}/criteria`, { method: 'PATCH', body }),
    updateSlug: (userId: string, slug: string) =>
      api<PartnerRow>(`/partners/${encodeURIComponent(userId)}`, { method: 'PATCH', body: { slug } }),
  }
}
