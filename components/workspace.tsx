"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { MotionConfig } from "motion/react";
import { Toaster, toast } from "sonner";
import { colours, dateKey, newTask, recordId, type Data, type Editor, type Project, type Screen, type Task } from "@/lib/organiser";
import { exampleData } from "@/lib/example-data";
import { Sidebar, MobileNav } from "./navigation";
import { WorkspaceDialog } from "./dialogs";
import { Content } from "./content";
import { Context } from "./context";
import { useBackup, workspaceSchema } from "./backup";

const key = "mira.workspace.v1";
const subscribe = () => () => {};
const client = () => true;
const server = () => false;
function readData() {
  const day = dateKey(new Date());
  try {
    const raw = localStorage.getItem(key);
    const data: Data = raw ? workspaceSchema.parse(JSON.parse(raw)) : exampleData(day);
    return { data, error: false };
  } catch {
    return { data: exampleData(day), error: true };
  }
}

function CurrentWorkspace() {
  const [start] = useState(readData);
  const [data, setData] = useState(start.data);
  const [compact, setCompact] = useState(false);
  const [editor, open] = useState<Editor | null>(null);
  const backup = useBackup(data, restored => {
    setData(restored);
    open(null);
    toast.success("Workspace restored");
  }, start.error);
  const [now, setNow] = useState(() => new Date());
  const today = dateKey(now);
  const [screen, setScreen] = useState<Screen>("Home");
  const [projectId, setProjectId] = useState("");
  const [draft, setDraft] = useState("");
  const [noteDate, setAnchor] = useState("");
  const anchor = noteDate || today;
  const project = data.projects.find(p => p.id === projectId);

  useEffect(() => {
    function refresh() { setNow(new Date()); }
    const timer = window.setInterval(refresh, 60000);
    window.addEventListener("focus", refresh);
    return () => { clearInterval(timer); window.removeEventListener("focus", refresh); };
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
  return <Context.Provider value={{
    data, update: setData, today, screen, project, open, navigate, editProject, deleteTask,
    editTask: task => open({ kind: "task", task }), createTask, viewNote: note => open({ kind: "note", note }),
    draft, setDraft, anchor, setAnchor, compact, setCompact, backup,
  }}>
    <MotionConfig reducedMotion="user">
      <div className={"shell" + (compact ? " compact" : "")}>
        <Sidebar/>
        <main><Content key={screen + projectId} hour={now.getHours()}/></main>
        <MobileNav/>
      </div>
      {editor && <WorkspaceDialog key={editor.kind} editor={editor}/>}
      <Toaster position="bottom-center" theme={data.dark ? "dark" : "light"} closeButton offset={28} mobileOffset={{ bottom: 90 }} />
    </MotionConfig>
  </Context.Provider>;
}

export default function Workspace() {
  const mounted = useSyncExternalStore(subscribe, client, server);
  return mounted ? <CurrentWorkspace/> : <div role="status" className="loading">Opening Mira…</div>;
}
