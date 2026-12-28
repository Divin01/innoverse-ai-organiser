import { useEffect, useEffectEvent, useRef, useState } from "react";
import { CloudCheck, CloudOff, CloudUpload } from "lucide-react";
import { toast } from "sonner";
import { dateKey, initialiseWorkspace, isBlank, recordId, type Data } from "@/lib/organiser";
import { changes, loadWorkspace, marks, merge, saveWorkspace, type Marks } from "@/lib/sync";
import type { Profile } from "./context";

/** Holds "off" once someone stopped saving, and otherwise what Firebase last confirmed. */
const savedKey = (profile: string) => "mira.backup.revision" + (profile && "." + profile);
export const isOff = (profile: string) => localStorage.getItem(savedKey(profile)) === "off";

function confirmed(profile: string): Marks {
  try {
    const found = JSON.parse(localStorage.getItem(savedKey(profile)) || "{}");
    return typeof found === "object" ? found : {};
  } catch { return {}; }
}

/** Whether this browser holds something of a profile that Firebase doesn't have yet. */
export const isBehind = ({ id, name }: Profile, data: Data) => !isOff(id) && !!changes(confirmed(id), { ...data, name });

type State =
  // Nothing goes to Firebase, because someone stopped it or this server has none.
  | { mode: "off"; available: boolean }
  | { mode: "checking"; tries: number }
  // The content stays as it is until Firebase answers. Later edits wait for the next save.
  | { mode: "saving"; revision: number; data: Data; save: string; tries: number }
  | { mode: "saved"; revision: number; data: Data }
  | { mode: "deleting"; revision: number; save: string }
  | { mode: "conflict"; revision: number; data: Data }
  | { mode: "error"; detail: string; temporary: boolean };

const reasons: Record<string, string> = {
  large: "One of your notes is too large to save in Firebase. It stays in this browser.",
  denied: "Mira couldn’t open your saved work. Keep this browser’s cookies and try again.",
  outdated: "This page is out of date. Reload it to keep saving.",
  conflict: "Another tab keeps changing this profile. Close it and try again.",
};

function explain(cause: unknown): Extract<State, { mode: "error" }> {
  const code = cause instanceof Error ? cause.message : "";
  return { mode: "error", temporary: !["large", "denied", "outdated"].includes(code),
    detail: !navigator.onLine ? "You’re offline. Your changes are safe in this browser and will be saved when you reconnect."
      : reasons[code] ?? "Mira can’t reach Firebase right now. Your changes are safe in this browser and will be saved as soon as it answers." };
}

/** Firebase holds the profile. The browser keeps a copy so that work goes on without a connection.
 *  Leave out `discover` for a profile that isn't open. Its problems wait until someone opens it. */
export function useBackup(data: Data, restore: (data: Data, opened: boolean) => void, storageError: boolean, { id, name }: Profile, discover?: (list: Profile[]) => void) {
  const [state, set] = useState<State>(() => storageError || isOff(id) ? { mode: "off", available: !storageError } : { mode: "checking", tries: 0 });
  const [known, setKnown] = useState<Marks>(() => confirmed(id));
  const [guest, setGuest] = useState("");
  const told = useRef(false);
  // The examples that someone new got while Firebase didn't answer. Untouched, they make way for saved work.
  const filler = useRef<Data | null>(null);
  const background = !discover;
  const onRestore = useEffectEvent(restore);
  const onDiscover = useEffectEvent((list: Profile[]) => discover?.(list));
  const tell = useEffectEvent((text: string) => { if (discover) toast.error(text, { id: "cloud" }); });
  const current = state.mode === "saving" ? state.data : data;
  const pending = ["checking", "saving", "deleting"].includes(state.mode) || (state.mode === "saved" && state.data !== data);

  // Written together with the workspace itself, so the two always belong to the same tab.
  useEffect(() => {
    if (storageError || isOff(id)) return;
    try { localStorage.setItem(savedKey(id), JSON.stringify(known)); } catch { /* The workspace reports a full browser. */ }
  }, [data, known, id, storageError]);

  useEffect(() => {
    if (state.mode === "off" || state.mode === "error" || state.mode === "conflict" || (state.mode === "saved" && state.data === current)) return;
    let active = true;
    let again: number | undefined;

    async function check(tries: number) {
      if (isOff(id)) return set({ mode: "off", available: true });
      const found = await loadWorkspace(id, background);
      if (!active) return;
      const today = dateKey(new Date());
      if (!found.enabled) {
        const local = initialiseWorkspace(current, today);
        if (local !== current) onRestore(local, false);
        return set({ mode: "off", available: false });
      }
      setGuest(found.guest);
      if (found.profiles.length) onDiscover(found.profiles);
      const mine = { ...current, name }, theirs = found.data;
      // This browser has nothing of its own yet, so whatever was saved comes back.
      const opened = !!theirs && (current === filler.current || (isBlank(current) && !current.starter));
      const merged = !theirs ? mine : opened ? theirs : merge(known, mine, theirs);
      if (!merged) {
        tell("An item was changed in two places. Choose a version in Settings.");
        return set({ mode: "conflict", revision: found.revision, data: theirs! });
      }
      const next = initialiseWorkspace(merged, today);
      const same = !changes(marks(mine), next);
      if (!same) onRestore(next, opened);
      setKnown(theirs && found.revision ? marks(theirs) : {});
      set({ mode: "saving", revision: found.revision, data: same ? current : next, save: recordId(), tries });
    }

    async function step(retried = false) {
      try {
        if (state.mode === "checking") await check(state.tries);
        else if (state.mode === "saved") set({ mode: "saving", revision: state.revision, data: current, save: recordId(), tries: 0 });
        else if (state.mode === "saving") {
          const part = changes(known, { ...state.data, name });
          if (!part) {
            told.current = false;
            return set({ mode: "saved", revision: state.revision, data: state.data });
          }
          const revision = await saveWorkspace(id, { revision: state.revision, save: state.save, data: part.data }, background);
          if (!active) return;
          // Back to the start of this step, in case a large workspace has more to send.
          setKnown(part.known);
          set({ ...state, revision, save: recordId() });
        } else if (state.mode === "deleting") {
          await saveWorkspace(id, { revision: state.revision, save: state.save, data: null });
          if (!active) return;
          localStorage.setItem(savedKey(id), "off");
          setKnown({});
          set({ mode: "off", available: true });
        }
      } catch (cause) {
        if (!active) return;
        const stale = cause instanceof Error && cause.message === "conflict";
        if (stale && state.mode === "deleting") tell("Another tab just changed this profile. Try again to delete it.");
        // Another tab saved first. Read its version and bring both together.
        if (stale && (state.mode === "deleting" || (state.mode === "saving" && state.tries < 3))) {
          return set({ mode: "checking", tries: state.mode === "saving" ? state.tries + 1 : 0 });
        }
        // Nobody should start in an empty workspace because of this. The next attempt follows at once.
        const local = id || background ? current : initialiseWorkspace(current, dateKey(new Date()));
        if (local !== current) {
          filler.current = local;
          return onRestore(local, false);
        }
        const failure = explain(cause);
        // The same save can go out twice. Firebase recognises it if only the answer was lost.
        if (failure.temporary && !retried && navigator.onLine && state.mode !== "deleting") {
          again = window.setTimeout(() => step(true), 1200);
          return;
        }
        set(failure);
        if (!told.current) tell(failure.detail);
        told.current = true;
      }
    }
    const timer = window.setTimeout(step, state.mode === "saved" ? 70 : 0);
    return () => { active = false; window.clearTimeout(timer); window.clearTimeout(again); };
  }, [state, current, known, id, name, background]);

  useEffect(() => {
    if (state.mode !== "error" || !state.temporary) return;
    const retry = () => {
      if (!navigator.onLine) return;
      toast.dismiss("cloud");
      set({ mode: "checking", tries: 0 });
    };
    const timer = window.setInterval(retry, 30000);
    window.addEventListener("online", retry);
    window.addEventListener("focus", retry);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("online", retry);
      window.removeEventListener("focus", retry);
    };
  }, [state]);

  return {
    state, pending, storageError, guest,
    /** Whether conversations with Mira are kept as well. */
    chats: !!guest && state.mode !== "off" && state.mode !== "deleting",
    connect: () => {
      toast.dismiss("cloud");
      if (isOff(id)) localStorage.removeItem(savedKey(id));
      set({ mode: "checking", tries: 0 });
    },
    remove: () => { if (state.mode === "saved") set({ mode: "deleting", revision: state.revision, save: recordId() }); },
    resolve: (remote: boolean) => {
      if (state.mode !== "conflict") return;
      setKnown(state.revision ? marks(state.data) : {});
      if (remote) restore(state.data, true);
      set({ mode: "saving", revision: state.revision, data: remote ? state.data : data, save: recordId(), tries: 0 });
    },
  };
}
export type Backup = ReturnType<typeof useBackup>;

/** One or two words for the top of the page. */
export function saveStatus({ state, pending, storageError }: Backup) {
  if (storageError) return "Not saved";
  if (state.mode === "off") return "This browser only";
  if (state.mode === "conflict") return "Choose a version";
  if (state.mode === "error") return "Not saved yet";
  if (state.mode === "deleting") return "Deleting";
  return state.mode === "checking" ? "Connecting" : pending ? "Saving" : "Saved";
}

const count = (n: number, word: string) => n + " " + word + (n === 1 ? "" : "s");

export function BackupSettings({ backup, data }: { backup: Backup; data: Data }) {
  const [confirm, setConfirm] = useState(false);
  const { state, pending, storageError, guest } = backup;
  if (storageError) return <p className="notice">Browser storage couldn’t be opened. Changes will only last in this tab.</p>;
  if (state.mode === "off") return <div className="notice backup-settings">
    <strong><CloudOff size={17}/>Saved in this browser only</strong>
    <p>{state.available ? "Clearing site data removes your work. Save it in Firebase to keep this profile and its chats with Mira."
      : "This copy of Mira isn’t connected to Firebase. Clearing site data removes your notes and tasks."}</p>
    {state.available && <button type="button" onClick={backup.connect}>Save in Firebase</button>}
  </div>;
  if (state.mode === "conflict") return <div className="notice backup-settings">
    <strong><CloudOff size={17}/>Two versions of this profile</strong>
    <p>The same item was changed here and in Firebase. Choose the version to keep. It replaces the other one.</p>
    <button type="button" onClick={() => backup.resolve(true)}>Use the version in Firebase</button>
    <button type="button" onClick={() => backup.resolve(false)}>Keep the version in this browser</button>
  </div>;
  if (state.mode === "error") return <div className="notice backup-settings">
    <strong><CloudOff size={17}/>Not saved in Firebase yet</strong>
    <p role="status">{state.detail}</p>
    <button type="button" onClick={backup.connect}>Try again</button>
  </div>;
  return <div className="notice backup-settings">
    <strong aria-live="polite">{pending ? <CloudUpload size={17}/> : <CloudCheck size={17}/>}{pending ? saveStatus(backup) + "…" : "Saved in Firebase"}</strong>
    <p>{count(data.projects.length, "project")}, {count(data.notes.length, "note")} and {count(data.tasks.length, "task")}, saved as you work, together with your chats with Mira. Only this browser can open them here, so clearing its site data loses access. The owner of this site can read what is saved.</p>
    {guest && <p className="workspace-id">Workspace ID <code>{guest}</code></p>}
    {confirm ? <>
      <p>Delete this profile and its chats from Firebase and stop saving? What you see stays in this browser.</p>
      <div className="confirm-row">
        <button type="button" onClick={() => setConfirm(false)}>Cancel</button>
        <button type="button" className="danger" disabled={pending} onClick={() => { setConfirm(false); backup.remove(); }}>Delete from Firebase</button>
      </div>
    </> : <button type="button" className="danger" disabled={pending} onClick={() => setConfirm(true)}>Stop saving in Firebase</button>}
  </div>;
}
