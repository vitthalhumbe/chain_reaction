import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { AuthLayout } from '@/layouts/AuthLayout'
import { authService } from '@/services/auth.service'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Input'
import { Alert } from '@/components/ui/Feedback'
import { getErrorMessage } from '@/utils/errors'

const forgotSchema = z.object({
  email: z.string().trim().email('Enter a valid email address.'),
})

const resetSchema = z.object({
  token: z.string().trim().length(43, 'Reset code must be exactly 43 characters.'),
  new_password: z
    .string()
    .min(15, 'Password must be at least 15 characters.')
    .max(128, 'Password must be at most 128 characters.'),
})

type ForgotValues = z.infer<typeof forgotSchema>
type ResetValues = z.infer<typeof resetSchema>

export function ForgotPasswordPage() {
  const navigate = useNavigate()
  const [step, setStep] = useState<'request' | 'reset'>('request')
  const [feedback, setFeedback] = useState<{ type: 'success' | 'danger' | 'info'; text: string } | null>(null)

  const forgotForm = useForm<ForgotValues>({
    resolver: zodResolver(forgotSchema),
    defaultValues: { email: '' },
  })

  const resetForm = useForm<ResetValues>({
    resolver: zodResolver(resetSchema),
    defaultValues: { token: '', new_password: '' },
  })

  const onRequestReset = async (values: ForgotValues) => {
    setFeedback(null)
    try {
      await authService.forgotPassword(values.email)
      setFeedback({
        type: 'info',
        text: 'If an account matches that email, a 43-character reset code has been issued. It expires in 15 minutes.',
      })
      setStep('reset')
    } catch (err) {
      setFeedback({ type: 'danger', text: getErrorMessage(err, 'Could not request password reset.') })
    }
  }

  const onResetPassword = async (values: ResetValues) => {
    setFeedback(null)
    try {
      await authService.resetPassword(values.token, values.new_password)
      setFeedback({ type: 'success', text: 'Password updated. All sessions were signed out. Redirecting to sign in…' })
      setTimeout(() => navigate('/login', { replace: true }), 1200)
    } catch (err) {
      setFeedback({ type: 'danger', text: getErrorMessage(err, 'Invalid or expired reset code.') })
    }
  }

  return (
    <AuthLayout>
      <div>
        <h2 className="text-[24px] font-semibold tracking-[-0.02em] text-[#172B3A]">
          {step === 'request' ? 'Reset your password' : 'Set a new password'}
        </h2>
        <p className="mt-1 text-sm text-[#64748B]">
          {step === 'request'
            ? 'Request a one-time reset code to regain access to your account.'
            : 'Paste the 43-character reset code and choose a new 15–128 character password.'}
        </p>

        {feedback && (
          <Alert variant={feedback.type} className="mt-4">
            {feedback.text}
          </Alert>
        )}

        {step === 'request' ? (
          <form onSubmit={forgotForm.handleSubmit(onRequestReset)} className="mt-6 space-y-4" noValidate>
            <Field label="Account email" htmlFor="forgot-email" error={forgotForm.formState.errors.email?.message} required>
              <Input
                id="forgot-email"
                type="email"
                autoComplete="email"
                placeholder="ops@company.com"
                {...forgotForm.register('email')}
              />
            </Field>
            <Button type="submit" variant="primary" size="lg" className="w-full" loading={forgotForm.formState.isSubmitting}>
              Send reset code
            </Button>
            <button
              type="button"
              onClick={() => setStep('reset')}
              className="w-full text-center text-[13px] font-medium text-[#168775] hover:text-[#127060]"
            >
              I already have a reset code
            </button>
          </form>
        ) : (
          <form onSubmit={resetForm.handleSubmit(onResetPassword)} className="mt-6 space-y-4" noValidate>
            <Field
              label="Reset code"
              htmlFor="reset-token"
              error={resetForm.formState.errors.token?.message}
              hint="Codes are 43 characters and expire after 15 minutes."
              required
            >
              <Input
                id="reset-token"
                type="text"
                className="font-mono text-xs"
                placeholder="Paste 43-character reset code"
                {...resetForm.register('token')}
              />
            </Field>
            <Field
              label="New password"
              htmlFor="reset-password"
              error={resetForm.formState.errors.new_password?.message}
              hint="Must be between 15 and 128 characters."
              required
            >
              <Input
                id="reset-password"
                type="password"
                autoComplete="new-password"
                placeholder="At least 15 characters"
                {...resetForm.register('new_password')}
              />
            </Field>
            <Button type="submit" variant="primary" size="lg" className="w-full" loading={resetForm.formState.isSubmitting}>
              Update password
            </Button>
            <button
              type="button"
              onClick={() => setStep('request')}
              className="w-full text-center text-[13px] text-[#64748B] hover:text-[#172B3A]"
            >
              Request a different code
            </button>
          </form>
        )}

        <p className="mt-6 text-center text-[13px] text-[#64748B]">
          Remembered your password?{' '}
          <Link to="/login" className="font-medium text-[#168775] hover:text-[#127060]">
            Back to sign in
          </Link>
        </p>
      </div>
    </AuthLayout>
  )
}
