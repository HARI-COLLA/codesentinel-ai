import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useParams, Link } from 'react-router-dom'
import { Sparkles, RefreshCw, ArrowLeft } from 'lucide-react'
import toast from 'react-hot-toast'

import { reviewService } from '@/services/reviews'
import { getErrorMessage } from '@/services/api'
import { FindingCard } from '@/components/FindingCard'
import {
  EmptyState,
  LoadingSpinner,
  StatusBadge,
  sortFindings,
} from '@/components/ui'
import type { FindingSource, Severity } from '@/types'

type SourceFilter = FindingSource | 'all'
type SeverityFilter = Severity | 'all'

export default function PullRequestDetailPage() {
  const { id } = useParams<{ id: string }>()
  const queryClient = useQueryClient()
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>('all')
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>('all')

  // Review jobs (processing status)
  const jobsQuery = useQuery({
    queryKey: ['review-jobs', id],
    queryFn: () => reviewService.listReviewJobs(id!),
    enabled: !!id,
  })

  // Code reviews (completed results)
  const reviewsQuery = useQuery({
    queryKey: ['code-reviews', id],
    queryFn: () => reviewService.listCodeReviews(id!),
    enabled: !!id,
  })

  // Findings
  const findingsQuery = useQuery({
    queryKey: ['findings', id, sourceFilter, severityFilter],
    queryFn: () =>
      reviewService.getFindings(id!, {
        source: sourceFilter === 'all' ? undefined : sourceFilter,
        severity: severityFilter === 'all' ? undefined : severityFilter,
      }),
    enabled: !!id,
  })

  // Trigger a full review (static + AI + post to GitHub)
  const triggerMutation = useMutation({
    mutationFn: () => reviewService.triggerReview(id!),
    onSuccess: () => {
      toast.success('Review queued — findings will appear shortly')
      queryClient.invalidateQueries({ queryKey: ['review-jobs', id] })
      // Poll for results
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['findings', id] })
        queryClient.invalidateQueries({ queryKey: ['code-reviews', id] })
      }, 15000)
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['findings', id] })
        queryClient.invalidateQueries({ queryKey: ['code-reviews', id] })
      }, 40000)
    },
    onError: (e) => toast.error(getErrorMessage(e)),
  })

  // On-demand AI-only review
  const aiMutation = useMutation({
    mutationFn: (type: string) => reviewService.runAiReview(id!, type),
    onSuccess: (result) => {
      toast.success(
        `AI review complete — ${result.issues_count} issues (quality ${result.metrics.quality_score}/100)`,
      )
      queryClient.invalidateQueries({ queryKey: ['code-reviews', id] })
      queryClient.invalidateQueries({ queryKey: ['findings', id] })
    },
    onError: (e) => toast.error(getErrorMessage(e)),
  })

  const latestJob = jobsQuery.data?.[0]
  const latestReview = reviewsQuery.data?.[0]
  const findings = sortFindings(findingsQuery.data?.findings ?? [])

  return (
    <div className="space-y-6">
      <Link
        to="/repositories"
        className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200"
      >
        <ArrowLeft size={14} /> Back
      </Link>

      {/* Header */}
      <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-gray-900 dark:text-white">
              Pull Request Review
            </h1>
            <p className="mt-1 font-mono text-xs text-gray-400">
              {id?.slice(0, 8)}…
            </p>
            {latestReview && (
              <div className="mt-3 flex items-center gap-2">
                <StatusBadge status={latestReview.overall_status} />
                {latestJob && <StatusBadge status={latestJob.status} />}
              </div>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => triggerMutation.mutate()}
              disabled={triggerMutation.isPending}
              className="inline-flex items-center gap-2 rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white hover:bg-primary-700 disabled:opacity-60"
            >
              <RefreshCw
                size={15}
                className={triggerMutation.isPending ? 'animate-spin' : ''}
              />
              {triggerMutation.isPending ? 'Queueing…' : 'Run full review'}
            </button>
            <button
              onClick={() => aiMutation.mutate('comprehensive')}
              disabled={aiMutation.isPending}
              className="inline-flex items-center gap-2 rounded-lg bg-purple-600 px-4 py-2 text-sm font-semibold text-white hover:bg-purple-700 disabled:opacity-60"
            >
              <Sparkles size={15} />
              {aiMutation.isPending ? 'Analyzing…' : 'AI review only'}
            </button>
          </div>
        </div>

        {latestReview && (
          <div className="mt-4 border-t border-gray-100 pt-4 dark:border-gray-800">
            <p className="text-sm text-gray-600 dark:text-gray-300">
              {latestReview.summary}
            </p>
            <p className="mt-2 text-xs text-gray-400">
              {latestReview.model_name} · {latestReview.token_usage.toLocaleString()} tokens · $
              {latestReview.estimated_cost.toFixed(4)} ·{' '}
              {new Date(latestReview.created_at).toLocaleString()}
            </p>
          </div>
        )}
      </div>

      {/* Latest job status */}
      {latestJob && latestJob.status !== 'completed' && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800 dark:border-blue-900/40 dark:bg-blue-900/20 dark:text-blue-300">
          {latestJob.status === 'failed' ? (
            <>
              Review failed: {latestJob.error_message ?? 'unknown error'}
            </>
          ) : (
            <>Review in progress (status: {latestJob.status})…</>
          )}
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <select
          value={sourceFilter}
          onChange={(e) => setSourceFilter(e.target.value as SourceFilter)}
          className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm dark:border-gray-700 dark:bg-gray-800 dark:text-white"
        >
          <option value="all">All sources</option>
          <option value="static_analysis">Static only</option>
          <option value="ai_analysis">AI only</option>
        </select>
        <select
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value as SeverityFilter)}
          className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm dark:border-gray-700 dark:bg-gray-800 dark:text-white"
        >
          <option value="all">All severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
          <option value="informational">Informational</option>
        </select>
        {findingsQuery.data && (
          <p className="text-xs text-gray-400">
            {findingsQuery.data.total} findings · {findingsQuery.data.static_count} static ·{' '}
            {findingsQuery.data.ai_count} AI
          </p>
        )}
      </div>

      {/* Findings */}
      {findingsQuery.isLoading ? (
        <LoadingSpinner label="Loading findings…" />
      ) : findings.length > 0 ? (
        <div className="space-y-3">
          {findings.map((finding) => (
            <FindingCard key={finding.id} finding={finding} />
          ))}
        </div>
      ) : (
        <EmptyState
          title="No findings yet"
          description="Run a review to analyze this pull request with static analysis and AI."
        />
      )}

      {/* Review history */}
      {reviewsQuery.data && reviewsQuery.data.length > 0 && (
        <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
          <h2 className="mb-3 text-sm font-semibold text-gray-700 dark:text-gray-300">
            Review history
          </h2>
          <ul className="divide-y divide-gray-100 dark:divide-gray-800">
            {reviewsQuery.data.map((review) => (
              <li
                key={review.id}
                className="flex flex-wrap items-center justify-between gap-2 py-2.5"
              >
                <div className="flex items-center gap-3">
                  <StatusBadge status={review.overall_status} />
                  <span className="text-sm text-gray-700 dark:text-gray-300">
                    {review.review_type} · {review.model_name}
                  </span>
                </div>
                <div className="flex items-center gap-3 text-xs text-gray-400">
                  <span>{review.findings_count} findings</span>
                  <span>
                    {new Date(review.created_at).toLocaleString()}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
