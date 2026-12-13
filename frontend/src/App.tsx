import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from './components/layout/AppLayout'
import { AdminRoute } from './features/auth/AdminRoute'
import { AuthProvider } from './features/auth/AuthContext'
import { ProtectedRoute } from './features/auth/ProtectedRoute'
import { AdminInquiriesPage } from './pages/admin/AdminInquiriesPage'
import { AdminLogsPage } from './pages/admin/AdminLogsPage'
import { AdminNoticesPage } from './pages/admin/AdminNoticesPage'
import { AdminOverviewPage } from './pages/admin/AdminOverviewPage'
import { AdminPaymentsPage } from './pages/admin/AdminPaymentsPage'
import { AdminUserDetailPage } from './pages/admin/AdminUserDetailPage'
import { AdminUsersPage } from './pages/admin/AdminUsersPage'
import { DashboardPage } from './pages/DashboardPage'
import { InquiryDetailPage } from './pages/InquiryDetailPage'
import { ItemDetailPage } from './pages/ItemDetailPage'
import { ItemFormPage } from './pages/ItemFormPage'
import { ForgotPasswordPage } from './pages/auth/ForgotPasswordPage'
import { KakaoCallbackPage } from './pages/auth/KakaoCallbackPage'
import { AuthFlipPage } from './pages/auth/AuthFlipPage'
import { ResetPasswordPage } from './pages/auth/ResetPasswordPage'
import { VerifyEmailPage } from './pages/auth/VerifyEmailPage'
import { BillingFailPage } from './pages/billing/BillingFailPage'
import { BillingSuccessPage } from './pages/billing/BillingSuccessPage'
import { ItemsPage } from './pages/ItemsPage'
import { NotificationsPage } from './pages/NotificationsPage'
import { SchedulePage } from './pages/SchedulePage'
import { SettingsPage } from './pages/SettingsPage'
import { StatsPage } from './pages/StatsPage'

const queryClient = new QueryClient()

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            {/* 로그인·회원가입은 카드 한 장의 앞뒤라 같은 화면을 쓴다(주소가 바뀌면 카드가 뒤집힘). */}
            <Route path="/login" element={<AuthFlipPage />} />
            <Route path="/signup" element={<AuthFlipPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/auth/kakao/callback" element={<KakaoCallbackPage />} />

            <Route element={<ProtectedRoute />}>
              <Route path="/billing/success" element={<BillingSuccessPage />} />
              <Route path="/billing/fail" element={<BillingFailPage />} />

              <Route element={<AppLayout />}>
                <Route path="/" element={<DashboardPage />} />
                <Route path="/schedule" element={<SchedulePage />} />
                <Route path="/items" element={<ItemsPage />} />
                <Route path="/items/new" element={<ItemFormPage />} />
                <Route path="/items/:id" element={<ItemDetailPage />} />
                <Route path="/items/:id/edit" element={<ItemFormPage />} />
                <Route path="/stats" element={<StatsPage />} />
                <Route path="/notifications" element={<NotificationsPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="/inquiries/:id" element={<InquiryDetailPage />} />
                <Route path="/pricing" element={<Navigate to="/settings?tab=pricing" replace />} />

                <Route element={<AdminRoute />}>
                  <Route path="/admin" element={<AdminOverviewPage />} />
                  <Route path="/admin/users" element={<AdminUsersPage />} />
                  <Route path="/admin/users/:id" element={<AdminUserDetailPage />} />
                  <Route path="/admin/payments" element={<AdminPaymentsPage />} />
                  <Route path="/admin/inquiries" element={<AdminInquiriesPage />} />
                  <Route path="/admin/notices" element={<AdminNoticesPage />} />
                  <Route path="/admin/logs" element={<AdminLogsPage />} />
                </Route>
              </Route>
            </Route>
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
