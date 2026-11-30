import { useState } from "react";
import { X, ShieldCheck, KeyRound, Mail, User as UserIcon, Flame } from "lucide-react";
import {
  firebaseSendPasswordReset,
  firebaseSignInWithEmail,
  firebaseSignInWithGoogle,
  firebaseSignUpWithEmail,
  isFirebaseConfigured,
} from "../lib/firebase";
import { api } from "../services/api";
import type { UserProfile } from "../types/waste";

export type AuthMode = "login" | "signup";
export type AuthProviderMode = "local" | "firebase";

interface Props {
  initialMode: AuthMode;
  initialError?: string | null;
  onClose: () => void;
  onSuccess: (user: UserProfile) => void;
}

export default function AuthModal({ initialMode, initialError = null, onClose, onSuccess }: Props) {
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [provider, setProvider] = useState<AuthProviderMode>("local");
  const [identifier, setIdentifier] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(initialError);
  const [info, setInfo] = useState<string | null>(null);

  const switchMode = (nextMode: AuthMode) => {
    setMode(nextMode);
    setError(null);
    setInfo(null);
    setPassword("");
    setConfirmPassword("");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);

    if (mode === "signup" && password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setBusy(true);
    try {
      let user: UserProfile;
      if (provider === "local") {
        if (mode === "login") {
          user = await api.login(identifier, password);
        } else {
          user = await api.signup({
            username,
            email,
            password,
            full_name: fullName,
          });
        }
      } else {
        if (mode === "login") {
          const idToken = await firebaseSignInWithEmail(email, password);
          user = await api.loginWithFirebase({ id_token: idToken });
        } else {
          const idToken = await firebaseSignUpWithEmail(email, password, fullName);
          user = await api.loginWithFirebase({
            id_token: idToken,
            full_name: fullName.trim() || undefined,
            username: username.trim() || undefined,
          });
        }
      }
      onSuccess(user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleGoogleSignIn = async () => {
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      const { idToken, fullName: googleName } = await firebaseSignInWithGoogle();
      const user = await api.loginWithFirebase({
        id_token: idToken,
        full_name: googleName || undefined,
      });
      onSuccess(user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Sign-In failed.");
    } finally {
      setBusy(false);
    }
  };

  const handlePasswordReset = async () => {
    setError(null);
    setInfo(null);
    if (!email.trim()) {
      setError("Enter your Firebase account email first to receive a password reset link.");
      return;
    }
    setBusy(true);
    try {
      await firebaseSendPasswordReset(email);
      setInfo("Password reset link sent to your email address.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to send reset email.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4 z-50">
      <div className="bg-white rounded-2xl w-full max-w-md shadow-2xl border border-slate-200 overflow-hidden">
        <div className="px-6 pt-5 pb-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h3 className="font-bold text-lg text-slate-900">
              {mode === "login" ? "Sign In to AI WasteSense" : "Create Operator Account"}
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Sign in with your account credentials or Firebase Authentication.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100"
            aria-label="Close modal"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 space-y-4">
          <div className="grid grid-cols-2 bg-slate-100 p-1 rounded-xl text-xs font-semibold">
            <button
              type="button"
              onClick={() => switchMode("login")}
              className={`py-2 rounded-lg transition ${
                mode === "login" ? "bg-white text-slate-900 shadow-xs" : "text-slate-500 hover:text-slate-700"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode("signup")}
              className={`py-2 rounded-lg transition ${
                mode === "signup" ? "bg-white text-slate-900 shadow-xs" : "text-slate-500 hover:text-slate-700"
              }`}
            >
              Sign Up
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2 text-xs">
            <button
              type="button"
              onClick={() => { setProvider("local"); setError(null); setInfo(null); }}
              className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg border font-medium transition ${
                provider === "local"
                  ? "border-emerald-600 bg-emerald-50 text-emerald-800"
                  : "border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              Account Login
            </button>
            <button
              type="button"
              disabled={!isFirebaseConfigured}
              onClick={() => { setProvider("firebase"); setError(null); setInfo(null); }}
              className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg border font-medium transition disabled:opacity-50 ${
                provider === "firebase"
                  ? "border-amber-500 bg-amber-50 text-amber-800"
                  : "border-slate-200 text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Flame className="w-3.5 h-3.5" />
              Firebase Auth
            </button>
          </div>

          {error && (
            <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">
              {error}
            </div>
          )}
          {info && (
            <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-700">
              {info}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3">
            {mode === "signup" && (
              <div>
                <label className="text-xs font-medium text-slate-600 block mb-1">Full Name</label>
                <div className="relative">
                  <UserIcon className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Alex Morgan"
                    className="w-full border border-slate-300 rounded-lg pl-9 pr-3 py-2 text-sm focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
                    required
                  />
                </div>
              </div>
            )}

            {provider === "local" && mode === "login" ? (
              <div>
                <label className="text-xs font-medium text-slate-600 block mb-1">Username or Email</label>
                <div className="relative">
                  <UserIcon className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder="username or email@example.com"
                    autoComplete="username"
                    className="w-full border border-slate-300 rounded-lg pl-9 pr-3 py-2 text-sm focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
                    required
                  />
                </div>
              </div>
            ) : (
              <>
                {(mode === "signup" && provider === "local") && (
                  <div>
                    <label className="text-xs font-medium text-slate-600 block mb-1">
                      Username <span className="text-slate-400">(letters, numbers, . _ -)</span>
                    </label>
                    <input
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder="alex_morgan"
                      pattern="^[a-zA-Z0-9_.\-]{3,32}$"
                      title="3-32 characters using letters, numbers, dot, underscore, or hyphen"
                      autoComplete="username"
                      className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
                      required
                    />
                  </div>
                )}

                {mode === "signup" && provider === "firebase" && (
                  <div>
                    <label className="text-xs font-medium text-slate-600 block mb-1">
                      Username <span className="text-slate-400">(optional)</span>
                    </label>
                    <input
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder="Auto-generated from email if blank"
                      pattern="^[a-zA-Z0-9_.\-]{3,32}$"
                      title="3-32 characters using letters, numbers, dot, underscore, or hyphen"
                      className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
                    />
                  </div>
                )}

                <div>
                  <label className="text-xs font-medium text-slate-600 block mb-1">Email Address</label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="operator@example.com"
                      autoComplete="email"
                      className="w-full border border-slate-300 rounded-lg pl-9 pr-3 py-2 text-sm focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
                      required
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-xs font-medium text-slate-600">Password</label>
                {provider === "firebase" && mode === "login" && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handlePasswordReset}
                    className="text-[11px] text-emerald-700 hover:underline font-medium"
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <div className="relative">
                <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === "signup" ? "Minimum 6 characters" : "Enter your password"}
                  minLength={mode === "signup" ? 6 : 1}
                  autoComplete={mode === "signup" ? "new-password" : "current-password"}
                  className="w-full border border-slate-300 rounded-lg pl-9 pr-3 py-2 text-sm focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
                  required
                />
              </div>
            </div>

            {mode === "signup" && (
              <div>
                <label className="text-xs font-medium text-slate-600 block mb-1">Confirm Password</label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter password"
                    minLength={6}
                    autoComplete="new-password"
                    className="w-full border border-slate-300 rounded-lg pl-9 pr-3 py-2 text-sm focus:outline-hidden focus:ring-2 focus:ring-emerald-500"
                    required
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full py-2.5 text-sm font-semibold bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 disabled:opacity-60 transition"
            >
              {busy
                ? "Please wait..."
                : mode === "login"
                  ? provider === "firebase"
                    ? "Sign In with Firebase Email"
                    : "Sign In"
                  : provider === "firebase"
                    ? "Sign Up with Firebase Email"
                    : "Create Account"}
            </button>
          </form>

          {isFirebaseConfigured && (
            <>
              <div className="relative flex items-center py-1">
                <div className="flex-grow border-t border-slate-200" />
                <span className="shrink mx-3 text-[11px] uppercase tracking-wider text-slate-400 font-medium">
                  or continue with
                </span>
                <div className="flex-grow border-t border-slate-200" />
              </div>

              <button
                type="button"
                disabled={busy}
                onClick={handleGoogleSignIn}
                className="w-full py-2.5 px-3 border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-50 flex items-center justify-center gap-2.5 transition disabled:opacity-60"
              >
                <svg className="w-4 h-4" viewBox="0 0 24 24" aria-hidden="true">
                  <path
                    fill="#EA4335"
                    d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.9-5.5 3.9-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.1.8 3.9 1.5l2.7-2.6C16.9 3.3 14.7 2.4 12 2.4 6.7 2.4 2.4 6.7 2.4 12S6.7 21.6 12 21.6c6.9 0 9.1-4.8 9.1-7.3 0-.5-.1-.9-.1-1.3H12z"
                  />
                </svg>
                Continue with Google (Firebase)
              </button>
            </>
          )}

          <p className="text-[11px] text-slate-400 text-center">
            New accounts start with Operator access for conveyor control, bin resets, and active-learning review.
          </p>
        </div>
      </div>
    </div>
  );
}
