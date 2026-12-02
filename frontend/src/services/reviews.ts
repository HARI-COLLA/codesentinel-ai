import { api } from './api'
import type { Finding, FindingSource, Severity } from '@/types'

export interface CodeReviewSummary {
  id: string
  review_type: string
  model_provider: string
  model_name: string
  overall_status: 'approved' | 'needs_changes'
  summary: string
  token_usage: number
  estimated_cost: number
  findings_count: number
  created_at: string
}

export interface CodeReviewDetail {
  id: string
  pull_request_id: string
  review_type: string
  model_provider: string
  model_name: string
  overall_status: 'approved' | 'needs_changes'
  summary: string
  token_usage: number
  estimated_cost: number
  static_findings: Finding[]
  ai_findings: Finding[]
  total_findings: number
  created_at: string
}

export interface ReviewJob {
  id: string
  pull_request_id: string
  status: string
  attempts: number
  error_message?: string
  created_at: string
}

export interface FindingsResponse {
  pull_request_id: string
  findings: Finding[]
  total: number
  static_count: number
  ai_count: number
}

export const reviewService = {
  // Review jobs (processing status)
  async listReviewJobs(pullRequestId: string): Promise<ReviewJob[]> {
    const { data } = await api.get<{ review_jobs: ReviewJob[]; total: number }>(
      `/pull-requests/${pullRequestId}/reviews`,
    )
    return data.review_jobs
  },

  async triggerReview(pullRequestId: string): Promise<ReviewJob> {
    const { data } = await api.post(`/pull-requests/${pullRequestId}/review`)
    return data
  },

  // AI review (LLM-only, on demand)
  async runAiReview(
    pullRequestId: string,
    reviewType = 'comprehensive',
  ): Promise<{
    code_review_id: string
    issues_count: number
    metrics: { quality_score: number; risk_level: string; total_issues: number }
  }> {
    const { data } = await api.post(
      `/pull-requests/${pullRequestId}/ai-review`,
      null,
      { params: { review_type: reviewType } },
    )
    return data
  },

  // Combined review results
  async listCodeReviews(pullRequestId: string): Promise<CodeReviewSummary[]> {
    const { data } = await api.get<{ reviews: CodeReviewSummary[] }>(
      `/pull-requests/${pullRequestId}/code-reviews`,
    )
    return data.reviews
  },

  async getCodeReview(reviewId: string): Promise<CodeReviewDetail> {
    const { data } = await api.get<CodeReviewDetail>(`/code-reviews/${reviewId}`)
    return data
  },

  // Findings with filters
  async getFindings(
    pullRequestId: string,
    filters?: { source?: FindingSource; severity?: Severity },
  ): Promise<FindingsResponse> {
    const { data } = await api.get<FindingsResponse>(
      `/pull-requests/${pullRequestId}/findings`,
      { params: filters },
    )
    return data
  },

  // Feedback
  async submitFeedback(
    findingId: string,
    feedbackType: 'valid' | 'false_positive' | 'needs_improvement',
    comments?: string,
  ): Promise<void> {
    await api.post(`/findings/${findingId}/feedback`, null, {
      params: { feedback_type: feedbackType, comments },
    })
  },

  async getFeedbackStats(): Promise<{
    total_feedback: number
    by_type: Record<string, number>
    user_rated_accuracy: number | null
  }> {
    const { data } = await api.get('/feedback/stats')
    return data
  },
}
