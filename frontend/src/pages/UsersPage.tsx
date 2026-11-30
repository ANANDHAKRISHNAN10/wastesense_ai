import { useCallback, useEffect, useState } from "react";
import { Users, UserCheck, Shield, KeyRound, LogIn, UserPlus } from "lucide-react";
import { api } from "../services/api";
import type { UserProfile, UserRole } from "../types/waste";
import type { AuthMode } from "../components/AuthModal";

interface Props {
  currentUser: UserProfile | null;
  onUserUpdated: (user: UserProfile) => void;
  onOpenAuth: (mode: AuthMode) => void;
}

const PROVIDER_LABELS: Record<string, string> = {
  local: "Local Account",
  firebase_email: "Firebase Email",
  firebase_google: "Google (Firebase)",
  hybrid: "Local + Firebase",
};

export default function UsersPage({ currentUser, onUserUpdated, onOpenAuth }: Props) {
  const [fullName, setFullName] = useState(currentUser?.full_name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [profileMsg, setProfileMsg] = useState<string | null>(null);
  const [profileErr, setProfileErr] = useState<string | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);

  const [users, setUsers] = useState<UserProfile[]>([]);
  const [loadingUsers, setLoadingUsers] = useState(() => Boolean(currentUser && currentUser.role === "admin"));
  const [usersErr, setUsersErr] = useState<string | null>(null);

  const loadDirectory = useCallback(async () => {
    if (!currentUser || currentUser.role !== "admin") return;
    setLoadingUsers(true);
    setUsersErr(null);
    try {
      const list = await api.listUsers();
      setUsers(list);
    } catch (err) {
      setUsersErr(err instanceof Error ? err.message : "Failed to load users.");
    } finally {
      setLoadingUsers(false);
    }
  }, [currentUser]);

  useEffect(() => {
    if (!currentUser || currentUser.role !== "admin") return;
    let active = true;
    api
      .listUsers()
      .then((list) => {
        if (!active) return;
        setUsers(list);
        setUsersErr(null);
      })
      .catch((err) => {
        if (!active) return;
        setUsersErr(err instanceof Error ? err.message : "Failed to load users.");
      })
      .finally(() => {
        if (active) setLoadingUsers(false);
      });
    return () => {
      active = false;
    };
  }, [currentUser]);

  if (!currentUser) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 max-w-xl mx-auto text-center space-y-4">
        <div className="w-12 h-12 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto">
          <Users className="w-6 h-6" />
        </div>
        <h3 className="text-lg font-bold text-slate-900">Sign In or Create an Account</h3>
        <p className="text-sm text-slate-500">
          Multiple operators and administrators can create accounts using standard email/username credentials or Firebase Authentication (Email/Password &amp; Google Sign-In).
        </p>
        <div className="flex items-center justify-center gap-3 pt-2">
          <button
            onClick={() => onOpenAuth("login")}
            className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium rounded-lg border border-slate-300 hover:bg-slate-50 text-slate-700"
          >
            <LogIn className="w-4 h-4" /> Sign In
          </button>
          <button
            onClick={() => onOpenAuth("signup")}
            className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white"
          >
            <UserPlus className="w-4 h-4" /> Sign Up
          </button>
        </div>
      </div>
    );
  }

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfileErr(null);
    setProfileMsg(null);
    setSavingProfile(true);
    try {
      const payload: { full_name?: string; current_password?: string; new_password?: string } = {
        full_name: fullName.trim(),
      };
      if (newPassword) {
        payload.new_password = newPassword;
        if (currentPassword) payload.current_password = currentPassword;
      }
      const updated = await api.updateMe(payload);
      onUserUpdated(updated);
      setCurrentPassword("");
      setNewPassword("");
      setProfileMsg("Profile updated successfully.");
    } catch (err) {
      setProfileErr(err instanceof Error ? err.message : "Failed to update profile.");
    } finally {
      setSavingProfile(false);
    }
  };

  const handleUpdateMember = async (
    targetUserId: number,
    patch: { role?: UserRole; is_active?: boolean }
  ) => {
    setUsersErr(null);
    try {
      const updated = await api.updateUserAdmin(targetUserId, patch);
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      if (updated.id === currentUser.id) {
        onUserUpdated(updated);
      }
    } catch (err) {
      setUsersErr(err instanceof Error ? err.message : "Failed to update user.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-full bg-emerald-600 text-white font-bold flex items-center justify-center text-sm uppercase">
              {(currentUser.full_name || currentUser.username).slice(0, 2)}
            </div>
            <div className="min-w-0">
              <h3 className="font-semibold text-slate-900 truncate">{currentUser.full_name || currentUser.username}</h3>
              <p className="text-xs text-slate-500 truncate">@{currentUser.username}</p>
            </div>
          </div>

          <div className="space-y-2 text-xs border-t border-slate-100 pt-3">
            <div className="flex justify-between">
              <span className="text-slate-500">Email</span>
              <span className="font-medium text-slate-800">{currentUser.email || "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Role</span>
              <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold uppercase text-[10px]">
                {currentUser.role}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Auth Provider</span>
              <span className="font-medium text-slate-800">
                {PROVIDER_LABELS[currentUser.auth_provider] || currentUser.auth_provider}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Joined</span>
              <span className="text-slate-700">{new Date(currentUser.created_at).toLocaleDateString()}</span>
            </div>
          </div>
        </div>

        <form onSubmit={handleSaveProfile} className="lg:col-span-2 bg-white p-5 rounded-xl border border-slate-200 space-y-4">
          <h3 className="font-semibold text-slate-800 flex items-center gap-2">
            <KeyRound className="w-4 h-4 text-emerald-600" /> Profile &amp; Local Password
          </h3>
          {profileErr && <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{profileErr}</div>}
          {profileMsg && <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-700">{profileMsg}</div>}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-medium text-slate-600 block mb-1">Display Name</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                required
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600 block mb-1">
                {currentUser.auth_provider.startsWith("firebase") ? "Set Local Password (optional)" : "New Password (optional)"}
              </label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                minLength={6}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
              />
            </div>
            {newPassword && (currentUser.auth_provider === "local" || currentUser.auth_provider === "hybrid") && (
              <div>
                <label className="text-xs font-medium text-slate-600 block mb-1">Current Password</label>
                <input
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="Required to change password"
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
                  required
                />
              </div>
            )}
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={savingProfile}
              className="px-4 py-2 text-xs font-semibold bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 disabled:opacity-60"
            >
              {savingProfile ? "Saving..." : "Save Profile"}
            </button>
          </div>
        </form>
      </div>

      {currentUser.role === "admin" ? (
        <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="font-semibold text-slate-800 flex items-center gap-2">
              <Shield className="w-4 h-4 text-emerald-600" /> Registered Users &amp; Role Management ({users.length})
            </h3>
            <button
              type="button"
              onClick={() => void loadDirectory()}
              className="text-xs px-3 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600 font-medium"
            >
              Refresh List
            </button>
          </div>

          {usersErr && <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{usersErr}</div>}

          {loadingUsers ? (
            <p className="text-sm text-slate-400 py-4">Loading user accounts...</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 uppercase">
                    <th className="py-2.5 pr-4">User</th>
                    <th className="py-2.5 pr-4">Email</th>
                    <th className="py-2.5 pr-4">Provider</th>
                    <th className="py-2.5 pr-4">Role</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5">Last Login</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="py-2.5 pr-4">
                        <div className="font-semibold text-slate-900">{u.full_name || u.username}</div>
                        <div className="text-slate-400">@{u.username}</div>
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600">{u.email || "—"}</td>
                      <td className="py-2.5 pr-4 text-slate-600">{PROVIDER_LABELS[u.auth_provider] || u.auth_provider}</td>
                      <td className="py-2.5 pr-4">
                        <select
                          value={u.role}
                          onChange={(e) => void handleUpdateMember(u.id, { role: e.target.value as UserRole })}
                          className="border border-slate-300 rounded-md px-2 py-1 bg-white text-xs font-medium"
                        >
                          <option value="admin">admin</option>
                          <option value="operator">operator</option>
                          <option value="viewer">viewer</option>
                        </select>
                      </td>
                      <td className="py-2.5 pr-4">
                        <button
                          type="button"
                          disabled={u.id === currentUser.id}
                          onClick={() => void handleUpdateMember(u.id, { is_active: !u.is_active })}
                          className={`px-2.5 py-1 rounded-full font-semibold disabled:opacity-50 ${
                            u.is_active
                              ? "bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                              : "bg-red-50 text-red-700 hover:bg-red-100"
                          }`}
                        >
                          {u.is_active ? "Active" : "Disabled"}
                        </button>
                      </td>
                      <td className="py-2.5 text-slate-500">
                        {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className="bg-slate-100 border border-slate-200 rounded-xl p-4 text-xs text-slate-600 flex items-center gap-2">
          <UserCheck className="w-4 h-4 text-emerald-600 shrink-0" />
          Signed in with <strong>{currentUser.role}</strong> permissions. You can view telemetry, manage hardware E-Stop / manual sorting, reset bins, and relabel uncertain detections.
        </div>
      )}
    </div>
  );
}
