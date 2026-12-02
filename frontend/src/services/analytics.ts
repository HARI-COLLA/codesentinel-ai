import { api } from './api'
import type { OrgOverview, OrgTrend } from '@/types'

export const analyticsService = {
  async getUsage(organizationId: string, days = 30): Promise<{
    organization_id: string
    period_days: number
    review_count: number
    total_tokens: number
    total_estimated_cost: number
  }> {
    const { data } = await api.get(`/organizations/${organizationId}/usage`, {
      params: { days },
    })
    return data
  },

  async getOverview(organizationId: string): Promise<OrgOverview> {
    const { data } = await api.get<OrgOverview>(
      `/organizations/${organizationId}/overview`,
    )
    return data
  },

  async getTrending(
    organizationId: string,
    days = 30,
  ): Promise<OrgTrend> {
    const { data } = await api.get<OrgTrend>(
      `/organizations/${organizationId}/trending`,
      { params: { days } },
    )
    return data
  },
}

export interface Organization {
  id: string
  name: string
  description?: string
  created_at: string
}

export const organizationService = {
  async list(): Promise<Organization[]> {
    const { data } = await api.get<Organization[]>('/organizations')
    return Array.isArray(data) ? data : []
  },
}
