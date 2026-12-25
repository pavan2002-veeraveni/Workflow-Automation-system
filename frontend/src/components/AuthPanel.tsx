import React, { useState } from "react";
import { loginUser, registerUser } from "../api";
import { UserProfile } from "../types";

const DEMO_ACCOUNTS = [
  { label: "Admin", username: "admin", password: "AdminPass123!", desc: "Full access + chaos + user management" },
  { label: "Approver", username: "approver", password: "ApproverPass123!", desc: "Run + HITL approve/auto-approve" },
  { label: "Operator", username: "operator", password: "OperatorPass123!", desc: "Start & resume workflow runs" },
  { label: "Viewer", username: "viewer", password: "ViewerPass123!", desc: "Read-only DAG & observability" },
];

export const AuthPanel: React.FC<{ onAuthenticated: (user: UserProfile) => void }> = ({
  onAuthenticated,
}) => {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("AdminPass123!");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res =
        mode === "login"
          ? await loginUser(username, password)
          : await registerUser(username, password);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center p-6">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-6 shadow-xl">
        <h1 className="text-xl font-bold text-white">Topic 11 — Workflow Automation</h1>
        <p className="mt-1 text-xs text-slate-400">
          Role-Based Access Control (RBAC) · Sign in to access the DAG console
        </p>

        <div className="mt-5 flex rounded-lg bg-slate-950 p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`flex-1 rounded-md py-1.5 ${
              mode === "login" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setUsername("");
              setPassword("");
              setError(null);
            }}
            className={`flex-1 rounded-md py-1.5 ${
              mode === "register" ? "bg-sky-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Register (viewer)
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-rose-500/60 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <div>
            <label className="block text-xs text-slate-400">Username</label>
            <input
              type="text"
              required
              minLength={3}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-sky-500"
              placeholder="username"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400">Password</label>
            <input
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white outline-none focus:border-sky-500"
              placeholder={mode === "register" ? "min 8 characters" : "password"}
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-lg bg-sky-600 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
          >
            {busy ? "Authenticating..." : mode === "login" ? "Sign In" : "Create Viewer Account"}
          </button>
        </form>

        {mode === "login" && (
          <div className="mt-5 border-t border-slate-800 pt-4">
            <p className="mb-2 text-[11px] font-medium uppercase tracking-wide text-slate-500">
              Demo Role Accounts (quick fill)
            </p>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((acct) => (
                <button
                  key={acct.username}
                  type="button"
                  onClick={() => {
                    setUsername(acct.username);
                    setPassword(acct.password);
                    setError(null);
                  }}
                  title={acct.desc}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-2 text-left text-xs hover:border-sky-500/60"
                >
                  <div className="font-semibold text-sky-300">{acct.label}</div>
                  <div className="truncate text-[10px] text-slate-400">{acct.desc}</div>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
