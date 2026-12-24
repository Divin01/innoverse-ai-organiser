import { useEffect, useState } from "react";
import { Cloud } from "lucide-react";
import { toast } from "sonner";
import { z } from "zod";
import { colours, type Data } from "@/lib/organiser";

const text = z.string();
const day = z.union([z.iso.date(), z.literal("")]);
const colour = z.enum(colours);
export const workspaceSchema = z.object({
  name: text, dark: z.boolean(),
  projects: z.array(z.object({ id: text, name: text, colour })),
  notes: z.array(z.object({ id: text, title: text, text, date: day, colour, projectId: text, summary: text })),
  tasks: z.array(z.object({
    id: text, title: text, projectId: text, owner: text, date: day, completed: day, pinned: z.boolean(),
    noteId: text.optional(), excerpt: text.optional(),
  })),
});
const snapshot = z.object({ data: workspaceSchema.nullable(), revision: z.number().int().nonnegative() });
const key = "mira.backup.revision";
type State =
  | { mode: "off" | "checking" }
  | { mode: "saving" | "saved" | "deleting"; revision: number; saved?: Data }
  | { mode: "conflict"; remote: Data; revision: number }
  | { mode: "error"; detail: string };

async function backupRequest(change?: { data: Data | null; revision: number }) {
  const response = await fetch("/api/workspace", change ? {
    method: "PUT", body: JSON.stringify(change), headers: { "Content-Type": "application/json" },
  } : { cache: "no-store" });
  if (response.status === 409) throw new Error("conflict");
  if (response.status === 413) throw new Error("large");
  if (!response.ok) throw new Error("unavailable");
  return response.json();
}

function initial(): State {
  try {
    if (localStorage.getItem(key) !== null) return { mode: "checking" };
  } catch { /* Browser storage is unavailable. */ }
  return { mode: "off" };
}

export function useBackup(data: Data, restore: (data: Data) => void, storageError: boolean) {
  const [state, set] = useState<State>(() => storageError ? { mode: "off" } : initial());
  // Keep an in-flight write stable. Later edits are queued against its returned revision.
  const current = state.mode === "saving" && state.saved ? state.saved : data;
  const pending = state.mode === "saving" || state.mode === "deleting" || state.mode === "checking";

  useEffect(() => {
    if (state.mode === "saved" && state.saved === current) return;
    if (state.mode === "off" || state.mode === "error" || state.mode === "conflict") return;
    let active = true;
    async function sync() {
      try {
        if (state.mode === "checking") {
          const remote = snapshot.parse(await backupRequest());
          if (!active) return;
          if (remote.data && JSON.stringify(remote.data) !== JSON.stringify(workspaceSchema.parse(current))) {
            set({ mode: "conflict", remote: remote.data, revision: remote.revision });
            toast("Backup differs from this browser. Choose a copy in Settings.", { id: "cloud" });
          } else {
            if (remote.data) localStorage.setItem(key, String(remote.revision));
            set({ mode: remote.data ? "saved" : "saving", revision: remote.revision, saved: current });
          }
        } else if (state.mode === "saved") {
          set({ mode: "saving", revision: state.revision, saved: current });
        } else if (state.mode === "saving" || state.mode === "deleting") {
          const removing = state.mode === "deleting";
          const result = await backupRequest({ data: removing ? null : workspaceSchema.parse(current), revision: state.revision });
          if (!active) return;
          if (removing) {
            localStorage.removeItem(key);
            set({ mode: "off" });
          } else {
            localStorage.setItem(key, String(result.revision));
            set({ mode: "saved", revision: result.revision, saved: current });
          }
        }
      } catch (err) {
        if (!active) return;
        const code = err instanceof Error ? err.message : "";
        const detail = code === "large" ? "This workspace exceeds the 700 KB backup limit."
          : code === "conflict" ? "Another tab changed the backup. Check the saved version before continuing."
          : "Firestore is unavailable. Your changes stay in this browser.";
        set({ mode: "error", detail });
        toast.error(detail, { id: "cloud" });
      }
    }
    const timer = window.setTimeout(sync, state.mode === "saved" ? 350 : 0);
    return () => { active = false; window.clearTimeout(timer); };
  }, [state, current]);

  return {
    state, pending, storageError,
    connect: () => set({ mode: "checking" }),
    remove: () => { if (state.mode === "saved") set({ mode: "deleting", revision: state.revision }); },
    resolve: (remote: boolean) => {
      if (state.mode !== "conflict") return;
      if (remote) {
        localStorage.setItem(key, String(state.revision));
        restore(state.remote);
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
    <strong><Cloud size={17}/>Firestore backup</strong>
    <p aria-live="polite">{pending ? "Updating backup…" :
      state.mode === "error" ? state.detail :
      state.mode === "conflict" ? "A different backup exists. Choose which copy to keep. The other copy will be replaced." :
      state.mode === "saved" ? "Automatic backup is on. Keep this browser’s cookies to access the encrypted copy." :
      "Saved in this browser. Optionally back up the entire workspace to Firestore. Access depends on this browser’s cookies."}</p>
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
