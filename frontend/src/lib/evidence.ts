/** W15.07: how an auction's outcome is known. Labels and order are shared by every view and the export. */

export const EVIDENCE_ORDER = ["confirmed_transfer", "confirmed_no_buyer", "inferred", "unknown"] as const
export type EvidenceClass = (typeof EVIDENCE_ORDER)[number]

export const EVIDENCE_LABEL: Record<EvidenceClass, string> = {
  confirmed_transfer: "bestätigter Transfer",
  confirmed_no_buyer: "bestätigt ohne Käufer",
  inferred: "abgeleitet (nicht bestätigt)",
  unknown: "Ausgang unbekannt",
}

/** "12 bestätigter Transfer · 3 abgeleitet (nicht bestätigt)", classes without a case left out */
export function evidenceText(counts: Partial<Record<string, number>> | undefined): string {
  if (!counts) return ""
  return EVIDENCE_ORDER.filter((key) => (counts[key] ?? 0) > 0)
    .map((key) => `${counts[key]} ${EVIDENCE_LABEL[key]}`)
    .join(" · ")
}
