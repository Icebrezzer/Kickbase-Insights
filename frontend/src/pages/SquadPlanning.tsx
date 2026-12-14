import { SquadPlanCard } from "@/components/SquadPlanCard"
import { SquadPlannerCard } from "@/components/SquadPlannerCard"
import { PageHeader } from "@/components/ui"

export default function SquadPlanning() {
  return <>
    <PageHeader title="Kaderplanung" description="Startelf, Reserven und mögliche Verstärkungen" />
    <div className="space-y-4"><SquadPlanCard /><SquadPlannerCard /></div>
  </>
}
