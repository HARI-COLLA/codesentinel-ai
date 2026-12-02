import { clsx } from 'clsx'
import type { ReactNode } from 'react'
import type { Finding, Severity } from '@/types'

// ─── Severity badge ───────────────────────────────────────────────────────────
const severityStyles: Record<Severity, string> = {
  critical: 'bg-danger-100 text-danger-800 dark:bg-danger-900/40 dark:text-danger-300',
  high: 'bg-warning-100 text-warning-800 dark:bg-warning-900/40 dark:text-warning-300',
  medium: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/40 dark:text-yellow-300',
  low: 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300',
  informational: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
}

const severityDot: Record<Severity, string> = {
  critical: 'bg-danger-500',
  high: 'bg-warning-500',
  medium: 'bg-yellow-500',
  low: 'bg-blue-500',
  informational: 'bg-gray-400',
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium',
        severityStyles[severity] ?? severityStyles.informational,
      )}
    >
      <span className={clsx('h-1.5 w-1.5 rounded-full', severityDot[severity])} />
      {severity}
    </span>
  )
}

// ─── Status badge for reviews / PRs / jobs ────────────────────────────────────
export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    approved: 'bg-success-100 text-success-800 dark:bg-success-900/40 dark:text-success-300',
    open: 'bg-success-100 text-success-800 dark:bg-success-900/40 dark:text-success-300',
    completed: 'bg-success-100 text-success-800 dark:bg-success-900/40 dark:text-success-300',
    merged: 'bg-primary-100 text-primary-800 dark:bg-primary-900/40 dark:text-primary-300',
    needs_changes: 'bg-warning-100 text-warning-800 dark:bg-warning-900/40 dark:text-warning-300',
    processing: 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300',
    queued: 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300',
    pending: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
    failed: 'bg-danger-100 text-danger-800 dark:bg-danger-900/40 dark:text-danger-300',
    closed: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
  }
  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium',
        map[status] ?? map.pending,
      )}
    >
      {status.replace('_', ' ')}
    </span>
  )
}

// ─── Stat card ─────────────────────────────────────────────────────────────────
export function StatCard({
  label,
  value,
  hint,
  icon,
}: {
  label: string
  value: string | number
  hint?: string
  icon?: ReactNode
}) {
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm font-medium text-gray-500 dark:text-gray-400">{label}</p>
          <p className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">{value}</p>
          {hint && (
            <p className="mt-1 text-xs text-gray-400 dark:text-gray-500">{hint}</p>
          )}
        </div>
        {icon && <div className="text-gray-300 dark:text-gray-600">{icon}</div>}
      </div>
    </div>
  )
}

// ─── Loading / empty states ───────────────────────────────────────────────────
export function LoadingSpinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-12">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary-200 border-t-primary-600" />
      <p className="text-sm text-gray-500 dark:text-gray-400">{label}</p>
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-gray-300 py-12 text-center dark:border-gray-700">
      <p className="font-medium text-gray-700 dark:text-gray-300">{title}</p>
      {description && (
        <p className="mt-1 max-w-md text-sm text-gray-500 dark:text-gray-400">
          {description}
        </p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

// ─── Source badge (static vs AI) ───────────────────────────────────────────────
export function SourceBadge({ source }: { source: string }) {
  const isAi = source === 'ai_analysis'
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium',
        isAi
          ? 'bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300'
          : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
      )}
    >
      {isAi ? '🤖 AI' : '⚙ Static'}
    </span>
  )
}

// ─── Code snippet block ───────────────────────────────────────────────────────
export function CodeBlock({ code, language = 'python' }: { code: string; language?: string }) {
  const truncated = code.length > 1500 ? code.slice(0, 1500) + '\n…' : code
  return (
    <pre className="mt-2 overflow-x-auto rounded-lg bg-gray-900 p-3 text-xs text-gray-100 dark:bg-black">
      <code data-language={language}>{truncated}</code>
    </pre>
  )
}

// ─── Severity ordering helper ──────────────────────────────────────────────────
const severityOrder: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  informational: 4,
}

export function sortFindings(findings: Finding[]): Finding[] {
  return [...findings].sort(
    (a, b) =>
      (severityOrder[a.severity] ?? 5) - (severityOrder[b.severity] ?? 5) ||
      b.confidence - a.confidence,
  )
}
