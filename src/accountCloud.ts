import {
  GoogleAuthProvider,
  onAuthStateChanged,
  signInWithPopup,
  signOut,
  type User,
} from "firebase/auth";
import {
  doc,
  getDoc,
  serverTimestamp,
  setDoc,
  updateDoc,
} from "firebase/firestore";
import { auth, db, handleFirestoreError, OperationType } from "./firebase";
import {
  createDefaultProgress,
  mergeProgressSnapshots,
  normalizePlayerProgress,
} from "../web_account_sync.mjs";

export function subscribeAuthState(callback: (user: User | null) => void) {
  return onAuthStateChanged(auth, callback);
}

export async function signInWithGoogleAccount() {
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  const cred = await signInWithPopup(auth, provider);
  try {
    await ensureUserProfileDoc(cred.user);
  } catch (_) {
    // Allow Firebase Auth session to succeed with local fallback if Firestore is temporarily unreachable.
  }
  return cred.user;
}

export async function signOutAccount() {
  await signOut(auth);
}

export async function ensureUserProfileDoc(user: User) {
  const userRef = doc(db, "users", user.uid);
  try {
    const snap = await getDoc(userRef);
    const safeName =
      String(user.displayName || user.email?.split("@")[0] || "Скиталец")
        .trim()
        .slice(0, 80) || "Скиталец";
    if (!snap.exists()) {
      await setDoc(userRef, {
        uid: user.uid,
        displayName: safeName,
        role: "author",
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
    }
    return snap.exists() ? snap.data() : { uid: user.uid, displayName: safeName, role: "author" };
  } catch (err) {
    handleFirestoreError(err, OperationType.WRITE, `users/${user.uid}`);
  }
}

export async function loadCloudPlayerProgress(uid: string, profileId = "main") {
  const path = `users/${uid}/progress/${profileId}`;
  const ref = doc(db, "users", uid, "progress", profileId);
  try {
    const snap = await getDoc(ref);
    if (!snap.exists()) {
      return null;
    }
    return normalizePlayerProgress(snap.data(), uid);
  } catch (err) {
    handleFirestoreError(err, OperationType.GET, path);
  }
}

export async function saveCloudPlayerProgress(
  uid: string,
  progressInput: Record<string, unknown>,
  profileId = "main"
) {
  const path = `users/${uid}/progress/${profileId}`;
  const ref = doc(db, "users", uid, "progress", profileId);
  const norm = normalizePlayerProgress({ ...progressInput, profileId }, uid);

  try {
    const snap = await getDoc(ref);
    if (!snap.exists()) {
      await setDoc(ref, {
        ...norm,
        createdAt: serverTimestamp(),
        updatedAt: serverTimestamp(),
      });
    } else {
      await updateDoc(ref, {
        ...norm,
        createdAt: snap.data().createdAt,
        updatedAt: serverTimestamp(),
      });
    }
    return norm;
  } catch (err) {
    handleFirestoreError(err, OperationType.WRITE, path);
  }
}

export async function syncLocalWithCloudProgress(
  uid: string,
  localProgress: Record<string, unknown>,
  profileId = "main"
) {
  const cloud = await loadCloudPlayerProgress(uid, profileId);
  const baseLocal = localProgress || createDefaultProgress(uid);
  const merged = cloud ? mergeProgressSnapshots(baseLocal, cloud, uid) : normalizePlayerProgress(baseLocal, uid);
  await saveCloudPlayerProgress(uid, merged, profileId);
  return merged;
}
