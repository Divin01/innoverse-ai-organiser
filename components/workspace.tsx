"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { MotionConfig } from "motion/react";
import { Toaster, toast } from "sonner";
import { colours, dateKey, timeKey, initialiseWorkspace, isBlank, newTask, recordId, type Data, type Editor, type Project, type Screen, type Task } from "@/lib/organiser";
import { AgentScreen } from "./agent";
import { LoadingWorkspace } from "./loading";
import { Sidebar, MobileNav } from "./navigation";
import { WorkspaceDialog } from "./dialogs";
import { Content } from "./content";
import { Context, type NoteReference } from "./context";
import { useBackup, workspaceSchema } from "./backup";

const key = "mira.workspace.v1";
const subscribe = () => () => {};
const client = () => true;
const server = () => false;
function readData() {
  const empty: Data = { name: "", dark: false, tasks: [], projects: [], notes: [] };
  try {
    const raw = localStorage.getItem(key);
    const data = raw ? workspaceSchema.parse(JSON.parse(raw)) : empty;
    const offline = localStorage.getItem("mira.backup.revision") === "off" || (data.name && !localStorage.getItem("mira.backup.revision"));
    return { data: offline ? initialiseWorkspace(data, dateKey(new Date())) : data, error: false };
  } catch {
    return { data: empty, error: true };
  }
}

function CurrentWorkspace() {
  const [start] = useState(readData);
  const [data, setData] = useState(start.data);
  const [compact, setCompact] = useState(false);
  const [editor, open] = useState<Editor | null>(null);
  const backup = useBackup(data, (restored, fromCloud) => {
    setData(restored);
    open(null);
    if (fromCloud) toast.success("Workspace restored");
  }, start.error);
  const [now, setNow] = useState(() => new Date());
  const today = dateKey(now);
  const [screen, setScreen] = useState<Screen>("Home");
  const [projectId, setProjectId] = useState("");
  const [draft, setDraft] = useState("");
  const [reference, setAnchor] = useState<NoteReference>();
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

  useEffect(() => {
    document.documentElement.dataset.theme = data.dark ? "dark" : "light";
    try {
      if (start.error) throw new Error();
      localStorage.setItem(key, JSON.stringify(data));
    } catch {
      toast.error("Browser storage unavailable. Changes will only last in this tab.", { id: "storage", duration: Infinity });
    }
  }, [data, start.error]);

  const navigate = useCallback((next: Screen, id = "") => {
    setScreen(next);
    setProjectId(id);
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
  if (backup.state.mode === "checking" && isBlank(data) && !data.starter) return <LoadingWorkspace/>;

  return <Context.Provider value={{
    data, update: setData, today, clock, screen, project, open, navigate, editProject, deleteTask,
    editTask: task => open({ kind: "task", task }), createTask, viewNote: note => open({ kind: "note", note }),
    draft, setDraft, reference, setAnchor, compact, setCompact, backup,
  }}>
    <MotionConfig reducedMotion="user">
      <div className={"shell" + (compact ? " compact" : "")}>
        <Sidebar/>
        <main>
          <div className="workspace-page" hidden={editor?.kind === "organise"}>
            <Content key={screen + projectId} hour={now.getHours()}/>
          </div>
          {editor?.kind === "organise" && <AgentScreen request={editor}/>}
        </main>
        <MobileNav/>
      </div>
      {editor && editor.kind !== "organise" && <WorkspaceDialog key={editor.kind} editor={editor}/>}
      <Toaster position="bottom-center" theme={data.dark ? "dark" : "light"} closeButton offset={28} mobileOffset={{ bottom: 90 }} />
    </MotionConfig>
  </Context.Provider>;
}

export default function Workspace() {
  const mounted = useSyncExternalStore(subscribe, client, server);
  return mounted ? <CurrentWorkspace/> : <LoadingWorkspace/>;
}
