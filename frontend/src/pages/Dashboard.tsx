import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts'
import {
  FolderGit2,
  GitPullRequest,
  FileSearch,
  Bot,
  Zap,
} from 'lucide-react'

import { analyticsService, organizationService } from '@/services/analytics'
import { repositoryService } from '@/services/repositories'
import { reviewService } from '@/services/reviews'
import { LoadingSpinner, StatCard, EmptyState, StatusBadge } from '@/components/ui'

const SEVERITY_LABELS = ['critical', 'high', 'medium', 'low', 'informational']

export default function DashboardPage() {
  // Load organizations first, then the first org's overview
  const orgsQuery = useQuery({
    queryKey: ['organizations'],
    queryFn: () => organizationService.list(),
  })

  const activeOrg = orgsQuery.data?.[0]

  const overviewQuery = useQuery({
    queryKey: ['overview', activeOrg?.id],
    queryFn: () => analyticsService.getOverview(activeOrg!.id),
    enabled: !!activeOrg,
  })

  const reposQuery = useQuery({
    queryKey: ['repositories'],
    queryFn: () => repositoryService.list(),
  })

  const feedbackQuery = useQuery({
    queryKey: ['feedback-stats'],
    queryFn: () => reviewService.getFeedbackStats(),
  })

  if (orgsQuery.isLoading) {
    return <LoadingSpinner label="Loading your workspace…" />
  }

  if (!activeOrg) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Dashboard</h1>
        <EmptyState
          title="No organization yet"
          description="Create an organization and connect a GitHub repository to start receiving AI code reviews."
          action={
            <Link
              to="/repositories"
              className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white hover:bg-primary-700"
            >
              Connect a repository
            </Link>
          }
        />
      </div>
    )
  }

  const overview = overviewQuery.data

  // Flatten severity distribution for the charts
  const severityData = SEVERITY_LABELS.map((sev) => {
    const staticCount = overview?.findings_by_source?.static_analysis?.[sev] ?? 0
    const aiCount =
      overview?.findings_by_source?.ai_analysis?.[sev] ??
      overview?.findings_by_source?.ai_analysis?.[sev.replace('informational', 'info')] ??
      0
    return { severity: sev, static: staticCount, ai: aiCount }
  })

  const statusData = Object.entries(overview?.status_distribution ?? {}).map(
    ([status, count]) => ({ status, count }),
  )

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Dashboard
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            {activeOrg.name} · overview of your code review activity
          </p>
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Repositories"
          value={overview?.repositories ?? reposQuery.data?.length ?? 0}
          icon={<FolderGit2 size={22} />}
        />
        <StatCard
          label="Pull requests reviewed"
          value={overview?.total_pull_requests ?? 0}
          icon={<GitPullRequest size={22} />}
        />
        <StatCard
          label="Total findings"
          value={overview?.total_findings ?? 0}
          hint={
            overview
              ? `${overview.findings_by_source?.static_analysis ? Object.values(overview.findings_by_source.static_analysis).reduce((a, b) => a + b, 0) : 0} static · ${
                  overview.findings_by_source?.ai_analysis
                    ? Object.values(overview.findings_by_source.ai_analysis).reduce((a, b) => a + b, 0)
                    : 0
                } AI`
              : undefined
          }
          icon={<FileSearch size={22} />}
        />
        <StatCard
          label="AI accuracy (your ratings)"
          value={
            feedbackQuery.data?.user_rated_accuracy != null
              ? `${Math.round(feedbackQuery.data.user_rated_accuracy * 100)}%`
              : '—'
          }
          hint={
            feedbackQuery.data?.total_feedback
              ? `${feedbackQuery.data.total_feedback} ratings`
              : 'Rate findings to see accuracy'
          }
          icon={<Bot size={22} />}
        />
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
          <h2 className="mb-4 text-sm font-semibold text-gray-700 dark:text-gray-300">
            Findings by severity
          </h2>
          {overviewQuery.isLoading ? (
            <LoadingSpinner />
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={severityData}>
                <XAxis
                  dataKey="severity"
                  tick={{ fontSize: 11 }}
                  stroke="currentColor"
                  className="text-gray-400"
                />
                <YAxis allowDecimals={false} stroke="currentColor" className="text-gray-400" />
                <Tooltip
                  contentStyle={{
                    borderRadius: 8,
                    border: '1px solid #e5e7eb',
                    fontSize: 12,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="static" name="Static analysis" fill="#3b82f6" stackId="a" />
                <Bar dataKey="ai" name="AI review" fill="#8b5cf6" stackId="a" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
          <h2 className="mb-4 text-sm font-semibold text-gray-700 dark:text-gray-300">
            Review outcomes
          </h2>
          {statusData.length === 0 ? (
            <EmptyState title="No reviews yet" description="Outcomes appear after the first review runs." />
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie
                  data={statusData}
                  dataKey="count"
                  nameKey="status"
                  innerRadius={55}
                  outerRadius={90}
                  paddingAngle={4}
                >
                  {statusData.map((entry) => (
                    <Cell
                      key={entry.status}
                      fill={entry.status === 'approved' ? '#22c55e' : '#f59e0b'}
                    />
                  ))}
                </Pie>
                <Tooltip
                  formatter={(value: number, name: string) => [value, name.replace('_', ' ')]}
                  contentStyle={{ borderRadius: 8, fontSize: 12 }}
                />
                <Legend
                  formatter={(value: string) => (
                    <span style={{ fontSize: 12 }}>{value.replace('_', ' ')}</span>
                  )}
                />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {/* Cost / usage strip */}
      {overview && (
        <div className="flex flex-wrap items-center gap-4 rounded-xl border border-primary-100 bg-primary-50 p-4 dark:border-primary-900/40 dark:bg-primary-900/20">
          <Zap size={18} className="text-primary-600 dark:text-primary-400" />
          <p className="text-sm text-gray-700 dark:text-gray-200">
            <strong>{overview.total_reviews}</strong> reviews ·{' '}
            <strong>{overview.total_tokens_used.toLocaleString()}</strong> LLM tokens ·
            estimated cost <strong>${overview.total_estimated_cost.toFixed(4)}</strong>
            <span className="ml-2 text-xs text-primary-600 dark:text-primary-400">
              powered by Groq free tier
            </span>
          </p>
        </div>
      )}

      {/* Recent repositories */}
      <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300">
            Your repositories
          </h2>
          <Link
            to="/repositories"
            className="text-xs font-medium text-primary-600 hover:underline dark:text-primary-400"
          >
            View all →
          </Link>
        </div>
        {reposQuery.isLoading ? (
          <LoadingSpinner />
        ) : reposQuery.data && reposQuery.data.length > 0 ? (
          <ul className="divide-y divide-gray-100 dark:divide-gray-800">
            {reposQuery.data.slice(0, 5).map((repo) => (
              <li key={repo.id} className="flex items-center justify-between py-2.5">
                <Link
                  to={`/repositories/${repo.id}`}
                  className="font-mono text-sm text-gray-900 hover:text-primary-600 dark:text-gray-100 dark:hover:text-primary-400"
                >
                  {repo.full_name}
                </Link>
                <StatusBadge status={repo.is_active ? 'approved' : 'closed'} />
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            title="No repositories connected"
            description="Connect a GitHub repository to start reviewing."
            action={
              <Link
                to="/repositories"
                className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white hover:bg-primary-700"
              >
                Connect repository
              </Link>
            }
          />
        )}
      </div>
    </div>
  )
}
