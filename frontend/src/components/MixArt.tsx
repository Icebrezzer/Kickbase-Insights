export function MixArt() {
  return (
<svg className="mix-art" aria-hidden="true" viewBox="0 0 520 280" preserveAspectRatio="xMaxYMax meet"><defs><pattern id="mix-d" width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1.7" fill="currentColor"/></pattern><pattern id="mix-w" width="9" height="13" patternUnits="userSpaceOnUse"><path d="M1 1h4v6H1Z" fill="var(--bg)"/></pattern></defs>
<path d="M0 250 155 94 93 96 298 15 505 58 470 173 518 230 343 279Z" fill="url(#mix-d)"/>
<g transform="translate(324 154) rotate(25)"><circle r="130" fill="#141317" stroke="currentColor" strokeWidth="4"/>{Array.from({ length: 20 }, (_, i) => <circle key={i} r={53 + i * 4} stroke="#fbe6b2" strokeOpacity=".27" fill="none" />)}<circle r="49" fill="currentColor"/><circle r="8" fill="#131313"/><path d="M-112 -27A115 115 0 0 1 -47 -105 M46 105A115 115 0 0 0 112 27" fill="none" stroke="#fff3cd" opacity=".8" strokeWidth="4"/></g>
{[34,67,52,98,68,72,48,38,34,41,59,45,87,68,137,94,58].map((h,i) => <g key={i} transform={`translate(${i * 30} ${280 - h})`}><rect width="29" height={h} fill="currentColor"/><rect x="3" y="6" width="23" height={h} fill="url(#mix-w)"/></g>)}
<g transform="translate(218 190) rotate(-16)" stroke="#171318" strokeLinejoin="round"><circle r="90" fill="#fff1cd" strokeWidth="8"/><path d="M-22 -13 5 -34 35 -12 23 20 -12 20ZM-85 -15 -63 -34 -55 -8 -72 22 -88 18M-43 73 -43 50 -11 47 7 80 -5 89M56 59 48 30 73 4 88 12 77 43M57 -67 65 -47 39 -46 17 -70 27 -83M-63 -61 -28 -83 -16 -68 -49 -54Z" fill="#171318"/><path d="M-22 -13 -55 -8M5 -34 17 -70M35 -12 65 -47 73 4M23 20 48 30M-12 20 -11 47M-43 50 -72 22M-63 -34 -49 -54M7 80 56 59" strokeWidth="4" fill="none"/><path d="M-88 2Q-53 96 81 27A87 87 0 0 1-88 2" fill="url(#mix-d)" stroke="none"/>
<g transform="translate(-65 -105) rotate(-7)" fill="#ffc94e" strokeWidth="6"><path d="M0 0 35 18 59 -19 78 19 117 -3 100 48 16 48Z"/><path d="M15 38H103"/><path d="M51 18 59 9 67 18 59 27Z" fill="#171318"/></g></g>
<g fill="currentColor"><path d="m461 32 6 22 21 6 -21 5 -6 22 -5 -22 -21 -5 21 -6ZM91 94l4 15 15 4 -15 4 -4 15 -4 -15 -15 -4 15 -4Z"/></g></svg>
  )
}
