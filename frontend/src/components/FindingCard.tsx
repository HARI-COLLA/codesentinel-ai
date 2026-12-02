import { useState } from 'react'
import { clsx } from 'clsx'
import { Check, ThumbsDown, AlertCircle, ChevronDown, ChevronUp } from 'lucide-react'
import toast from 'react-hot-toast'

import { reviewService } from '@/services/reviews'
import { CodeBlock, SeverityBadge, SourceBadge } from './ui'
import type { Finding } from '@/types'

type FeedbackType = 'valid' | 'false_positive' | 'needs_improvement'

export function FindingCard({ finding }: { finding: Finding }) {
  const [expanded, setExpanded] = useState(false)
  const [feedback, setFeedback] = useState<FeedbackType | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const submitFeedback = async (type: FeedbackType) => {
    if (submitting || feedback) return
    setSubmitting(true)
    try {
      await reviewService.submitFeedback(finding.id, type)
      setFeedback(type)
      toast.success(
        type === 'valid' ? 'Marked as valid — thanks!' : 'Feedback recorded',
      )
    } catch (e) {
      toast.error('Could not submit feedback')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm transition-colors dark:border-gray-800 dark:bg-gray-900">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={finding.severity} />
            <SourceBadge source={finding.source} />
            <span className="text-xs text-gray-400 dark:text-gray-500">
              {Math.round(finding.confidence * 100)}% confidence
            </span>
          </div>
          <h3 className="mt-2 font-semibold text-gray-900 dark:text-white">
            {finding.title}
          </h3>
          <p className="mt-0.5 font-mono text-xs text-primary-600 dark:text-primary-400">
            {finding.file_path}:{finding.line_number}
            {finding.line_end && finding.line_end !== finding.line_number
              ? `-${finding.line_end}`
              : ''}
            {' · '}
            <span className="text-gray-400">{finding.category}</span>
          </p>
        </div>
        <button
          onClick={() => setExpanded((v) => !v)}
          className="rounded-lg p-1.5 text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800"
          aria-label={expanded ? 'Collapse' : 'Expand'}
        >
          {expanded ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
        </button>
      </div>

      {/* Expanded details */}
      {expanded && (
        <div className="mt-3 space-y-3 border-t border-gray-100 pt-3 dark:border-gray-800">
          {finding.description && (
            <p className="whitespace-pre-wrap text-sm text-gray-600 dark:text-gray-300">
              {finding.description}
            </p>
          )}

          {finding.code_snippet && <CodeBlock code={finding.code_snippet} />}

          {finding.suggested_fix && (
            <div className="rounded-lg bg-success-50 p-3 dark:bg-success-900/20">
              <p className="text-xs font-semibold uppercase tracking-wide text-success-700 dark:text-success-300">
                Suggested fix
              </p>
              <p className="mt-1 whitespace-pre-wrap text-sm text-gray-700 dark:text-gray-200">
                {finding.suggested_fix}
              </p>
            </div>
          )}
        </div>
      )}

      {/* Feedback row */}
      <div className="mt-3 flex items-center gap-2">
        {feedback ? (
          <span className="text-xs text-gray-400 dark:text-gray-500">
            {feedback === 'valid' ? '✓ Marked valid' : 'Feedback recorded'}
          </span>
        ) : (
          <>
            <button
              onClick={() => submitFeedback('valid')}
              disabled={submitting}
              className={clsx(
                'inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium',
                'bg-gray-100 text-gray-700 hover:bg-gray-200',
                'dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700',
                submitting && 'opacity-50',
              )}
            >
              <Check size={13} /> Valid
            </button>
            <button
              onClick={() => submitFeedback('false_positive')}
              disabled={submitting}
              className={clsx(
                'inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium',
                'bg-gray-100 text-gray-700 hover:bg-gray-200',
                'dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700',
                submitting && 'opacity-50',
              )}
            >
              <ThumbsDown size={13} /> False positive
            </button>
            <button
              onClick={() => submitFeedback('needs_improvement')}
              disabled={submitting}
              className={clsx(
                'inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium',
                'bg-gray-100 text-gray-700 hover:bg-gray-200',
                'dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700',
                submitting && 'opacity-50',
              )}
            >
              <AlertCircle size={13} /> Needs work
            </button>
          </>
        )}
      </div>
    </div>
  )
}
