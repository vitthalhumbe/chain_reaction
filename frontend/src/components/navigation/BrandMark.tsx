export function BrandMark({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect width="32" height="32" rx="7" fill="#172B3A" />
      <path
        d="M9 12.5C9 10.567 10.567 9 12.5 9H16.5"
        stroke="#168775"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <path
        d="M23 19.5C23 21.433 21.433 23 19.5 23H15.5"
        stroke="#FFFFFF"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <circle cx="9.5" cy="19.5" r="3" stroke="#FFFFFF" strokeWidth="2.2" />
      <circle cx="22.5" cy="12.5" r="3" stroke="#168775" strokeWidth="2.2" />
      <path
        d="M12.5 19.5L19.5 12.5"
        stroke="#94A3B8"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeDasharray="2 2.5"
      />
    </svg>
  )
}
