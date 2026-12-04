import Link from "next/link";
import { Unplug } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Button } from "@/components/ui/button";

export default function ApplicationNotFound() {
  return (
    <div className="bg-card rounded-xl border">
      <EmptyState
        icon={Unplug}
        title="Application not found"
        description="It may have been deleted, or the link is wrong."
        action={<Button asChild variant="outline" size="sm"><Link href="/applications">Back to applications</Link></Button>}
        className="py-16"
      />
    </div>
  );
}
