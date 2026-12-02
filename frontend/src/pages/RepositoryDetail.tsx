import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { GitPullRequest, ArrowLeft } from 'lucide-react'

import { repositoryService } from '@/services/repositories'
import { EmptyState, LoadingSpinner, StatusBadge } from '@/components/ui'

export default function RepositoryDetailPage() {
  const { id } = useParams<{ id: string }>()

  const repoQuery = useQuery({
    queryKey: ['repository', id],
    queryFn: () => repositoryService.get(id!),
    enabled: !!id,
  })

  const prsQuery = useQuery({
    queryKey: ['repository-prs', id],
    queryFn: () => repositoryService.listPullRequests(id!),
    enabled: !!id,
  })

  if (repoQuery.isLoading) return <LoadingSpinner />
  if (repoQuery.error || !repoQuery.data) {
    return <EmptyState title="Repository not found" />
  }

  const repo = repoQuery.data

  return (
    <div className="space-y-6">
      <Link
        to="/repositories"
        className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200"
      >
        <ArrowLeft size={14} /> Repositories
      </Link>

      <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="font-mono text-xl font-bold text-gray-900 dark:text-white">
              {repo.full_name}
            </h1>
            {repo.description && (
              <p className="mt-1 max-w-2xl text-sm text-gray-500 dark:text-gray-400">
                {repo.description}
              </p>
            )}
            <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-gray-400">
              <span>default branch: {repo.default_branch}</span>
              <span>installation: {repo.installation_id}</span>
              <StatusBadge status={repo.is_active ? 'approved' : 'closed'} />
            </div>
          </div>
          <a
            href={`https://github.com/${repo.full_name}`}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg border border-gray-300 px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300 dark:hover:bg-gray-800"
          >
            Open on GitHub ↗
          </a>
        </div>
      </div>

      <div className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <h2 className="mb-4 flex items-center gap-2 text-sm font-semibold text-gray-700 dark:text-gray-300">
          <GitPullRequest size={16} /> Pull requests
        </h2>

        {prsQuery.isLoading ? (
          <LoadingSpinner />
        ) : prsQuery.data && prsQuery.data.length > 0 ? (
          <ul className="divide-y divide-gray-100 dark:divide-gray-800">
            {prsQuery.data.map((pr) => (
              <li key={pr.id}>
                <Link
                  to={`/pull-requests/${pr.id}`}
                  className="flex items-center justify-between gap-3 py-3 transition-colors hover:text-primary-600 dark:hover:text-primary-400"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-gray-900 dark:text-gray-100">
                      #{pr.pr_number} {pr.title}
                    </p>
                    <p className="text-xs text-gray-400">
                      {pr.head_branch} → {pr.base_branch} · by {pr.author} ·{' '}
                      {new Date(pr.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <StatusBadge status={pr.status} />
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            title="No pull requests tracked"
            description="Open a PR against this repository and CodeSentinel will review it automatically."
          />
        )}
      </div>
    </div>
  )
}
