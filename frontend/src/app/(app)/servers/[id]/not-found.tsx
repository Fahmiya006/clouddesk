import Link from "next/link";
import { ServerOff } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Button } from "@/components/ui/button";

export default function ServerNotFound() {
  return (
    <div className="bg-card rounded-xl border">
      <EmptyState
        icon={ServerOff}
        title="Server not found"
        description="It may have been deleted, or the link is wrong."
        action={
          <Button asChild variant="outline" size="sm">
            <Link href="/servers">Back to servers</Link>
          </Button>
        }
        className="py-16"
      />
    </div>
  );
}
