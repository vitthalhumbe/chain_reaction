import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { AuthLayout } from '@/layouts/AuthLayout'
import { useAuth } from './AuthContext'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Input'
import { Alert } from '@/components/ui/Feedback'
import { extractFieldErrors, getErrorMessage } from '@/utils/errors'

const loginSchema = z.object({
  email: z.string().trim().email('Enter a valid email address.'),
  password: z
    .string()
    .min(15, 'Password must be at least 15 characters.')
    .max(128, 'Password must be at most 128 characters.'),
})

type LoginValues = z.infer<typeof loginSchema>

export function LoginPage() {
  const { login, sessionExpired, clearSessionExpired } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from ?? '/dashboard'
  const [formError, setFormError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  const onSubmit = async (values: LoginValues) => {
    setFormError(null)
    clearSessionExpired()
    try {
      await login(values)
      navigate(from, { replace: true })
    } catch (err) {
      const fieldErrors = extractFieldErrors(err)
      for (const [field, msg] of Object.entries(fieldErrors)) {
        if (field === 'email' || field === 'password') {
          setError(field, { message: msg })
        }
      }
      setFormError(getErrorMessage(err, 'Unable to sign in. Check your credentials and try again.'))
    }
  }

  return (
    <AuthLayout>
      <div>
        <h2 className="text-[24px] font-semibold tracking-[-0.02em] text-[#172B3A]">
          Sign in to ChainReaction
        </h2>
        <p className="mt-1 text-sm text-[#64748B]">
          Access your manufacturing workspaces and disruption scenarios.
        </p>

        {sessionExpired && (
          <Alert variant="warning" className="mt-4">
            Your session has expired. Sign in again to continue.
          </Alert>
        )}

        {formError && (
          <Alert variant="danger" className="mt-4">
            {formError}
          </Alert>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4" noValidate>
          <Field label="Work email" htmlFor="login-email" error={errors.email?.message} required>
            <Input
              id="login-email"
              type="email"
              autoComplete="email"
              placeholder="ops@company.com"
              {...register('email')}
            />
          </Field>

          <Field
            label="Password"
            htmlFor="login-password"
            error={errors.password?.message}
            hint="Passwords require 15–128 characters."
            required
          >
            <Input
              id="login-password"
              type="password"
              autoComplete="current-password"
              placeholder="•••••••••••••••"
              {...register('password')}
            />
          </Field>

          <div className="flex items-center justify-end">
            <Link
              to="/forgot-password"
              className="text-[12.5px] font-medium text-[#168775] hover:text-[#127060]"
            >
              Forgot password?
            </Link>
          </div>

          <Button type="submit" variant="primary" size="lg" className="w-full" loading={isSubmitting}>
            Sign in
          </Button>
        </form>

        <p className="mt-6 text-center text-[13px] text-[#64748B]">
          New to ChainReaction?{' '}
          <Link to="/register" className="font-medium text-[#168775] hover:text-[#127060]">
            Create a workspace
          </Link>
        </p>
      </div>
    </AuthLayout>
  )
}
