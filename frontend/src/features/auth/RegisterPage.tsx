import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { AuthLayout } from '@/layouts/AuthLayout'
import { useAuth } from './AuthContext'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Input'
import { Alert } from '@/components/ui/Feedback'
import { extractFieldErrors, getErrorMessage } from '@/utils/errors'

const registerSchema = z
  .object({
    email: z.string().trim().email('Enter a valid email address.'),
    password: z
      .string()
      .min(15, 'Password must be at least 15 characters.')
      .max(128, 'Password must be at most 128 characters.'),
    confirmPassword: z.string(),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: 'Passwords do not match.',
    path: ['confirmPassword'],
  })

type RegisterValues = z.infer<typeof registerSchema>

export function RegisterPage() {
  const { register: registerAccount } = useAuth()
  const navigate = useNavigate()
  const [formError, setFormError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { email: '', password: '', confirmPassword: '' },
  })

  const onSubmit = async (values: RegisterValues) => {
    setFormError(null)
    try {
      await registerAccount({ email: values.email, password: values.password })
      navigate('/verify-email', { replace: true })
    } catch (err) {
      const fieldErrors = extractFieldErrors(err)
      for (const [field, msg] of Object.entries(fieldErrors)) {
        if (field === 'email' || field === 'password') {
          setError(field, { message: msg })
        }
      }
      setFormError(getErrorMessage(err, 'Unable to create account.'))
    }
  }

  return (
    <AuthLayout>
      <div>
        <h2 className="text-[24px] font-semibold tracking-[-0.02em] text-[#172B3A]">
          Create your workspace
        </h2>
        <p className="mt-1 text-sm text-[#64748B]">
          Each account gets an isolated simulation workspace backed by HttpOnly sessions.
        </p>

        {formError && (
          <Alert variant="danger" className="mt-4">
            {formError}
          </Alert>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4" noValidate>
          <Field label="Work email" htmlFor="reg-email" error={errors.email?.message} required>
            <Input
              id="reg-email"
              type="email"
              autoComplete="email"
              placeholder="ops@company.com"
              {...register('email')}
            />
          </Field>

          <Field
            label="Password"
            htmlFor="reg-password"
            error={errors.password?.message}
            hint="Use a passphrase between 15 and 128 characters."
            required
          >
            <Input
              id="reg-password"
              type="password"
              autoComplete="new-password"
              placeholder="At least 15 characters"
              {...register('password')}
            />
          </Field>

          <Field
            label="Confirm password"
            htmlFor="reg-confirm"
            error={errors.confirmPassword?.message}
            required
          >
            <Input
              id="reg-confirm"
              type="password"
              autoComplete="new-password"
              placeholder="Re-enter your password"
              {...register('confirmPassword')}
            />
          </Field>

          <Button type="submit" variant="primary" size="lg" className="w-full" loading={isSubmitting}>
            Create workspace
          </Button>
        </form>

        <p className="mt-6 text-center text-[13px] text-[#64748B]">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-[#168775] hover:text-[#127060]">
            Sign in
          </Link>
        </p>
      </div>
    </AuthLayout>
  )
}
