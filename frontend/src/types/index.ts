// ─── Auth ────────────────────────────────────────────────────────────────────
export interface User {
  id: string
  email: string
  name: string
  is_active: boolean
  github_username?: string
  avatar_url?: string
  created_at: string
  updated_at: string
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
}

export interface LoginResponse {
  user: User
  tokens: TokenResponse
}

// ─── Repository ───────────────────────────────────────────────────────────────
export interface Repository {
  id: string
  organization_id: string
  github_repo_id: number
  name: string
  full_name: string
  description?: string
  default_branch: string
  installation_id: string
  is_active: boolean
  created_at: string
  updated_at: string
}

// ─── Pull Request ─────────────────────────────────────────────────────────────
export interface PullRequest {
  id: string
  repository_id: string
  pr_number: number
  title: string
  description?: string
  base_branch: string
  head_branch: string
  head_sha: string
  author: string
  status: 'open' | 'closed' | 'merged'
  created_at: string
  updated_at: string
}

// ─── Findings ─────────────────────────────────────────────────────────────────
export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'informational'
export type FindingSource = 'static_analysis' | 'ai_analysis'
export type FindingCategory =
  | 'security'
  | 'performance'
  | 'bug'
  | 'code_smell'
  | 'style'
  | 'best_practice'
  | 'accessibility'
  | 'documentation'
  | 'test_coverage'
  | 'architecture'
  | 'maintainability'

export interface Finding {
  id: string
  code_review_id: string
  file_path: string
  line_number: number
  line_end?: number
  severity: Severity
  category: FindingCategory
  title: string
  description: string
  suggested_fix?: string
  code_snippet?: string
  source: FindingSource
  confidence: number
}

// ─── Code Review ──────────────────────────────────────────────────────────────
export interface CodeReview {
  id: string
  pull_request_id: string
  review_type: string
  model_provider: string
  model_name: string
  overall_status: 'approved' | 'needs_changes'
  summary: string
  token_usage: number
  estimated_cost: number
  findings_count?: number
  created_at: string
}

export interface ReviewMetrics {
  total_issues: number
  severity_distribution: Record<Severity, number>
  quality_score: number
  risk_level: Severity
  has_security_issues: boolean
  has_performance_issues: boolean
  has_maintainability_issues: boolean
}

// ─── Analytics ────────────────────────────────────────────────────────────────
export interface OrgOverview {
  organization_id: string
  repositories: number
  total_pull_requests: number
  total_reviews: number
  total_findings: number
  findings_by_source: Record<string, Record<string, number>>
  status_distribution: Record<string, number>
  total_tokens_used: number
  total_estimated_cost: number
}

export interface TrendItem {
  category: string
  count: number
}

export interface TrendFile {
  file_path: string
  count: number
}

export interface OrgTrend {
  organization_id: string
  days: number
  top_categories: TrendItem[]
  top_files: TrendFile[]
}

// ─── Generic ──────────────────────────────────────────────────────────────────
export interface ApiError {
  detail: string
  status_code?: number
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  size: number
}
