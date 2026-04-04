import { BrowserRouter, Route, Routes, Navigate } from 'react-router-dom'
import { LoginPage } from './pages/LoginPage'
import { RegisterPage } from './pages/RegisterPage'
import { DashboardPage } from './pages/DashboardPage'
import { ForgeWizardPage } from './pages/ForgeWizardPage'
import { EnvironmentDetailPage } from './pages/EnvironmentDetailPage'
import { ReportPage } from './pages/ReportPage'
import { ProtectedRoute } from './components/ProtectedRoute'
import AttackConsolePage from './pages/AttackConsolePage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/dashboard" element={
          <ProtectedRoute><DashboardPage /></ProtectedRoute>
        } />
        <Route path="/forge" element={
          <ProtectedRoute><ForgeWizardPage /></ProtectedRoute>
        } />
        <Route path="/environments/:id" element={
          <ProtectedRoute><EnvironmentDetailPage /></ProtectedRoute>
        } />
        <Route path="/environments/:id/attack" element={
          <ProtectedRoute><AttackConsolePage /></ProtectedRoute>
        } />
        <Route path="/environments/:id/report" element={
          <ProtectedRoute><ReportPage /></ProtectedRoute>
        } />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
