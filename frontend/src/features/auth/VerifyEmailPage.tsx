import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { CheckCircle2, Mail } from 'lucide-react'
import { AuthLayout } from '@/layouts/AuthLayout'
import { useAuth } from './AuthContext'
import { authService } from '@/services/auth.service'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Input'
import { Alert } from '@/components/ui/Feedback'
import { getErrorMessage } from '@/utils/errors'

const verifySchema = z.object({
  token: z
    .string()
    .trim()
    .length(43, 'Verification code must be exactly 43 characters.'),
})

type VerifyValues = z.infer<typeof verifySchema>

export function VerifyEmailPage() {
  const { account, refreshSession } = useAuth()
  const navigate = useNavigate()
  const [statusMessage, setStatusMessage] = useState<{ type: 'success' | 'danger' | 'info'; text: string } | null>(null)
  const [resending, setResending] = useState(false)

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<VerifyValues>({
    resolver: zodResolver(verifySchema),
    defaultValues: { token: '' },
  })

  const onSubmit = async (values: VerifyValues) => {
    setStatusMessage(null)
    try {
      await authService.verifyEmail(values.token)
      await refreshSession()
      setStatusMessage({ type: 'success', text: 'Email verified successfully. Redirecting to dashboard…' })
      setTimeout(() => navigate('/dashboard', { replace: true }), 900)
    } catch (err) {
      setStatusMessage({ type: 'danger', text: getErrorMessage(err, 'Invalid or expired verification code.') })
    }
  }

  const handleResend = async () => {
    setStatusMessage(null)
    setResending(true)
    try {
      await authService.resendVerification()
      setStatusMessage({
        type: 'info',
        text: 'A new verification code has been queued. Wait 60 seconds before requesting another.',
      })
    } catch (err) {
      setStatusMessage({ type: 'danger', text: getErrorMessage(err, 'Could not resend verification code.') })
    } finally {
      setResending(false)
    }
  }

  if (account?.email_verified) {
    return (
      <AuthLayout>
        <div className="space-y-4">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#ECF7F2] text-[#16794F]">
            <CheckCircle2 className="h-5 w-5" />
          </div>
          <h2 className="text-[22px] font-semibold text-[#172B3A]">Email verified</h2>
          <p className="text-sm text-[#64748B]">
            Your account <strong className="text-[#172B3A]">{account.email}</strong> is verified and ready to use.
          </p>
          <Link to="/dashboard">
            <Button variant="primary" className="mt-2">
              Go to dashboard
            </Button>
          </Link>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout>
      <div>
        <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-[#E1E6EB] bg-white text-[#168775]">
          <Mail className="h-5 w-5" />
        </div>
        <h2 className="text-[24px] font-semibold tracking-[-0.02em] text-[#172B3A]">
          Verify your email
        </h2>
        <p className="mt-1 text-sm text-[#64748B]">
          {account
            ? `Enter the 43-character verification code sent to ${account.email}.`
            : 'Sign in first, then enter the 43-character verification code from your inbox.'}
        </p>

        {!account && (
          <Alert variant="warning" className="mt-4">
            Verification requires an active signed-in session.{' '}
            <Link to="/login" className="font-semibold underline">
              Sign in
            </Link>
          </Alert>
        )}

        {statusMessage && (
          <Alert variant={statusMessage.type} className="mt-4">
            {statusMessage.text}
          </Alert>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4" noValidate>
          <Field
            label="Verification code"
            htmlFor="verify-token"
            error={errors.token?.message}
            hint="In local development, check the latest .eml file inside .local-mail/."
            required
          >
            <Input
              id="verify-token"
              type="text"
              placeholder="Paste 43-character code"
              className="font-mono text-xs"
              disabled={!account}
              {...register('token')}
            />
          </Field>

          <Button type="submit" variant="primary" size="lg" className="w-full" disabled={!account} loading={isSubmitting}>
            Verify email
          </Button>
        </form>

        <div className="mt-5 flex items-center justify-between text-[13px]">
          <button
            type="button"
            disabled={!account || resending}
            onClick={handleResend}
            className="font-medium text-[#168775] hover:text-[#127060] disabled:opacity-50"
          >
            {resending ? 'Sending…' : 'Resend verification code'}
          </button>
          <Link to="/dashboard" className="text-[#64748B] hover:text-[#172B3A]">
            Continue to dashboard
          </Link>
        </div>
      </div>
    </AuthLayout>
  )
}
