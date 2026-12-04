import { TableSkeleton } from "@/components/common/table-skeleton";

export default function Loading() {
  return <TableSkeleton withCards={4} rows={10} />;
}
