/** The Nivaran icon: a lotus of leaves under a code tag, on an ivory tile (same drawing as public/favicon.svg). */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" aria-hidden className="logo">
      <defs>
        <linearGradient id="nv-b" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#E4C397" />
          <stop offset="1" stopColor="#C9A372" />
        </linearGradient>
        <linearGradient id="nv-m" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#C9A574" />
          <stop offset="1" stopColor="#8A6440" />
        </linearGradient>
        <linearGradient id="nv-d" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#242320" />
          <stop offset="1" stopColor="#5A4530" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="98" height="98" rx="22" fill="#F5F1E9" stroke="#D8CFC0" strokeWidth="1.5" />
      <g transform="translate(50 50) scale(.88) translate(-50 -49)">
        {[undefined, "matrix(-1 0 0 1 100 0)"].map((t, i) => (
          <g key={i} transform={t} stroke="#F5F1E9" strokeWidth="1.4" strokeLinejoin="round">
            <path d="M50 78 C47 58 36 42 19 34.5 C13 52 22 69 50 78Z" fill="url(#nv-b)" />
            <path d="M50 78 C42 64 28 52 9 47.5 C11 63 28 75 50 78Z" fill="url(#nv-m)" />
            <path d="M50 78 C36 66 18 61 2 64.7 C18 71 38 77 50 78Z" fill="url(#nv-d)" />
          </g>
        ))}
        <path
          d="M41.4 25.3 32.8 32.3 41.4 39.4M58.6 25.3 67.2 32.3 58.6 39.4M53.8 22 46.2 42.6"
          fill="none"
          stroke="#242320"
          strokeWidth="4.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </g>
    </svg>
  );
}
