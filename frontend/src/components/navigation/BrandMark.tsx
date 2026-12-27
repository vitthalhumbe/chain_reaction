export function BrandMark({ size = 28 }: { size?: number }) {
  return (
    <span
      aria-hidden="true"
      className="block shrink-0 bg-current"
      style={{ width: size, height: size, mask: 'url(/mark.svg) center / contain no-repeat' }}
    />
  )
}

export function Wordmark() {
  return (
    <img
      src="/chainreaction.webp"
      alt="ChainReaction"
      className="aspect-[8/1] w-40 object-cover sm:w-48"
    />
  )
}
