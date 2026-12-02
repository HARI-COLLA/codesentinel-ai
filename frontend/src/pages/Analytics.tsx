import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts'
import { FileWarning, TrendingUp } from 'lucide-react'

import { analyticsService, organizationService } from '@/services/analytics'
import { EmptyState, LoadingSpinner, StatCard } from '@/components/ui'

export default function AnalyticsPage() {
  const [days, setDays] = useState(30)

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

  const trendingQuery = useQuery({
    queryKey: ['trending', activeOrg?.id, days],
    queryFn: () => analyticsService.getTrending(activeOrg!.id, days),
    enabled: !!activeOrg,
  })

  if (orgsQuery.isLoading) return <LoadingSpinner />
  if (!activeOrg) {
    return (
      <EmptyState
        title="No data yet"
        description="Connect a repository and run reviews to see analytics."
      />
    )
  }

  const overview = overviewQuery.data
  const trending = trendingQuery.data

  const staticTotal = Object.values(
    overview?.findings_by_source?.static_analysis ?? {},
  ).reduce((a, b) => a + b, 0)
  const aiTotal = Object.values(
    overview?.findings_by_source?.ai_analysis ?? {},
  ).reduce((a, b) => a + b, 0)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            Analytics
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            {activeOrg.name} · code quality trends
          </p>
        </div>
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm dark:border-gray-700 dark:bg-gray-800 dark:text-white"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
        </select>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Repositories" value={overview?.repositories ?? 0} />
        <StatCard
          label="Static findings"
          value={staticTotal}
          hint="Semgrep · Bandit · Ruff"
        />
        <StatCard label="AI findings" value={aiTotal} hint="LLM review" />
        <StatCard
          label="LLM spend"
          value={`$${(overview?.total_estimated_cost ?? 0).toFixed(4)}`}
          hint={`${(overview?.total_tokens_used ?? 0).toLocaleString()} tokens`}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Top categories */}
        <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
          <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-gray-700 dark:text-gray-300">
            <TrendingUp size={15} /> Top issue categories
          </h2>
          {trendingQuery.isLoading ? (
            <LoadingSpinner />
          ) : trending && trending.top_categories.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={trending.top_categories} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis type="number" allowDecimals={false} />
                <YAxis
                  type="category"
                  dataKey="category"
                  width={110}
                  tick={{ fontSize: 11 }}
                />
                <Tooltip contentStyle={{ borderRadius: 8, fontSize: 12 }} />
                <Bar dataKey="count" fill="#8b5cf6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <EmptyState title="No category data yet" />
          )}
        </div>

        {/* Hot files */}
        <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
          <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-gray-700 dark:text-gray-300">
            <FileWarning size={15} /> Files with most findings
          </h2>
          {trendingQuery.isLoading ? (
            <LoadingSpinner />
          ) : trending && trending.top_files.length > 0 ? (
            <ul className="space-y-2">
              {trending.top_files.map((file) => {
                const max = trending.top_files[0].count || 1
                return (
                  <li key={file.file_path}>
                    <div className="mb-1 flex items-center justify-between">
                      <span className="truncate font-mono text-xs text-gray-700 dark:text-gray-300">
                        {file.file_path}
                      </span>
                      <span className="ml-2 shrink-0 text-xs font-semibold text-gray-500">
                        {file.count}
                      </span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800">
                      <div
                        className="h-full rounded-full bg-primary-500"
                        style={{ width: `${(file.count / max) * 100}%` }}
                      />
                    </div>
                  </li>
                )
              })}
            </ul>
          ) : (
            <EmptyState title="No file data yet" />
          )}
        </div>
      </div>
    </div>
  )
}
