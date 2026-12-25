import { useEffect, useEffectEvent, useState } from "react";
import type { Profile } from "./context";
import { Cloud } from "lucide-react";
import { toast } from "sonner";
import { z } from "zod";
import { colours, dateKey, initialiseWorkspace, isBlank, type Data } from "@/lib/organiser";

const text = z.string();
const day = z.union([z.iso.date(), z.literal("")]);
const time = z.iso.time({ precision: -1 }).optional();
const colour = z.enum(colours);
export const workspaceSchema = z.object({
  starter: z.enum(["added", "cleared"]).optional(),
  name: text, dark: z.boolean(),
  projects: z.array(z.object({ id: text, name: text, colour })),
  notes: z.array(z.object({ id: text, title: text, text, date: day, time, colour, projectId: text, summary: text, highlights: z.array(text).optional(),
    insights: z.array(z.object({ kind: z.enum(["Decision", "Priority", "Risk", "Open question"]), text, excerpt: text })).optional() })),
  tasks: z.array(z.object({
    id: text, title: text, projectId: text, owner: text, date: day, time, completed: day, completedTime: time, pinned: z.boolean(),
    description: text.optional(), noteId: text.optional(), excerpt: text.optional(), speaker: text.optional(), timestamp: text.optional(),
  })),
});
const snapshot = z.object({
  profiles: z.array(z.object({ id: z.string().regex(/^[a-f0-9]{32}$/), name: z.string().min(1).max(50) })).default([]),
  data: workspaceSchema.nullable(), revision: z.number().int().nonnegative() });
export const revisionKey = (profile: string) => "mira.backup.revision" + (profile && "." + profile);
type State =
  | { mode: "off" | "checking" }
  | { mode: "saving" | "saved" | "deleting"; revision: number; saved?: Data }
  | { mode: "conflict"; remote: Data; revision: number }
  | { mode: "error"; detail: string; temporary: boolean };

function backupError(error: unknown): Extract<State, { mode: "error" }> {
  const code = error instanceof Error ? error.message : "";
  const explanation: Record<string, string> = {
    large: "This workspace exceeds the 700 KB backup limit.",
    conflict: "The backup changed. Check the saved version before continuing.",
    route: "Mira couldn’t reach the backup service. Your changes stay in this browser.",
    denied: "Mira couldn’t access your backup. Keep this browser’s cookies and retry.",
    invalid: "Mira couldn’t verify the backup data. Your browser copy was kept.",
    unavailable: "Cloud backup is temporarily unavailable. Your changes stay in this browser.",
  };
  const detail = !navigator.onLine ? "You’re offline. Mira will check the backup when you reconnect."
    : explanation[code] || "Mira couldn’t connect to cloud backup. Your changes stay in this browser.";
  return { mode: "error", detail, temporary: ["route", "unavailable"].includes(code) || error instanceof TypeError };
}

async function backupRequest(profile: string, change?: { data: Data | null; revision: number }) {
  const headers = new Headers({ "Content-Type": "application/json" });
  if (profile) headers.set("x-mira-profile", profile);
  const response = await fetch("/api/workspace", change ? {
    method: "PUT", body: JSON.stringify(change), headers,
  } : { headers, cache: "no-store" });
  if (response.status === 409) throw new Error("conflict");
  if (response.status === 413) throw new Error("large");
  if (response.status === 404 || response.status === 405) throw new Error("route");
  if (response.status === 401 || response.status === 403) throw new Error("denied");
  if (response.status === 422) throw new Error("invalid");
  if (!response.ok) throw new Error("unavailable");
  try {
    return await response.json();
  } catch {
    throw new Error("invalid");
  }
}

function initial(data: Data, profile: string): State {
  const key = revisionKey(profile);
  try {
    const preference = localStorage.getItem(key);
    if (preference === "off") return { mode: "off" };
    if (profile || preference !== null || (isBlank(data) && !data.name)) {
      return { mode: "checking" };
    }
  } catch { /* Browser storage is unavailable. */ }
  return { mode: "off" };
}

export function useBackup(data: Data, restore: (data: Data, fromCloud: boolean) => void, storageError: boolean, profile: string, discover: (list: Profile[]) => void) {
  const key = revisionKey(profile);
  const [state, set] = useState<State>(() => storageError ? { mode: "off" } : initial(data, profile));
  const onRestore = useEffectEvent(restore);
  const onDiscover = useEffectEvent(discover);
  // Keep an in-flight write stable. Later edits are queued against its returned revision.
  const current = state.mode === "saving" && state.saved ? state.saved : data;
  const pending = state.mode === "saving" || state.mode === "deleting" || state.mode === "checking" || (state.mode === "saved" && state.saved !== current);

  useEffect(() => {
    if (state.mode === "saved" && state.saved === current) return;
    if (state.mode === "off" || state.mode === "error" || state.mode === "conflict") return;
    let active = true;
    let retryTimer: number | undefined;
    async function sync(retried = false) {
      try {
        if (state.mode === "checking") {
          if (localStorage.getItem(key) === null || location.hostname === "localhost" || location.hostname === "127.0.0.1") {
            const status = await fetch("/api/status", { cache: "no-store" });
            if (status.ok && !(await status.json()).firestore) {
              if (active) {
                const local = initialiseWorkspace(current, dateKey(new Date()));
                if (local !== current) onRestore(local, false);
                set({ mode: "off" });
              }
              return;
            }
          }
          const parsed = snapshot.safeParse(await backupRequest(profile));
          if (!parsed.success) throw new Error("invalid");
          const remote = parsed.data;
          if (!active) return;
          if (remote.profiles.length) onDiscover(remote.profiles);
          const blank = isBlank(current) && !current.starter && !current.name;
          if (remote.data && !blank && JSON.stringify(remote.data) !== JSON.stringify(workspaceSchema.parse(current))) {
            set({ mode: "conflict", remote: remote.data, revision: remote.revision });
            toast("Backup differs from this browser. Choose a copy in Settings.", { id: "cloud" });
          } else {
            // Always read the guest snapshot first. A deliberately cleared workspace
            // carries its marker in the same transaction as its empty collections.
            const source = remote.data && blank ? remote.data : current;
            const next = initialiseWorkspace(source, dateKey(new Date()));
            localStorage.setItem(key, String(remote.revision));
            if (next !== current) onRestore(next, source === remote.data && next === source);
            set({ mode: !remote.data || next !== source ? "saving" : "saved", revision: remote.revision, saved: next });
          }
        } else if (state.mode === "saved") {
          set({ mode: "saving", revision: state.revision, saved: current });
        } else if (state.mode === "saving" || state.mode === "deleting") {
          const removing = state.mode === "deleting";
          const result = await backupRequest(profile, { data: removing ? null : workspaceSchema.parse(current), revision: state.revision });
          if (!active) return;
          if (removing) {
            localStorage.setItem(key, "off");
            set({ mode: "off" });
          } else {
            localStorage.setItem(key, String(result.revision));
            set({ mode: "saved", revision: result.revision, saved: current });
          }
        }
      } catch (err) {
        if (!active) return;
        const failure = backupError(err);
        // Keep the same snapshot and revision for a transient failure. A successful
        // write with a lost response is idempotent on the server.
        if (failure.temporary && !retried && navigator.onLine && state.mode !== "deleting") {
          retryTimer = window.setTimeout(() => sync(true), 1200);
          return;
        }
        set(failure);
        toast.error(failure.detail, { id: "cloud" });
      }
    }
    const timer = window.setTimeout(sync, state.mode === "saved" ? 70 : 0);
    return () => { active = false; window.clearTimeout(timer); window.clearTimeout(retryTimer); };
  }, [state, current, key, profile]);

  useEffect(() => {
    if (state.mode !== "error" || !state.temporary) return;
    const retry = () => {
      if (navigator.onLine) {
        toast.dismiss("cloud");
        set({ mode: "checking" });
      }
    };
    window.addEventListener("online", retry);
    window.addEventListener("focus", retry);
    return () => {
      window.removeEventListener("online", retry);
      window.removeEventListener("focus", retry);
    };
  }, [state]);

  return {
    state, pending, storageError,
    connect: () => { toast.dismiss("cloud"); set({ mode: "checking" }); },
    remove: () => { if (state.mode === "saved") set({ mode: "deleting", revision: state.revision }); },
    resolve: (remote: boolean) => {
      if (state.mode !== "conflict") return;
      if (remote) {
        localStorage.setItem(key, String(state.revision));
        restore(state.remote, true);
        set({ mode: "saved", revision: state.revision, saved: state.remote });
      } else {
        set({ mode: "saving", revision: state.revision, saved: data });
      }
    },
  };
}

export function BackupSettings({ backup }: { backup: ReturnType<typeof useBackup> }) {
  const [confirm, setConfirm] = useState(false);
  const { state, pending, storageError } = backup;
  const [available, setAvailable] = useState(false);
  useEffect(() => {
    const request = new AbortController();
    fetch("/api/status", { signal: request.signal, cache: "no-store" })
      .then(response => response.ok ? response.json() : null)
      .then(status => setAvailable(status?.firestore === true))
      .catch(() => {});
    return () => request.abort();
  }, []);
  if (storageError) return <p className="notice">Browser storage couldn’t be opened. Changes will only last in this tab.</p>;
  if (state.mode === "off" && !available) return <p className="notice">This workspace is saved in this browser on this device. Clearing site data removes your notes and tasks.</p>;
  return <div className="notice backup-settings">
    <strong><Cloud size={17}/>Workspace sync</strong>
    <p aria-live="polite">{pending ? "Updating backup…" :
      state.mode === "error" ? state.detail :
      state.mode === "conflict" ? "A different backup exists. Choose which copy to keep. The other copy will be replaced." :
      state.mode === "saved" ? "This profile syncs to Firebase. Keep this browser’s cookies to access it." :
      "Saved in this browser. Enable sync to keep a separate encrypted copy of this profile in Firebase."}</p>
    {!pending && (state.mode === "saved"
      ? <button type="button" className="danger" onClick={() => confirm ? backup.remove() : setConfirm(true)}>
        {confirm ? "Confirm deletion of the cloud copy" : "Turn off and delete backup"}
      </button>
      : state.mode === "conflict" ? <>
        <button type="button" onClick={() => backup.resolve(true)}>Restore Firestore copy</button>
        <button type="button" onClick={() => backup.resolve(false)}>Keep browser copy</button>
      </> : <button type="button" onClick={backup.connect}>{state.mode === "error" ? "Retry backup" : "Enable backup"}</button>)}
  </div>;
}
