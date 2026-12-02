import { useQuery } from '@tanstack/react-query'
import { User as UserIcon, Bot, Moon, Sun, Activity, Zap } from 'lucide-react'

import { useAuth } from '@/hooks/useAuth'
import { useTheme } from '@/hooks/useTheme'
import { reviewService } from '@/services/reviews'
import { analyticsService, organizationService } from '@/services/analytics'

export default function SettingsPage() {
  const { user } = useAuth()
  const { isDark, toggle } = useTheme()

  const orgsQuery = useQuery({
    queryKey: ['organizations'],
    queryFn: () => organizationService.list(),
  })
  const activeOrg = orgsQuery.data?.[0]

  const usageQuery = useQuery({
    queryKey: ['org-usage', activeOrg?.id],
    queryFn: () => analyticsService.getUsage(activeOrg!.id, 30),
    enabled: !!activeOrg,
  })

  const feedbackQuery = useQuery({
    queryKey: ['feedback-stats'],
    queryFn: () => reviewService.getFeedbackStats(),
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Settings</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400">
          Profile, appearance, and AI configuration
        </p>
      </div>

      {/* Profile */}
      <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-gray-700 dark:text-gray-300">
          <UserIcon size={15} /> Profile
        </h2>
        <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <dt className="text-xs text-gray-400">Name</dt>
            <dd className="mt-0.5 text-sm font-medium text-gray-900 dark:text-white">
              {user?.name}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-gray-400">Email</dt>
            <dd className="mt-0.5 text-sm font-medium text-gray-900 dark:text-white">
              {user?.email}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-gray-400">Member since</dt>
            <dd className="mt-0.5 text-sm font-medium text-gray-900 dark:text-white">
              {user ? new Date(user.created_at).toLocaleDateString() : '—'}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-gray-400">GitHub</dt>
            <dd className="mt-0.5 text-sm font-medium text-gray-900 dark:text-white">
              {user?.github_username ? `@${user.github_username}` : 'Not connected'}
            </dd>
          </div>
        </dl>
      </div>

      {/* Appearance */}
      <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-gray-700 dark:text-gray-300">
          <Activity size={15} /> Appearance
        </h2>
        <div className="flex items-center justify-between">
          <div>
            <p className="text-sm font-medium text-gray-900 dark:text-white">
              Dark mode
            </p>
            <p className="text-xs text-gray-400">
              Currently using {isDark ? 'dark' : 'light'} theme
            </p>
          </div>
          <button
            onClick={toggle}
            className="flex items-center gap-2 rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300 dark:hover:bg-gray-800"
          >
            {isDark ? <Sun size={15} /> : <Moon size={15} />}
            Switch to {isDark ? 'light' : 'dark'}
          </button>
        </div>
      </div>

      {/* AI configuration info */}
      <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-gray-700 dark:text-gray-300">
          <Bot size={15} /> AI review engine
        </h2>
        <div className="space-y-3 text-sm text-gray-600 dark:text-gray-300">
          <div className="flex items-center justify-between">
            <span>LLM provider</span>
            <span className="rounded bg-purple-100 px-2 py-0.5 text-xs font-semibold text-purple-700 dark:bg-purple-900/40 dark:text-purple-300">
              Groq (free tier)
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>Static analyzers</span>
            <span className="text-xs">Semgrep · Bandit · Ruff</span>
          </div>
          <div className="flex items-center justify-between">
            <span>Findings rated by you</span>
            <span className="text-xs">
              {feedbackQuery.data?.total_feedback ?? 0}
              {feedbackQuery.data?.user_rated_accuracy != null && (
                <> · {Math.round(feedbackQuery.data.user_rated_accuracy * 100)}% marked valid</>
              )}
            </span>
          </div>
        </div>
        {usageQuery.data && (
          <div className="mt-4 rounded-lg bg-primary-50 p-3 dark:bg-primary-900/20">
            <p className="mb-1 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-primary-700 dark:text-primary-300">
              <Zap size={12} /> Last 30 days
            </p>
            <p className="text-sm text-gray-700 dark:text-gray-200">
              <strong>{usageQuery.data.review_count}</strong> reviews ·{' '}
              <strong>{usageQuery.data.total_tokens.toLocaleString()}</strong> tokens ·
              cost <strong>${usageQuery.data.total_estimated_cost.toFixed(4)}</strong>
            </p>
          </div>
        )}
      </div>
    </div>
  )
}
