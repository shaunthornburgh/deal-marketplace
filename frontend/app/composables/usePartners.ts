import { typeBadgeLabel } from '~/composables/useDeals'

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
  channel?: InviteChannel
}

/** How a visitor reached a partner's landing page (feature 9). */
export type InviteChannel = 'link' | 'qr' | 'share' | 'direct'
const TRACKED_VIAS: readonly string[] = ['link', 'qr', 'share']

/** The channel a landing link was tagged with; anything else counts as direct. */
export function channelFromVia(via: unknown): InviteChannel {
  return typeof via === 'string' && TRACKED_VIAS.includes(via) ? (via as InviteChannel) : 'direct'
}

export interface WindowCount {
  last_30_days: number
  all_time: number
}

export interface ChannelActivity {
  channel: InviteChannel
  visits: WindowCount
  requests: WindowCount
  joined: WindowCount
}

/** An outcode (M1) or postcode area (M); only an outcode can carry a radius (feature 19). */
export interface LocationEntry {
  code: string
  radius_km: number | null
}

export interface PartnerCriteria {
  property_type_tags: string[]
  // Narrows Permitted Development; empty means every PD subtype (feature 14).
  pd_subtypes: string[]
  locations: LocationEntry[]
  uk_wide: boolean
}

/** Investor requirements share the criteria shape, without UK-wide (feature 19). */
export type InvestorRequirements = Omit<PartnerCriteria, 'uk_wide'>
export type EditableCriteria = InvestorRequirements & { uk_wide?: boolean }

export interface LinkedInvestor {
  user_id: string
  name: string
  email: string
  linked_at: string
  requirements: InvestorRequirements
}

export interface MyRequirements {
  partner_display_name: string
  requirements: InvestorRequirements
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

export function describeTypes(criteria: EditableCriteria, empty = 'All property types'): string {
  return criteria.property_type_tags.length
    ? criteria.property_type_tags.map(tag => typeBadgeLabel(tag, criteria.pd_subtypes)).join(', ')
    : empty
}

export function describeLocation(criteria: EditableCriteria, empty = 'Not set (all locations)'): string {
  if (criteria.uk_wide) return 'Anywhere in the UK'
  if (!criteria.locations.length) return empty
  return criteria.locations.map(entry => (entry.radius_km === null ? entry.code : `${entry.code} + ${entry.radius_km} km`)).join(', ')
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

export interface RecommendTarget {
  id: string
  name: string
  email: string
  /** False when the investor's requirements hide this deal from them. */
  eligible: boolean
  recommended_at: string | null
}

export function landingUrl(slug: string): string {
  return `${window.location.origin}/s/${slug}`
}

export interface PartnerDashboard {
  recommendations: {
    recommended: number
    sent: number
    joined: number
    recent: {
      deal_id: string
      deal_title: string
      kind: 'recommend' | 'send'
      recipient: string
      joined: boolean
      created_at: string
    }[]
  }
  referred_buyers: {
    total: number
    last_30_days: number
    recent: {
      user_id: string
      name: string
      email: string
      source: 'landing_page' | 'invite' | 'recommend_send'
      linked_at: string
    }[]
  }
  attributed_deals: {
    total: number
    deals: { deal_id: string; title: string; price_pence: number; buyer_name: string; sold_at: string }[]
  }
}

export function usePartners() {
  const api = useApi()
  const { apiBase } = useRuntimeConfig().public
  const slugPath = (slug: string) => encodeURIComponent(slug)

  return {
    landing: (slug: string, via?: string) =>
      api<PartnerProfile>(`/landing/${slugPath(slug)}`, { query: via ? { via } : {} }),
    requestAccess: (slug: string, body: AccessRequestInput) =>
      api<{ detail: string }>(`/landing/${slugPath(slug)}/access-requests`, { method: 'POST', body }),
    listRequests: () => api<AccessRequest[]>('/access-requests'),
    approve: <T>(id: string) => api<T>(`/access-requests/${encodeURIComponent(id)}/approve`, { method: 'POST' }),
    dismiss: (id: string) => api<AccessRequest>(`/access-requests/${encodeURIComponent(id)}/dismiss`, { method: 'POST' }),
    myProfile: () => api<MyPartnerProfile>('/me/partner-profile'),
    inviteLink: () => api<{ url: string }>('/me/invite-link'),
    inviteActivity: () => api<{ channels: ChannelActivity[] }>('/me/invite-activity'),
    inviteQrSrc: `${apiBase}/me/invite-qr.svg`,
    inviteQrDownload: `${apiBase}/me/invite-qr.png`,
    updateMyProfile: (body: Partial<Pick<PartnerProfile, 'display_name' | 'bio'>>) =>
      api<MyPartnerProfile>('/me/partner-profile', { method: 'PATCH', body }),
    listPartners: () => api<PartnerRow[]>('/partners'),
    updateCriteria: (userId: string, body: Partial<PartnerCriteria>) =>
      api<PartnerRow>(`/partners/${encodeURIComponent(userId)}/criteria`, { method: 'PATCH', body }),
    myInvestors: () => api<LinkedInvestor[]>('/me/investors'),
    updateInvestorRequirements: (investorId: string, body: Partial<InvestorRequirements>) =>
      api<LinkedInvestor>(`/me/investors/${encodeURIComponent(investorId)}/requirements`, { method: 'PATCH', body }),
    myRequirements: () => api<MyRequirements>('/me/requirements'),
    dashboard: () => api<PartnerDashboard>('/me/dashboard'),
    recommendTargets: (dealId: string) =>
      api<{ investors: RecommendTarget[] }>(`/me/deals/${encodeURIComponent(dealId)}/recommendations`),
    recommendDeal: (dealId: string, body: { investor_id: string; note: string }) =>
      api<{ investor_id: string; note: string; created_at: string }>(
        `/me/deals/${encodeURIComponent(dealId)}/recommendations`,
        { method: 'POST', body },
      ),
    sendDeal: (dealId: string, body: { email: string; note: string }) =>
      api<{ email: string; expires_at: string }>(`/me/deals/${encodeURIComponent(dealId)}/sends`, { method: 'POST', body }),
    updateSlug: (userId: string, slug: string) =>
      api<PartnerRow>(`/partners/${encodeURIComponent(userId)}`, { method: 'PATCH', body: { slug } }),
  }
}
