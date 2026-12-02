import { api } from './api'
import type { PullRequest, Repository } from '@/types'

export interface ConnectRepositoryRequest {
  organization_id: string
  installation_id: string
  github_repo_id: number
  full_name?: string
}

export const repositoryService = {
  async list(): Promise<Repository[]> {
    // Backend lists repositories the user can access
    const { data } = await api.get<Repository[]>('/repositories')
    return data
  },

  async get(id: string): Promise<Repository> {
    const { data } = await api.get<Repository>(`/repositories/${id}`)
    return data
  },

  async connect(request: ConnectRepositoryRequest): Promise<Repository> {
    const { data } = await api.post<Repository>('/repositories/connect', request)
    return data
  },

  async update(
    id: string,
    updates: { name?: string; description?: string; default_branch?: string; is_active?: boolean },
  ): Promise<Repository> {
    const { data } = await api.patch<Repository>(`/repositories/${id}`, updates)
    return data
  },

  async remove(id: string): Promise<void> {
    await api.delete(`/repositories/${id}`)
  },

  async listPullRequests(repositoryId: string): Promise<PullRequest[]> {
    const { data } = await api.get<PullRequest[]>(
      `/repositories/${repositoryId}/pull-requests`,
    )
    return data
  },
}
