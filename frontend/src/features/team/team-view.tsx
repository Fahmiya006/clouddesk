"use client";

import { useState } from "react";
import { ApiError } from "@/lib/api/errors";
import { USE_API } from "@/lib/config";
import { addMember, changeRole, removeMember } from "@/services/actions";
import type { ColumnDef } from "@tanstack/react-table";
import { Loader2, Trash2, UserPlus } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { DataTable } from "@/components/data-table/data-table";
import { SortableHeader } from "@/components/data-table/sortable-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { timeAgo } from "@/lib/format";
import type { Member, Role } from "@/types/monitoring";

const roles: { value: Role; label: string; can: string }[] = [
  { value: "owner", label: "Owner", can: "Everything, including billing and deleting the organization." },
  { value: "admin", label: "Admin", can: "Manage members, API keys and agent keys." },
  { value: "member", label: "Member", can: "Add and edit servers, applications, alert rules and incidents." },
  { value: "viewer", label: "Viewer", can: "Read-only access to dashboards and history." },
];
const roleRank: Record<Role, number> = { owner: 3, admin: 2, member: 1, viewer: 0 };
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const initials = (m: Member) =>
  (m.full_name || m.email).split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join("");

// Add, change and remove members. Live mode calls the /members endpoints.
export function TeamView({ initial, myRole = "owner", orgName = "Acme Cloud" }: { initial: Member[]; myRole?: Role; orgName?: string }) {
  const [members, setMembers] = useState(initial);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("member");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState<string | null>(null);
  const canManage = myRole === "owner" || myRole === "admin";
  const owners = members.filter((m) => m.role === "owner").length;

  async function invite(e: React.FormEvent) {
    e.preventDefault();
    const value = email.trim().toLowerCase();
    if (!EMAIL.test(value)) return setError("Enter a valid email address.");
    if (members.some((m) => m.email === value)) return setError("This person is already in the team.");
    setError(null);
    setSending(true);
    try {
      const added = await addMember(value, role);
      setMembers((ms) => [...ms, added]);
      setEmail("");
    } catch (err) {
      // 404: no CloudDesk account with that email yet
      setError(err instanceof ApiError && err.status === 404 ? "No CloudDesk account uses this email. Ask them to sign up first, then add them." : err instanceof Error ? err.message : "Could not add this person.");
    } finally {
      setSending(false);
    }
  }

  async function act(fn: () => Promise<void>, apply: () => void) {
    setError(null);
    try {
      await fn();
      apply();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
  }

  const columns: ColumnDef<Member>[] = [
    {
      id: "name",
      accessorFn: (m) => `${m.full_name} ${m.email}`,
      header: ({ column }) => <SortableHeader column={column} title="Member" />,
      cell: ({ row }) => {
        const m = row.original;
        return (
          <div className="flex min-w-[220px] items-center gap-3">
            <span className="bg-secondary grid size-8 shrink-0 place-items-center rounded-full text-xs font-medium">{initials(m)}</span>
            <div className="min-w-0">
              <p className="truncate font-medium">
                {m.full_name || m.email}
                {m.status === "invited" && <Badge variant="outline" className="text-muted-foreground ml-2 align-middle">Invited</Badge>}
              </p>
              {m.full_name && <p className="text-muted-foreground truncate text-xs">{m.email}</p>}
            </div>
          </div>
        );
      },
    },
    {
      accessorKey: "role",
      header: ({ column }) => <SortableHeader column={column} title="Role" />,
      sortingFn: (a, b) => roleRank[a.original.role] - roleRank[b.original.role],
      filterFn: "equals",
      cell: ({ row }) => {
        const m = row.original;
        const lastOwner = m.role === "owner" && owners === 1;
        if (!canManage || lastOwner) return <span className="text-sm capitalize">{m.role}</span>;
        return (
          <Select value={m.role} onValueChange={(v) => act(() => changeRole(m.user_id, v as Role), () => setMembers((ms) => ms.map((x) => (x.user_id === m.user_id ? { ...x, role: v as Role } : x))))}>
            <SelectTrigger size="sm" className="w-28" aria-label={`Role for ${m.full_name || m.email}`}><SelectValue /></SelectTrigger>
            <SelectContent>
              {roles.map((r) => <SelectItem key={r.value} value={r.value}>{r.label}</SelectItem>)}
            </SelectContent>
          </Select>
        );
      },
    },
    {
      accessorKey: "last_active_at",
      header: "Last active",
      cell: ({ row }) => (
        <span className="text-muted-foreground text-xs" suppressHydrationWarning>
          {row.original.last_active_at ? timeAgo(row.original.last_active_at) : "–"}
        </span>
      ),
      enableGlobalFilter: false,
    },
    {
      id: "actions",
      header: () => <span className="sr-only">Actions</span>,
      cell: ({ row }) => {
        const m = row.original;
        if (!canManage || (m.role === "owner" && owners === 1)) return null;
        return confirmRemove === m.user_id ? (
          <div className="flex justify-end gap-1.5">
            <Button variant="ghost" size="sm" onClick={() => setConfirmRemove(null)}>Cancel</Button>
            <Button variant="destructive" size="sm" onClick={() => act(() => removeMember(m.user_id), () => { setMembers((ms) => ms.filter((x) => x.user_id !== m.user_id)); setConfirmRemove(null); })}>
              Remove
            </Button>
          </div>
        ) : (
          <div className="flex justify-end">
            <Button variant="ghost" size="icon-sm" onClick={() => setConfirmRemove(m.user_id)} aria-label={`Remove ${m.full_name || m.email}`}>
              <Trash2 />
            </Button>
          </div>
        );
      },
    },
  ];

  return (
    <>
      <PageHeader title="Team" description={`${members.length} people in ${orgName}. Roles decide what each person can change.`} />

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          {canManage && (
            <Card>
              <CardHeader>
                <CardTitle>{USE_API ? "Add a teammate" : "Invite someone"}</CardTitle>
                <CardDescription>{USE_API ? "They need a CloudDesk account first. Email invitations are coming later." : "They\u2019ll get an email with a link to join."}</CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={invite} noValidate className="flex flex-col gap-2 sm:flex-row">
                  <div className="flex-1">
                    <label htmlFor="invite-email" className="sr-only">Email</label>
                    <Input id="invite-email" type="email" placeholder="name@company.com" value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={!!error} />
                  </div>
                  <Select value={role} onValueChange={(v) => setRole(v as Role)}>
                    <SelectTrigger className="sm:w-32" aria-label="Role"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {roles.filter((r) => r.value !== "owner").map((r) => <SelectItem key={r.value} value={r.value}>{r.label}</SelectItem>)}
                    </SelectContent>
                  </Select>
                  <Button type="submit" disabled={sending}>
                    {sending ? <Loader2 className="animate-spin" /> : <UserPlus />} {USE_API ? "Add" : "Send invite"}
                  </Button>
                </form>
                {error && <p className="text-bad mt-2 text-xs">{error}</p>}
              </CardContent>
            </Card>
          )}

          <Card className="pt-4 pb-4">
            <CardContent className="px-0">
              <DataTable
                columns={columns}
                data={members}
                searchPlaceholder="Search name or email…"
                emptyTitle="Just you so far"
                emptyDescription="Invite your team to share dashboards and incidents."
                filters={[{ columnId: "role", label: "Roles", options: roles.map((r) => ({ value: r.value, label: r.label })) }]}
              />
            </CardContent>
          </Card>
        </div>

        <Card className="h-fit">
          <CardHeader><CardTitle>What each role can do</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-4">
              {roles.map((r) => (
                <div key={r.value}>
                  <dt className="text-sm font-medium">{r.label}</dt>
                  <dd className="text-muted-foreground mt-0.5 text-xs">{r.can}</dd>
                </div>
              ))}
            </dl>
            <p className="text-muted-foreground mt-5 border-t pt-4 text-xs">Every organization keeps at least one owner.</p>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
