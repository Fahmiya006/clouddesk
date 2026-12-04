import Link from "next/link";
import { Siren } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Button } from "@/components/ui/button";

export default function IncidentNotFound() {
  return (
    <div className="bg-card rounded-xl border">
      <EmptyState icon={Siren} title="Incident not found" description="The link may be wrong." className="py-16"
        action={<Button asChild variant="outline" size="sm"><Link href="/incidents">Back to incidents</Link></Button>} />
    </div>
  );
}
