import { createContext, useContext, useState } from "react"
import { useLeagueId } from "@/lib/league"
import { cdnUrl, position } from "@/lib/kickbase"
import { portraitSources, type PortraitIndex } from "@/lib/portraits"

export const PortraitContext = createContext<PortraitIndex | undefined>(undefined)

export function usePortrait(id: string | undefined, team: string | null, image?: string | null) {
  const index = useContext(PortraitContext)
  const league = useLeagueId()
  const entry = id && index?.players[id]
  const row = entry && entry.team === team ? entry : undefined
  const paths = portraitSources(id, cdnUrl(image), row, league, index?.demo ?? true, cdnUrl)
  const key = JSON.stringify(paths)
  const [failure, setFailure] = useState({ key: "", step: 0 })
  const step = failure.key === key ? failure.step : 0
  const src = paths[step]
  return { src, number: row?.number, onError: () => setFailure({ key, step: step + 1 }) }
}

export function MixPlaceholder({ number, pos }: { number?: number | null; pos?: number | null }) {
  const label = number && number > 0 ? number : pos ? position(pos).short : "KB"
  return <svg viewBox="0 0 80 80" className="size-full" aria-hidden="true">
    <rect width="80" height="80" fill="var(--fg)" className="dark:fill-[#13120f]" />
    <path d="M-8 46L55 0H82L0 67Z" fill="var(--accent)" opacity=".55" />
    <path d="M5 22H78M5 30H78M5 38H78M5 46H78M5 54H78" stroke="var(--sticker)" strokeWidth="3" strokeDasharray="2 5" />
    <path d="M4 82L9 57 29 48 30 43 26 37 24 22 31 14 45 12 54 18 55 31 51 41 49 47 71 57 78 82Z"
      fill="#241523" className="dark:fill-[#13120f]" stroke="var(--sticker)" strokeWidth="2.5" />
    <path d="M25 51L40 58 54 51" fill="none" stroke="var(--sticker)" strokeWidth="2" />
    <text x="40" y="73" textAnchor="middle" fill="var(--sticker)" fontSize="16" fontFamily="Anton, sans-serif">{label}</text>
  </svg>
}
