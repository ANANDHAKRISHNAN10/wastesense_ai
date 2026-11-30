import { FirebaseError, initializeApp } from "firebase/app";
import {
  createUserWithEmailAndPassword,
  getAuth,
  GoogleAuthProvider,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
  updateProfile,
  type Auth,
} from "firebase/auth";

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || "",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || "",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || "",
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || "",
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || "",
  appId: import.meta.env.VITE_FIREBASE_APP_ID || "",
};

export const isFirebaseConfigured = Boolean(
  firebaseConfig.apiKey && firebaseConfig.authDomain && firebaseConfig.projectId && firebaseConfig.appId
);

let firebaseAuth: Auth | null = null;
if (isFirebaseConfigured) {
  const app = initializeApp(firebaseConfig);
  firebaseAuth = getAuth(app);
}

export { firebaseAuth };

function requireAuth(): Auth {
  if (!firebaseAuth) {
    throw new Error("Firebase Authentication is not configured in this build.");
  }
  return firebaseAuth;
}

export function formatFirebaseError(err: unknown): string {
  if (!(err instanceof FirebaseError)) {
    return err instanceof Error ? err.message : "Firebase authentication failed.";
  }
  switch (err.code) {
    case "auth/email-already-in-use":
      return "An account with this email already exists in Firebase.";
    case "auth/invalid-credential":
    case "auth/wrong-password":
    case "auth/user-not-found":
      return "Incorrect email or password.";
    case "auth/invalid-email":
      return "Please enter a valid email address.";
    case "auth/weak-password":
      return "Password must be at least 6 characters.";
    case "auth/popup-closed-by-user":
      return "Google sign-in popup was closed before completing.";
    case "auth/popup-blocked":
      return "Popup was blocked by your browser. Please allow popups and retry.";
    case "auth/unauthorized-domain":
      return `Domain "${window.location.hostname}" is not in Firebase Authorized Domains. Use standard login/signup or open https://wastesense-ai-web26.web.app.`;
    case "auth/too-many-requests":
      return "Too many attempts. Please wait a moment and try again.";
    default:
      return err.message;
  }
}

export async function firebaseSignUpWithEmail(
  email: string,
  password: string,
  fullName?: string
): Promise<string> {
  const auth = requireAuth();
  try {
    const cred = await createUserWithEmailAndPassword(auth, email.trim(), password);
    if (fullName?.trim()) {
      await updateProfile(cred.user, { displayName: fullName.trim() });
    }
    return await cred.user.getIdToken(true);
  } catch (err) {
    throw new Error(formatFirebaseError(err), { cause: err });
  }
}

export async function firebaseSignInWithEmail(email: string, password: string): Promise<string> {
  const auth = requireAuth();
  try {
    const cred = await signInWithEmailAndPassword(auth, email.trim(), password);
    return await cred.user.getIdToken(true);
  } catch (err) {
    throw new Error(formatFirebaseError(err), { cause: err });
  }
}

export async function firebaseSignInWithGoogle(): Promise<{ idToken: string; fullName: string | null }> {
  const auth = requireAuth();
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  try {
    const cred = await signInWithPopup(auth, provider);
    const idToken = await cred.user.getIdToken(true);
    return { idToken, fullName: cred.user.displayName };
  } catch (err) {
    throw new Error(formatFirebaseError(err), { cause: err });
  }
}

export async function firebaseSendPasswordReset(email: string): Promise<void> {
  const auth = requireAuth();
  try {
    await sendPasswordResetEmail(auth, email.trim());
  } catch (err) {
    throw new Error(formatFirebaseError(err), { cause: err });
  }
}

export async function firebaseSignOutClient(): Promise<void> {
  if (!firebaseAuth) return;
  try {
    await signOut(firebaseAuth);
  } catch {
    // Ignore local client cleanup errors during logout.
  }
}
