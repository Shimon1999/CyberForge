import { useAuth } from '../hooks/useAuth'

export function DashboardPage() {
  const { user, logout } = useAuth()

  return (
    <div className="min-h-screen bg-gray-950 text-white p-8">
      <div className="max-w-4xl mx-auto">
        <div className="flex justify-between items-center mb-8">
          <div>
            <h1 className="text-3xl font-bold">CyberForge</h1>
            <p className="text-gray-400 text-sm mt-1">Vulnerable Environment Platform</p>
          </div>
          <div className="flex items-center gap-4">
            <span className="text-gray-400 text-sm">{user?.email}</span>
            <button onClick={logout}
              className="px-4 py-1 text-sm text-gray-400 border border-gray-700 rounded hover:border-gray-500 transition">
              Sign out
            </button>
          </div>
        </div>
        <div className="bg-gray-900 rounded-lg border border-gray-800 p-12 text-center">
          <div className="text-4xl mb-4">⚡</div>
          <p className="text-lg text-gray-300">No environments yet.</p>
          <p className="text-sm text-gray-500 mt-2">Environment builder coming in Phase 3.</p>
        </div>
      </div>
    </div>
  )
}
