/**
 * Shared money conversion utilities.
 * Backend stores integer paise (₹500 = 50000).
 * Frontend displays INR. Never do arithmetic on formatted display strings.
 */

const MAX_SAFE_PAISE = 9007199254740991

export function paiseToInrNumber(paise: number): number {
  return paise / 100
}

/**
 * Parses an INR decimal input string (e.g. "65000", "120.50") into strict integer paise.
 * Avoids floating-point rounding drift.
 */
export function inrToPaise(input: string | number): number {
  const raw = typeof input === 'number' ? String(input) : input.replaceAll(',', '').trim()
  if (!raw || !/^\d+(\.\d{1,2})?$/.test(raw)) {
    throw new Error('Enter a valid INR amount (up to 2 decimal places).')
  }
  const [wholePart = '0', fracPart = ''] = raw.split('.')
  const paise = Number(wholePart) * 100 + Number(fracPart.padEnd(2, '0'))
  if (!Number.isSafeInteger(paise) || paise < 0 || paise > MAX_SAFE_PAISE) {
    throw new Error('Amount is out of safe integer range.')
  }
  return paise
}

const inrFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
  minimumFractionDigits: 0,
})

const inrExactFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
  minimumFractionDigits: 2,
})

export function formatInrFromPaise(paise: number, options?: { exact?: boolean }): string {
  const value = paise / 100
  return options?.exact ? inrExactFormatter.format(value) : inrFormatter.format(value)
}

export function formatPaiseInputValue(paise: number): string {
  const whole = Math.floor(paise / 100)
  const rem = Math.abs(paise % 100)
  return rem === 0 ? String(whole) : `${whole}.${String(rem).padStart(2, '0')}`
}

export function formatCompactInrFromPaise(paise: number): string {
  const value = paise / 100
  if (Math.abs(value) >= 1_00_00_000) return `₹${(value / 1_00_00_000).toFixed(2)}Cr`
  if (Math.abs(value) >= 1_00_000) return `₹${(value / 1_00_000).toFixed(2)}L`
  if (Math.abs(value) >= 1_000) return `₹${(value / 1_000).toFixed(1)}k`
  return formatInrFromPaise(paise)
}
