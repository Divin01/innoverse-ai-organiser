"use client";

import { memo, useCallback, useEffect, useLayoutEffect, useState, useSyncExternalStore } from "react";
import { MotionConfig } from "motion/react";
import { Toaster, toast } from "sonner";
import { addExamples, clearWorkspace, colours, dateKey, timeKey, initialiseWorkspace, isBlank, newTask, plainView, recordId, type Data, type Editor, type Project, type Screen, type Task, type View } from "@/lib/organiser";
import { AgentScreen } from "./agent";
import { Assistant } from "./assistant";
import { Opening } from "./loading";
import { Sidebar, MobileNav } from "./navigation";
import { WorkspaceDialog } from "./dialogs";
import { Content } from "./content";
import { Context, type NoteBox, type NoteReference, type Profile, type Profiles } from "./context";
import type { Review } from "@/lib/analysis";
import { isExample } from "@/lib/samples";
import { workspaceSchema } from "@/lib/sync";
import { deviceDark, isDark, switchTheme, themeKey, type Theme } from "@/lib/theme";
import { isBehind, isOff, useBackup } from "./backup";

const workspaceKey = (id: string) => "mira.workspace.v1" + (id && "." + id);
const directory = "mira.profiles.v1";
/** Shortest time of the opening screen in milliseconds. */
const openingTime = 3000;
const emptyBox: NoteBox = { draft: "", attachment: "" };
const subscribe = () => () => {};
const client = () => true;
const server = () => false;
function watchDevice(update: () => void) {
  const device = window.matchMedia(deviceDark);
  device.addEventListener("change", update);
  return () => device.removeEventListener("change", update);
}
const deviceIsDark = () => window.matchMedia(deviceDark).matches;
function readData(id: string) {
  const key = workspaceKey(id);
  const empty: Data = { name: "", theme: "auto", tasks: [], projects: [], notes: [] };
  try {
    const raw = localStorage.getItem(key);
    const data = raw ? workspaceSchema.parse(JSON.parse(raw)) : empty;
    // With saving turned on, the saved workspace is loaded before examples are added.
    return { data: isOff(id) ? initialiseWorkspace(data, dateKey(new Date())) : data, error: false };
  } catch {
    return { data: empty, error: true };
  }
}

/** Save a profile that isn't open but has unsaved changes. */
function Unsaved({ profile, done }: { profile: Profile; done: () => void }) {
  const [start] = useState(() => readData(profile.id));
  const [data, setData] = useState(start.data);
  const { state, pending } = useBackup(data, restored => {
    setData(restored);
    localStorage.setItem(workspaceKey(profile.id), JSON.stringify(restored));
  }, start.error, profile);
  const finished = !pending && !(state.mode === "error" && state.temporary);
  useEffect(() => { if (finished) done(); }, [finished, done]);
  return null;
}

/** Save the unsaved changes of other profiles, one after the other. */
function OtherProfiles({ profiles }: { profiles: Profile[] }) {
  const [left, setLeft] = useState(() => profiles.filter(p => isBehind(p, readData(p.id).data)));
  return left[0] ? <Unsaved key={left[0].id} profile={left[0]} done={() => setLeft(left.slice(1))}/> : null;
}

function CurrentWorkspace({ profiles, onWaiting }: { profiles: Profiles; onWaiting: (waiting: boolean) => void }) {
  const id = profiles.current.id;
  const key = workspaceKey(id);
  const [start] = useState(() => readData(id));
  const [data, setData] = useState(start.data);
  const [compact, setCompact] = useState(false);
  const [editor, open] = useState<Editor | null>(null);
  const backup = useBackup(data, (restored, opened) => {
    setData(restored);
    // Changes from another tab must not close an open form.
    if (!opened) return;
    open(null);
    toast.success("Workspace restored");
  }, start.error, profiles.current, profiles.discover);
  const [now, setNow] = useState(() => new Date());
  const today = dateKey(now);
  const device = useSyncExternalStore(watchDevice, deviceIsDark, server);
  const dark = isDark(data.theme, now.getHours(), device);
  const [{ screen, projectId, view }, setPlace] = useState<{ screen: Screen; projectId: string; view: View }>({ screen: "Home", projectId: "", view: plainView });
  const [box, setBox] = useState(emptyBox);
  const { draft, attachment, reference } = box;
  const attach = (attachment: string) => setBox(box => ({ ...box, attachment }));
  const setDraft = (draft: string) => setBox(box => ({ ...box, draft, attachment: draft && box.attachment }));
  const setAnchor = (reference?: NoteReference) => setBox(box => ({ ...box, reference }));
  function replaceDraft(next: NoteBox) {
    setBox(next);
    // Offer Undo only if the replaced text was written by the user.
    if (!draft.trim() || isExample(draft) || draft.trim() === next.draft) return;
    toast("Your note was replaced", { action: { label: "Undo", onClick: () => setBox(box) } });
  }
  // The review contains the note, so the composer is cleared. Text of another note is kept.
  const showReview = useCallback((review: Review) => {
    setBox(box => ["", review.note.text].includes(box.draft.trim()) ? emptyBox : box);
    open(review);
  }, []);
  const discard = useCallback((review: Review) => {
    open(null);
    toast("Draft discarded", { duration: 10000, action: { label: "Undo", onClick: () => showReview(review) } });
  }, [showReview]);
  const clock = timeKey(now);
  const project = data.projects.find(p => p.id === projectId);

  useEffect(() => {
    let timer: number;
    function refresh() {
      window.clearTimeout(timer);
      const current = new Date();
      setNow(current);
      timer = window.setTimeout(refresh, 60000 - current.getTime() % 60000);
    }
    timer = window.setTimeout(refresh, 60000 - Date.now() % 60000);
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, []);

  useEffect(() => { document.documentElement.dataset.theme = dark ? "dark" : "light"; }, [dark]);

  useEffect(() => {
    try {
      if (start.error) throw new Error();
      localStorage.setItem(themeKey, data.theme);
      localStorage.setItem(key, JSON.stringify(data));
    } catch {
      toast.error("Browser storage unavailable. Changes will only last in this tab.", { id: "storage", duration: Infinity });
    }
  }, [data, start.error, key]);

  // A new page starts with the default filters. The current page keeps its filters.
  const navigate = useCallback((next: Screen, id = "", change?: Partial<View>) => {
    setPlace(place => ({ screen: next, projectId: id,
      view: { ...(place.screen === next && place.projectId === id ? place.view : plainView), ...change } }));
    open(null);
  }, []);
  const createTask = useCallback((date?: string) => {
    open({ kind: "task", task: newTask(projectId, date ?? today) });
  }, [projectId, today]);

  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (e.defaultPrevented || editor) return;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        open({ kind: "search" });
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey || (e.target instanceof HTMLElement && e.target.closest("input,textarea,select,[contenteditable],[role=menu]"))) return;
      if (e.key === "n") { e.preventDefault(); open({ kind: "compose" }); }
      if (e.key === "t") { e.preventDefault(); createTask(); }
      if (e.key === "?") open({ kind: "help" });
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, [editor, createTask]);

  function editProject(item?: Project) {
    open({ kind: "project", project: item || { id: recordId(), name: "", colour: colours[data.projects.length % colours.length] } });
  }
  function deleteTask(task: Task) {
    setData(d => ({ ...d, tasks: d.tasks.filter(t => t.id !== task.id) }));
    toast("Task deleted", { action: { label: "Undo", onClick: () => setData(d => ({ ...d, tasks: [task, ...d.tasks] })) } });
  }
  function clear() {
    toast.dismiss();
    setData(clearWorkspace);
    setBox(emptyBox);
    navigate("Home");
    toast.success("Workspace cleared");
  }
  function addStarter() {
    const blank = isBlank(data);
    setData(d => blank ? initialiseWorkspace({ ...d, starter: undefined }, today) : addExamples(d, today));
    navigate("Home");
    toast.success(blank ? "Example workspace restored" : "Added example projects, notes and tasks");
  }
  function toggleTheme() {
    setData(d => ({ ...d, theme: switchTheme(d.theme, now.getHours(), device) }));
  }
  // The opening screen stays until the saved workspace has arrived.
  const waiting = backup.state.mode === "checking" && isBlank(data) && !data.starter;
  useLayoutEffect(() => onWaiting(waiting), [waiting, onWaiting]);
  if (waiting) return null;

  return <Context.Provider value={{
    data, update: setData, dark, toggleTheme, today, clock, screen, project, view, editor, open, navigate, editProject, deleteTask, clear, addStarter,
    editTask: (task, editing) => open({ kind: "task", task, editing }), createTask, viewNote: note => open({ kind: "note", note }),
    profiles, attachment, attach, draft, setDraft, replaceDraft, showReview, discard, reference, setAnchor, compact, setCompact, backup,
  }}>
    <MotionConfig reducedMotion="user">
      <div className={"shell" + (compact ? " compact" : "")}>
        <Sidebar/>
        <main>
          <div className="workspace-page" hidden={editor?.kind === "organise"}>
            <Content key={screen + projectId} hour={now.getHours()}/>
            <Assistant/>
          </div>
          {editor?.kind === "organise" && <AgentScreen request={editor}/>}
        </main>
        <MobileNav/>
      </div>
      {backup.guest && <OtherProfiles profiles={profiles.list.filter(p => p.id !== id)}/>}
      {editor && editor.kind !== "organise" && <WorkspaceDialog key={editor.kind} editor={editor}/>}
      <Toaster position="bottom-center" theme={dark ? "dark" : "light"} closeButton offset={28} mobileOffset={{ bottom: 90 }} />
    </MotionConfig>
  </Context.Provider>;
}

function readDirectory() {
  const empty = { active: "", others: [] as Profile[] };
  try {
    const stored = JSON.parse(localStorage.getItem(directory) || "null");
    if (!Array.isArray(stored?.others)) return empty;
    const others: Profile[] = stored.others.filter((p: Profile) => /^[a-f0-9]{32}$/.test(p?.id) && typeof p.name === "string");
    return { active: others.find(p => p.id === stored.active)?.id || "", others };
  } catch { return empty; }
}

function ProfileWorkspace({ onWaiting }: { onWaiting: (waiting: boolean) => void }) {
  const [state, set] = useState(readDirectory);
  const [primary] = useState(() => ({ id: "", name: readData("").data.name || "Divin Daniel" }));
  const list = [primary, ...state.others];
  const current = list.find(p => p.id === state.active) || primary;

  function remember(active: string, others: Profile[]) {
    const value = { active, others };
    localStorage.setItem(directory, JSON.stringify(value));
    set(value);
  }

  function discover(found: Profile[]) {
    const additions = found.filter(p => !list.some(item => item.id === p.id));
    if (additions.length) remember(current.id, [...state.others, ...additions]);
  }

  function switchTo(id: string) {
    if (current.id === id || !list.some(p => p.id === id)) return;
    const local = readDirectory();
    remember(id, [...state.others, ...local.others.filter(p => !list.some(item => item.id === p.id))]);
    toast.dismiss();
  }

  function create(name: string, theme: Theme) {
    const id = recordId().replaceAll("-", "");
    try {
      const fresh: Data = { starter: "cleared", name, theme, notes: [], tasks: [], projects: [] };
      localStorage.setItem(workspaceKey(id), JSON.stringify(fresh));
      const others = readDirectory().others;
      remember(id, [...others, { id, name }]);
      toast.dismiss();
    } catch { toast.error("This browser couldn’t save the profile. Free up some space and try again."); }
  }

  return <CurrentWorkspace key={current.id} profiles={{ current, list, create, switchTo, discover }} onWaiting={onWaiting}/>;
}

// The end of the opening screen must not draw the whole app again.
const App = memo(ProfileWorkspace);

export default function Workspace() {
  const mounted = useSyncExternalStore(subscribe, client, server);
  const [waiting, setWaiting] = useState(true);
  const [early, setEarly] = useState(true);
  const opening = waiting || early;
  useEffect(() => {
    // Counted from the start of the page load, so a slow connection doesn't wait longer.
    const timer = window.setTimeout(() => setEarly(false), Math.max(0, openingTime - performance.now()));
    return () => window.clearTimeout(timer);
  }, []);
  useEffect(() => {
    if (!opening) return;
    // Shortcuts must not open anything behind the opening screen.
    const hold = (e: KeyboardEvent) => e.stopPropagation();
    window.addEventListener("keydown", hold, true);
    return () => window.removeEventListener("keydown", hold, true);
  }, [opening]);
  return <>
    <div className="app" inert={opening}>{mounted && <App onWaiting={setWaiting}/>}</div>
    <Opening waiting={opening}/>
  </>;
}
