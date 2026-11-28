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

export interface PartnerRow {
  user_id: string
  email: string
  display_name: string
  slug: string
  created_at: string
}

export const REQUEST_BADGES: Record<AccessRequestStatus, string> = {
  pending: 'bg-amber-100 text-amber-800',
  approved: 'bg-green-100 text-green-800',
  dismissed: 'bg-gray-200 text-gray-700',
}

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
    myProfile: () => api<PartnerProfile>('/me/partner-profile'),
    updateMyProfile: (body: Partial<Pick<PartnerProfile, 'display_name' | 'bio'>>) =>
      api<PartnerProfile>('/me/partner-profile', { method: 'PATCH', body }),
    listPartners: () => api<PartnerRow[]>('/partners'),
    updateSlug: (userId: string, slug: string) =>
      api<PartnerRow>(`/partners/${encodeURIComponent(userId)}`, { method: 'PATCH', body: { slug } }),
  }
}
