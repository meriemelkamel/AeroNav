// Illustration vectorielle d'un avion de ligne (vue de dessus), sans image externe.
export default function Airliner({ className = "" }) {
  return (
    <svg viewBox="0 0 400 400" className={className} fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="fus" x1="0" x2="1">
          <stop offset="0" stopColor="#dfe9ff" /><stop offset="0.5" stopColor="#ffffff" /><stop offset="1" stopColor="#cfdcf7" />
        </linearGradient>
        <linearGradient id="wing" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" /><stop offset="1" stopColor="#c9d8f6" />
        </linearGradient>
        <filter id="sh" x="-20%" y="-20%" width="140%" height="140%">
          <feDropShadow dx="18" dy="26" stdDeviation="10" floodColor="#08113a" floodOpacity="0.28" />
        </filter>
      </defs>
      <g filter="url(#sh)" transform="rotate(-38 200 200)">
        <path d="M200 160 L360 232 L360 250 L205 222 Z" fill="url(#wing)" />
        <path d="M200 160 L40 232 L40 250 L195 222 Z" fill="url(#wing)" />
        <rect x="296" y="214" width="22" height="34" rx="9" fill="#e7eefc" stroke="#b8c9ee" />
        <rect x="82" y="214" width="22" height="34" rx="9" fill="#e7eefc" stroke="#b8c9ee" />
        <rect x="252" y="196" width="20" height="30" rx="8" fill="#e7eefc" stroke="#b8c9ee" />
        <rect x="128" y="196" width="20" height="30" rx="8" fill="#e7eefc" stroke="#b8c9ee" />
        <path d="M200 318 L262 350 L262 360 L202 346 Z" fill="url(#wing)" />
        <path d="M200 318 L138 350 L138 360 L198 346 Z" fill="url(#wing)" />
        <path d="M200 30 C 214 30 222 60 222 92 L222 320 C 222 352 210 372 200 380 C 190 372 178 352 178 320 L178 92 C 178 60 186 30 200 30 Z" fill="url(#fus)" stroke="#c3d3f3" />
        <path d="M190 62 C 194 50 206 50 210 62 L208 70 L192 70 Z" fill="#163c8e" />
        <path d="M200 330 L200 372" stroke="#1662f5" strokeWidth="5" strokeLinecap="round" />
        {Array.from({ length: 14 }).map((_, i) => (
          <circle key={i} cx="186" cy={96 + i * 15} r="1.8" fill="#8ea8dc" />
        ))}
        {Array.from({ length: 14 }).map((_, i) => (
          <circle key={`r${i}`} cx="214" cy={96 + i * 15} r="1.8" fill="#8ea8dc" />
        ))}
      </g>
    </svg>
  );
}
