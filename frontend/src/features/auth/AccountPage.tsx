import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Shield, LogOut, CheckCircle2 } from 'lucide-react'
import { useAuth } from './AuthContext'
import { authService } from '@/services/auth.service'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PageHeader, Surface } from '@/components/ui/Surface'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Input'
import { Badge } from '@/components/ui/Badge'
import { Alert, ConfirmDialog } from '@/components/ui/Feedback'
import { getErrorMessage } from '@/utils/errors'

const changePwdSchema = z.object({
  current_password: z.string().min(15, 'At least 15 characters.').max(128),
  new_password: z.string().min(15, 'At least 15 characters.').max(128),
})

type ChangePwdValues = z.infer<typeof changePwdSchema>

export function AccountPage() {
  const { account, logout, logoutAll } = useAuth()
  const navigate = useNavigate()
  const [feedback, setFeedback] = useState<{ type: 'success' | 'danger'; text: string } | null>(null)
  const [confirmLogoutAll, setConfirmLogoutAll] = useState(false)
  const [signingOutAll, setSigningOutAll] = useState(false)

  const form = useForm<ChangePwdValues>({
    resolver: zodResolver(changePwdSchema),
    defaultValues: { current_password: '', new_password: '' },
  })

  const onChangePassword = async (values: ChangePwdValues) => {
    setFeedback(null)
    try {
      await authService.changePassword(values.current_password, values.new_password)
      setFeedback({ type: 'success', text: 'Password changed. Signing out all sessions…' })
      setTimeout(() => {
        void logout().then(() => navigate('/login', { replace: true }))
      }, 900)
    } catch (err) {
      setFeedback({ type: 'danger', text: getErrorMessage(err, 'Failed to change password.') })
    }
  }

  const handleLogoutAll = async () => {
    setSigningOutAll(true)
    try {
      await logoutAll()
      navigate('/login', { replace: true })
    } finally {
      setSigningOutAll(false)
      setConfirmLogoutAll(false)
    }
  }

  return (
    <DashboardLayout>
      <PageHeader
        title="Account & Security"
        description="Manage your authenticated workspace identity, password, and active sessions."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Surface className="p-5 space-y-4">
          <div className="flex items-center gap-2.5">
            <Shield className="h-4 w-4 text-[#168775]" />
            <h2 className="text-[15px] font-semibold text-[#172B3A]">Identity</h2>
          </div>
          <dl className="divide-y divide-[#EEF1F5] text-[13px]">
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[#64748B]">Email</dt>
              <dd className="font-medium text-[#172B3A]">{account?.email}</dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[#64748B]">Verification status</dt>
              <dd>
                {account?.email_verified ? (
                  <Badge variant="success" dot>
                    <CheckCircle2 className="h-3 w-3" /> Verified
                  </Badge>
                ) : (
                  <div className="flex items-center gap-2">
                    <Badge variant="warning" dot>Unverified</Badge>
                    <Link to="/verify-email" className="text-xs font-medium text-[#168775] hover:underline">
                      Verify
                    </Link>
                  </div>
                )}
              </dd>
            </div>
            <div className="flex items-center justify-between py-2.5 gap-4">
              <dt className="text-[#64748B] shrink-0">User ID</dt>
              <dd className="font-mono text-xs text-[#475569] truncate">{account?.user_id}</dd>
            </div>
            <div className="flex items-center justify-between py-2.5 gap-4">
              <dt className="text-[#64748B] shrink-0">Workspace ID</dt>
              <dd className="font-mono text-xs text-[#475569] truncate">{account?.workspace_id}</dd>
            </div>
          </dl>

          <div className="border-t border-[#E1E6EB] pt-4 flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => void logout().then(() => navigate('/login'))}>
              <LogOut className="h-3.5 w-3.5" />
              Sign out this device
            </Button>
            <Button variant="danger" size="sm" onClick={() => setConfirmLogoutAll(true)}>
              Sign out all sessions
            </Button>
          </div>
        </Surface>

        <Surface className="p-5 space-y-4">
          <h2 className="text-[15px] font-semibold text-[#172B3A]">Change password</h2>
          <p className="text-[13px] text-[#64748B]">
            Updating your password immediately revokes every active session on all devices.
          </p>

          {feedback && <Alert variant={feedback.type}>{feedback.text}</Alert>}

          <form onSubmit={form.handleSubmit(onChangePassword)} className="space-y-3.5" noValidate>
            <Field
              label="Current password"
              htmlFor="acct-cur"
              error={form.formState.errors.current_password?.message}
              required
            >
              <Input
                id="acct-cur"
                type="password"
                autoComplete="current-password"
                {...form.register('current_password')}
              />
            </Field>
            <Field
              label="New password"
              htmlFor="acct-new"
              error={form.formState.errors.new_password?.message}
              hint="15–128 characters."
              required
            >
              <Input
                id="acct-new"
                type="password"
                autoComplete="new-password"
                {...form.register('new_password')}
              />
            </Field>
            <Button type="submit" variant="primary" size="sm" loading={form.formState.isSubmitting}>
              Update password
            </Button>
          </form>
        </Surface>
      </div>

      <ConfirmDialog
        open={confirmLogoutAll}
        title="Sign out of all sessions?"
        description="Every device signed into this account will need to authenticate again."
        confirmLabel="Sign out everywhere"
        loading={signingOutAll}
        onConfirm={handleLogoutAll}
        onClose={() => setConfirmLogoutAll(false)}
      />
    </DashboardLayout>
  )
}
