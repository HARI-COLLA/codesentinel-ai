import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { FolderGit2, Plus, Trash2, ExternalLink, Building2, ChevronRight } from 'lucide-react'
import toast from 'react-hot-toast'

import { repositoryService } from '@/services/repositories'
import { organizationService } from '@/services/analytics'
import { getErrorMessage } from '@/services/api'
import { EmptyState, LoadingSpinner, StatusBadge } from '@/components/ui'

export default function RepositoriesPage() {
  const queryClient = useQueryClient()
  const [view, setView] = useState<'repos' | 'create-org' | 'connect-repo'>('repos')

  const orgsQuery = useQuery({
    queryKey: ['organizations'],
    queryFn: () => organizationService.list(),
  })

  const reposQuery = useQuery({
    queryKey: ['repositories'],
    queryFn: () => repositoryService.list(),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => repositoryService.remove(id),
    onSuccess: () => {
      toast.success('Repository disconnected')
      queryClient.invalidateQueries({ queryKey: ['repositories'] })
    },
    onError: (e) => toast.error(getErrorMessage(e)),
  })

  const hasOrgs = (orgsQuery.data?.length ?? 0) > 0

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Repositories</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Connected GitHub repositories under review
          </p>
        </div>
        <div className="flex gap-2">
          {!hasOrgs && (
            <button
              onClick={() => setView(v => v === 'create-org' ? 'repos' : 'create-org')}
              className="inline-flex items-center gap-2 rounded-lg border border-primary-300 px-3 py-2 text-sm font-medium text-primary-700 hover:bg-primary-50 dark:border-primary-700 dark:text-primary-300"
            >
              <Building2 size={16} /> New organization
            </button>
          )}
          <button
            onClick={() => setView(v => v === 'connect-repo' ? 'repos' : 'connect-repo')}
            disabled={!hasOrgs}
            title={!hasOrgs ? 'Create an organization first' : ''}
            className="inline-flex items-center gap-2 rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white hover:bg-primary-700 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Plus size={16} /> Connect repo
          </button>
        </div>
      </div>

      {/* Onboarding banner for new users */}
      {orgsQuery.isSuccess && !hasOrgs && view !== 'create-org' && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-5 dark:border-blue-900/40 dark:bg-blue-900/20">
          <h2 className="text-sm font-semibold text-blue-800 dark:text-blue-300">
            Welcome to CodeSentinel AI! 👋
          </h2>
          <p className="mt-1 text-sm text-blue-700 dark:text-blue-400">
            To get started, create an organization — then connect a GitHub repository.
            Every pull request will be reviewed automatically.
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-blue-600 dark:text-blue-400">
            <span className="flex items-center gap-1 font-medium">
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-blue-600 text-white text-xs">1</span>
              Create organization
            </span>
            <ChevronRight size={12} />
            <span className="flex items-center gap-1">
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-blue-200 dark:bg-blue-800 text-xs">2</span>
              Install GitHub App
            </span>
            <ChevronRight size={12} />
            <span className="flex items-center gap-1">
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-blue-200 dark:bg-blue-800 text-xs">3</span>
              Connect repository
            </span>
          </div>
          <button
            onClick={() => setView('create-org')}
            className="mt-3 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            Create your first organization →
          </button>
        </div>
      )}

      {/* Create Org form */}
      {view === 'create-org' && (
        <CreateOrgForm
          onDone={() => {
            setView('repos')
            queryClient.invalidateQueries({ queryKey: ['organizations'] })
          }}
          onCancel={() => setView('repos')}
        />
      )}

      {/* Connect Repo form */}
      {view === 'connect-repo' && hasOrgs && (
        <ConnectForm
          organizations={orgsQuery.data ?? []}
          onDone={() => {
            setView('repos')
            queryClient.invalidateQueries({ queryKey: ['repositories'] })
          }}
          onCancel={() => setView('repos')}
        />
      )}

      {/* Repository cards */}
      {reposQuery.isLoading ? (
        <LoadingSpinner />
      ) : reposQuery.data && reposQuery.data.length > 0 ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {reposQuery.data.map((repo) => (
            <div
              key={repo.id}
              className="group rounded-xl border border-gray-200 bg-white p-5 shadow-sm hover:shadow-md dark:border-gray-800 dark:bg-gray-900"
            >
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-3">
                  <div className="rounded-lg bg-primary-50 p-2 dark:bg-primary-900/30">
                    <FolderGit2 size={18} className="text-primary-600 dark:text-primary-400" />
                  </div>
                  <div className="min-w-0">
                    <Link
                      to={`/repositories/${repo.id}`}
                      className="block truncate font-mono text-sm font-semibold text-gray-900 hover:text-primary-600 dark:text-gray-100"
                    >
                      {repo.full_name}
                    </Link>
                    <p className="text-xs text-gray-400">branch: {repo.default_branch}</p>
                  </div>
                </div>
                <button
                  onClick={() =>
                    window.confirm(`Disconnect ${repo.full_name}?`) &&
                    deleteMutation.mutate(repo.id)
                  }
                  className="rounded-lg p-1.5 text-gray-300 opacity-0 hover:bg-danger-50 hover:text-danger-600 group-hover:opacity-100 dark:text-gray-600"
                  aria-label="Disconnect"
                >
                  <Trash2 size={16} />
                </button>
              </div>

              {repo.description && (
                <p className="mt-3 line-clamp-2 text-sm text-gray-500 dark:text-gray-400">
                  {repo.description}
                </p>
              )}

              <div className="mt-4 flex items-center justify-between">
                <StatusBadge status={repo.is_active ? 'approved' : 'closed'} />
                <a
                  href={`https://github.com/${repo.full_name}`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-xs text-gray-400 hover:text-gray-600"
                >
                  <ExternalLink size={12} /> GitHub ↗
                </a>
              </div>
            </div>
          ))}
        </div>
      ) : hasOrgs ? (
        <EmptyState
          title="No repositories connected"
          description="Connect a GitHub repository and every pull request will be reviewed automatically."
        />
      ) : null}
    </div>
  )
}

// ─── Create Organization form ─────────────────────────────────────────────────
import { api } from '@/services/api'

function CreateOrgForm({
  onDone,
  onCancel,
}: {
  onDone: () => void
  onCancel: () => void
}) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')

  const mutation = useMutation({
    mutationFn: () =>
      api.post('/organizations', { name: name.trim(), description: description.trim() || undefined }),
    onSuccess: () => {
      toast.success(`Organization "${name}" created!`)
      onDone()
    },
    onError: (e) => toast.error(getErrorMessage(e)),
  })

  const inputClass =
    'w-full rounded-lg border border-gray-300 bg-white px-3.5 py-2.5 text-sm dark:border-gray-700 dark:bg-gray-800 dark:text-white outline-none focus:border-primary-500 focus:ring-2 focus:ring-primary-200 dark:focus:ring-primary-900'

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); mutation.mutate() }}
      className="space-y-4 rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900"
    >
      <div>
        <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300">
          Create organization
        </h2>
        <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
          An organization groups repositories and team members under one billing entity.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400">
            Name *
          </label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Acme Corp"
            className={inputClass}
            required
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400">
            Description
          </label>
          <input
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Optional short description"
            className={inputClass}
          />
        </div>
      </div>

      <div className="flex gap-2">
        <button
          type="submit"
          disabled={mutation.isPending || !name.trim()}
          className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white hover:bg-primary-700 disabled:opacity-60"
        >
          {mutation.isPending ? 'Creating…' : 'Create organization'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300"
        >
          Cancel
        </button>
      </div>
    </form>
  )
}

// ─── Connect Repository form ───────────────────────────────────────────────────
function ConnectForm({
  organizations,
  onDone,
  onCancel,
}: {
  organizations: { id: string; name: string }[]
  onDone: () => void
  onCancel: () => void
}) {
  const [organizationId, setOrganizationId] = useState(organizations[0]?.id ?? '')
  const [installationId, setInstallationId] = useState('')
  const [githubRepoId, setGithubRepoId] = useState('')
  const [fullName, setFullName] = useState('')

  const connectMutation = useMutation({
    mutationFn: () =>
      repositoryService.connect({
        organization_id: organizationId,
        installation_id: installationId,
        github_repo_id: parseInt(githubRepoId, 10),
        full_name: fullName || undefined,
      }),
    onSuccess: (repo) => {
      toast.success(`Connected ${repo.full_name}`)
      onDone()
    },
    onError: (e) => toast.error(getErrorMessage(e)),
  })

  const inputClass =
    'w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm dark:border-gray-700 dark:bg-gray-800 dark:text-white'

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); connectMutation.mutate() }}
      className="space-y-4 rounded-xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-gray-900"
    >
      <div>
        <h2 className="text-sm font-semibold text-gray-700 dark:text-gray-300">
          Connect a repository
        </h2>
        <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
          First{' '}
          <a
            href="https://github.com/apps/codesentinel-ai/installations/new"
            target="_blank"
            rel="noreferrer"
            className="font-medium text-primary-600 hover:underline dark:text-primary-400"
          >
            install the CodeSentinel GitHub App ↗
          </a>{' '}
          on the repository, then paste the IDs from the installation URL:
          <br />
          <code className="text-xs">
            github.com/settings/installations/<strong>INSTALLATION_ID</strong>
          </code>
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400">
            Organization *
          </label>
          <select
            value={organizationId}
            onChange={(e) => setOrganizationId(e.target.value)}
            className={inputClass}
            required
          >
            {organizations.map((org) => (
              <option key={org.id} value={org.id}>{org.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400">
            Repo full name * <span className="font-normal text-gray-400">(owner/repo)</span>
          </label>
          <input
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="acme/api-server"
            className={inputClass}
            required
            pattern="^[^/]+/[^/]+"
            title="Format: owner/repo"
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400">
            Installation ID *
          </label>
          <input
            value={installationId}
            onChange={(e) => setInstallationId(e.target.value)}
            placeholder="47123890"
            className={inputClass}
            required
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400">
            GitHub repo ID *
          </label>
          <input
            value={githubRepoId}
            onChange={(e) => setGithubRepoId(e.target.value)}
            placeholder="721893452"
            type="number"
            className={inputClass}
            required
          />
          <p className="mt-1 text-xs text-gray-400">
            Find it at: <code>api.github.com/repos/owner/repo</code> → <code>id</code>
          </p>
        </div>
      </div>

      <div className="flex gap-2">
        <button
          type="submit"
          disabled={connectMutation.isPending}
          className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-semibold text-white hover:bg-primary-700 disabled:opacity-60"
        >
          {connectMutation.isPending ? 'Connecting…' : 'Connect repository'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300"
        >
          Cancel
        </button>
      </div>
    </form>
  )
}
