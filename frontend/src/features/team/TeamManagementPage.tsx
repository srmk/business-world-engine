import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";

import { ApiError } from "@/api/client";
import {
  addTeamMember,
  fetchRoles,
  fetchTeamMembers,
  removeTeamMember,
  updateTeamMember,
} from "@/api/team";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import type { RoleName } from "@/types/api";

export function TeamManagementPage() {
  const { activeTenant, user, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canReadTeam = hasPermission("team:read");
  const canManageTeam = hasPermission("team:manage");

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [roleName, setRoleName] = useState<RoleName>("retail_operator");
  const [temporaryPassword, setTemporaryPassword] = useState("");

  const membersQuery = useQuery({
    queryKey: ["team", "members", activeTenant?.id],
    queryFn: fetchTeamMembers,
    enabled: canReadTeam,
  });

  const rolesQuery = useQuery({
    queryKey: ["team", "roles", activeTenant?.id],
    queryFn: fetchRoles,
    enabled: canReadTeam,
  });

  const addMutation = useMutation({
    mutationFn: addTeamMember,
    onSuccess: () => {
      setEmail("");
      setFullName("");
      setTemporaryPassword("");
      void queryClient.invalidateQueries({ queryKey: ["team", "members"] });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({
      membershipId,
      nextRole,
      nextStatus,
    }: {
      membershipId: string;
      nextRole?: RoleName;
      nextStatus?: "active" | "disabled";
    }) =>
      updateTeamMember(membershipId, {
        role_name: nextRole,
        status: nextStatus,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["team", "members"] });
    },
  });

  const removeMutation = useMutation({
    mutationFn: removeTeamMember,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["team", "members"] });
    },
  });

  if (!canReadTeam) {
    return (
      <ErrorState
        title="Access Restricted"
        message="Your current role does not have permission to view team members."
      />
    );
  }

  if (membersQuery.isLoading || rolesQuery.isLoading) {
    return <LoadingState label="Loading team members and roles" />;
  }

  const loadError = membersQuery.error ?? rolesQuery.error;
  if (loadError) {
    return (
      <ErrorState
        title="Unable to load team directory"
        message={loadError instanceof Error ? loadError.message : "Failed to load team."}
        correlationId={loadError instanceof ApiError ? loadError.correlationId : null}
        onRetry={() => void membersQuery.refetch()}
      />
    );
  }

  const members = membersQuery.data ?? [];
  const roles = rolesQuery.data ?? [];

  const handleAddMember = (e: FormEvent) => {
    e.preventDefault();
    addMutation.mutate({
      email,
      full_name: fullName,
      role_name: roleName,
      temporary_password: temporaryPassword.trim() ? temporaryPassword.trim() : null,
    });
  };

  const mutationError = addMutation.error ?? updateMutation.error ?? removeMutation.error;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Team & Access Control</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Manage tenant memberships and RBAC roles for{" "}
          <span className="font-medium text-foreground">{activeTenant?.name}</span>.
        </p>
      </div>

      {mutationError ? (
        <ErrorState
          title="Team update failed"
          message={mutationError instanceof Error ? mutationError.message : "Action failed."}
          correlationId={mutationError instanceof ApiError ? mutationError.correlationId : null}
        />
      ) : null}

      {canManageTeam ? (
        <Card>
          <CardHeader>
            <CardTitle>Add Team Member</CardTitle>
            <CardDescription>
              Provision or attach a user to this tenant with least-privilege RBAC permissions.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAddMember} className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="tm-name">Full Name</Label>
                <Input
                  id="tm-name"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Rivera"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="tm-email">Email</Label>
                <Input
                  id="tm-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="alex@retailer.example"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="tm-role">Role</Label>
                <Select
                  id="tm-role"
                  value={roleName}
                  onChange={(e) => setRoleName(e.target.value as RoleName)}
                >
                  <option value="tenant_admin">tenant_admin</option>
                  <option value="retail_operator">retail_operator</option>
                  <option value="qa_analyst">qa_analyst</option>
                  <option value="viewer">viewer</option>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="tm-pass">Initial Password (optional, min 10 chars)</Label>
                <Input
                  id="tm-pass"
                  type="password"
                  minLength={10}
                  value={temporaryPassword}
                  onChange={(e) => setTemporaryPassword(e.target.value)}
                  placeholder="Auto-generated if omitted"
                />
              </div>
              <div className="md:col-span-2">
                <Button type="submit" disabled={addMutation.isPending}>
                  {addMutation.isPending ? "Adding member..." : "Add Team Member"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Tenant Members ({members.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {members.length === 0 ? (
            <EmptyState
              title="No team members found"
              description="Add a team member above to collaborate within this tenant."
            />
          ) : (
            <div className="divide-y rounded-md border">
              {members.map((member) => {
                const isSelf = member.user_id === user?.id;
                return (
                  <div
                    key={member.membership_id}
                    className="flex flex-wrap items-center justify-between gap-4 p-4"
                  >
                    <div>
                      <div className="flex items-center gap-2 text-sm font-medium">
                        <span>{member.full_name}</span>
                        {isSelf ? (
                          <Badge variant="secondary">You</Badge>
                        ) : null}
                      </div>
                      <p className="text-xs text-muted-foreground">{member.email}</p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={member.status === "active" ? "success" : "warning"}>
                        {member.status}
                      </Badge>
                      {canManageTeam ? (
                        <>
                          <Select
                            aria-label={`Role for ${member.email}`}
                            className="w-40"
                            value={member.role_name}
                            onChange={(e) =>
                              updateMutation.mutate({
                                membershipId: member.membership_id,
                                nextRole: e.target.value as RoleName,
                              })
                            }
                          >
                            <option value="tenant_admin">tenant_admin</option>
                            <option value="retail_operator">retail_operator</option>
                            <option value="qa_analyst">qa_analyst</option>
                            <option value="viewer">viewer</option>
                          </Select>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() =>
                              updateMutation.mutate({
                                membershipId: member.membership_id,
                                nextStatus: member.status === "active" ? "disabled" : "active",
                              })
                            }
                          >
                            {member.status === "active" ? "Disable" : "Activate"}
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            aria-label={`Remove ${member.email}`}
                            onClick={() => removeMutation.mutate(member.membership_id)}
                          >
                            <Trash2 className="h-4 w-4 text-destructive" />
                          </Button>
                        </>
                      ) : (
                        <Badge variant="outline">{member.role_name}</Badge>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Role Permissions Reference</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-2">
          {roles.map((role) => (
            <div key={role.id} className="rounded-md border p-3">
              <p className="font-mono text-sm font-semibold">{role.name}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">{role.description}</p>
              <div className="mt-2 flex flex-wrap gap-1">
                {role.permissions.map((perm) => (
                  <Badge key={perm} variant="secondary" className="font-mono text-[10px]">
                    {perm}
                  </Badge>
                ))}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
