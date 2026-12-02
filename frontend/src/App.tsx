import { Routes, Route, Navigate } from 'react-router-dom'

import MainLayout from './layouts/MainLayout'
import DashboardPage from './pages/Dashboard'
import LoginPage from './pages/Login'
import RegisterPage from './pages/Register'
import RepositoriesPage from './pages/Repositories'
import RepositoryDetailPage from './pages/RepositoryDetail'
import PullRequestDetailPage from './pages/PullRequestDetail'
import AnalyticsPage from './pages/Analytics'
import SettingsPage from './pages/Settings'
import { LoadingSpinner } from './components/ui'
import { useAuth } from './hooks/useAuth'

export default function App() {
  const { isAuthenticated, isLoading } = useAuth()

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <LoadingSpinner label="Starting CodeSentinel…" />
      </div>
    )
  }

  return (
    <Routes>
      {/* Public */}
      <Route
        path="/login"
        element={!isAuthenticated ? <LoginPage /> : <Navigate to="/" replace />}
      />
      <Route
        path="/register"
        element={!isAuthenticated ? <RegisterPage /> : <Navigate to="/" replace />}
      />

      {/* Protected */}
      <Route
        path="/"
        element={isAuthenticated ? <MainLayout /> : <Navigate to="/login" replace />}
      >
        <Route index element={<DashboardPage />} />
        <Route path="repositories" element={<RepositoriesPage />} />
        <Route path="repositories/:id" element={<RepositoryDetailPage />} />
        <Route path="pull-requests/:id" element={<PullRequestDetailPage />} />
        <Route path="analytics" element={<AnalyticsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>

      {/* Catch-all */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
