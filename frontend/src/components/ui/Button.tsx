import { forwardRef, type ButtonHTMLAttributes } from 'react'
import { Loader2 } from 'lucide-react'
import { cn } from '@/utils/cn'

type ButtonVariant = 'primary' | 'accent' | 'secondary' | 'outline' | 'ghost' | 'danger'
type ButtonSize = 'xs' | 'sm' | 'md' | 'lg'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
}

const variantStyles: Record<ButtonVariant, string> = {
  primary: 'bg-[#172B3A] text-white hover:bg-[#213B4F] border border-transparent shadow-[0_1px_2px_rgba(23,43,58,0.12)]',
  accent: 'bg-[#168775] text-white hover:bg-[#127060] border border-transparent shadow-[0_1px_2px_rgba(22,135,117,0.18)]',
  secondary: 'bg-[#F1F5F9] text-[#172B3A] hover:bg-[#E2E8F0] border border-transparent',
  outline: 'bg-white text-[#172B3A] hover:bg-[#F6F8FA] border border-[#E1E6EB] shadow-[0_1px_1px_rgba(15,23,42,0.03)]',
  ghost: 'bg-transparent text-[#334E63] hover:bg-[#F1F5F9] border border-transparent',
  danger: 'bg-[#B42318] text-white hover:bg-[#912018] border border-transparent',
}

const sizeStyles: Record<ButtonSize, string> = {
  xs: 'h-7 px-2.5 text-xs gap-1.5 rounded-md',
  sm: 'h-8 px-3 text-[13px] gap-1.5 rounded-md',
  md: 'h-9 px-3.5 text-sm gap-2 rounded-md',
  lg: 'h-10 px-4 text-sm gap-2 rounded-md',
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'outline', size = 'md', loading = false, disabled, children, type = 'button', ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      className={cn(
        'inline-flex items-center justify-center font-medium transition-colors select-none whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed',
        variantStyles[variant],
        sizeStyles[size],
        className,
      )}
      {...props}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />}
      {children}
    </button>
  ),
)
Button.displayName = 'Button'
