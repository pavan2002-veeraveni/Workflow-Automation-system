import React from "react";
import { AuditLogEntry, UserProfile, UserRole } from "../types";

const ROLES: UserRole[] = ["viewer", "operator", "approver", "admin"];

export const AdminPanel: React.FC<{
  currentUser: UserProfile;
  users: UserProfile[];
  auditLogs: AuditLogEntry[];
  onRoleChange: (userId: string, role: UserRole) => void;
}> = ({ currentUser, users, auditLogs, onRoleChange }) => {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 text-lg font-semibold text-white">User &amp; Role Management</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2">Username</th>
                <th>Role</th>
                <th>Permissions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="py-2 font-mono font-semibold text-sky-300">
                    {u.username}
                    {u.id === currentUser.id && (
                      <span className="ml-1.5 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                        you
                      </span>
                    )}
                  </td>
                  <td>
                    <select
                      value={u.role}
                      disabled={u.id === currentUser.id}
                      onChange={(e) => onRoleChange(u.id, e.target.value as UserRole)}
                      className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white disabled:opacity-50"
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {r}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="font-mono text-[10px] text-slate-400">
                    {u.permissions.length} granted
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="mb-3 text-lg font-semibold text-white">
          RBAC Security Audit Log ({auditLogs.length})
        </h2>
        <div className="max-h-60 space-y-1 overflow-y-auto font-mono text-[11px]">
          {auditLogs.map((log) => (
            <div
              key={log.id}
              className="flex items-center justify-between gap-2 rounded bg-slate-950/70 px-2 py-1"
            >
              <span className="truncate text-slate-300">
                <span className={log.allowed ? "text-emerald-400" : "text-rose-400"}>
                  [{log.allowed ? "ALLOW" : "DENY"}]
                </span>{" "}
                {log.username || "anon"} ({log.role || "none"}) · {log.action}
              </span>
              <span className="shrink-0 text-[10px] text-slate-500">{log.resource}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
