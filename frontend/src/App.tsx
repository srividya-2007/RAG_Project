import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { WebSocketProvider } from './context/WebSocketContext';
import { ProtectedRoute } from './routes/ProtectedRoute';

import { LandingPage } from './pages/LandingPage';
import { SignupPage } from './pages/auth/SignupPage';
import { LoginPage } from './pages/auth/LoginPage';
import { ForgotPasswordPage } from './pages/auth/ForgotPasswordPage';
import { ResetPasswordPage } from './pages/auth/ResetPasswordPage';
import { VerifyEmailPage } from './pages/auth/VerifyEmailPage';
import { UnauthorizedPage } from './pages/auth/UnauthorizedPage';

import { ResearchAnalystDashboard } from './dashboards/ResearchAnalystDashboard';
import { ResearcherDashboard } from './dashboards/ResearcherDashboard';
import { TeamManagerDashboard } from './dashboards/TeamManagerDashboard';
import { AdminDashboard } from './dashboards/AdminDashboard';

import { ResearchWorkspacePage } from './pages/ResearchWorkspacePage';
import { DocumentsPage } from './pages/DocumentsPage';
import { ReportsPage } from './pages/ReportsPage';
import { SecurityDashboardPage } from './pages/SecurityDashboardPage';
import { TeamManagementPage } from './pages/TeamManagementPage';
import { AdminManagementPage } from './pages/AdminManagementPage';
import { ConfigurationPage } from './pages/ConfigurationPage';
import { ProfileSecurityPage } from './pages/ProfileSecurityPage';
import { NotFoundPage } from './pages/NotFoundPage';

export const App: React.FC = () => (
  <BrowserRouter>
    <ToastProvider>
      <AuthProvider>
        <WebSocketProvider>
          <Routes>
            {/* Public & Auth Routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/signup" element={<SignupPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/unauthorized" element={<UnauthorizedPage />} />

            {/* Role-Specific Dashboards */}
            <Route
              path="/dashboard/analyst"
              element={
                <ProtectedRoute allowedRoles={['research_analyst', 'administrator']}>
                  <ResearchAnalystDashboard />
                </ProtectedRoute>
              }
            />
            <Route
              path="/dashboard/researcher"
              element={
                <ProtectedRoute allowedRoles={['researcher', 'administrator']}>
                  <ResearcherDashboard />
                </ProtectedRoute>
              }
            />
            <Route
              path="/dashboard/manager"
              element={
                <ProtectedRoute allowedRoles={['team_manager', 'administrator']}>
                  <TeamManagerDashboard />
                </ProtectedRoute>
              }
            />
            <Route
              path="/dashboard/admin"
              element={
                <ProtectedRoute allowedRoles={['administrator']}>
                  <AdminDashboard />
                </ProtectedRoute>
              }
            />
            <Route path="/dashboard" element={<Navigate to="/login" replace />} />

            {/* Core Feature Workspaces */}
            <Route
              path="/workspace"
              element={
                <ProtectedRoute>
                  <ResearchWorkspacePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/documents"
              element={
                <ProtectedRoute>
                  <DocumentsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/reports"
              element={
                <ProtectedRoute>
                  <ReportsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/teams"
              element={
                <ProtectedRoute allowedRoles={['team_manager', 'administrator']}>
                  <TeamManagementPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/security"
              element={
                <ProtectedRoute allowedRoles={['administrator']}>
                  <SecurityDashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin"
              element={
                <ProtectedRoute allowedRoles={['administrator']}>
                  <AdminManagementPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/configuration"
              element={
                <ProtectedRoute>
                  <ConfigurationPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/settings"
              element={
                <ProtectedRoute>
                  <ProfileSecurityPage />
                </ProtectedRoute>
              }
            />

            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </WebSocketProvider>
      </AuthProvider>
    </ToastProvider>
  </BrowserRouter>
);

export default App;
