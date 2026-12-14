// Marca de SIGED: una cama dentro de un anillo (el ciclo de la cama)
export default function Logo({ size = 44 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" role="img" aria-label="SIGED">
      <defs>
        <linearGradient id="siged-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#00a3b0" />
          <stop offset="1" stopColor="#5a3c81" />
        </linearGradient>
      </defs>
      <rect width="100" height="100" rx="27" fill="url(#siged-g)" />
      <path d="M30.2 78.3 A34.5 34.5 0 1 1 78.3 69.8" fill="none" stroke="#a8e6eb" strokeWidth="5.8" strokeLinecap="round" />
      <circle cx="78.3" cy="69.8" r="5.8" fill="#fff" />
      <g fill="#fff">
        <rect x="30" y="35" width="5" height="29" rx="2" />
        <rect x="30" y="50.5" width="40" height="9" rx="2.5" />
        <rect x="65" y="50.5" width="5" height="13.5" rx="2" />
        <rect x="37.5" y="42.2" width="14" height="6.6" rx="3" />
      </g>
    </svg>
  )
}
