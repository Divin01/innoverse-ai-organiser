import * as Dialog from "@radix-ui/react-dialog";
import { Bell, CheckCircle2, ChevronRight, FileText, Folder, Search, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { relative, type Editor } from "@/lib/organiser";
import { useWorkspace } from "./context";
import { Composer } from "./composer";
import { AgentScreen } from "./agent";
import { BackupSettings } from "./backup";
import { NoteEditor, ProjectEditor, TaskEditor } from "./editors";
import { Sidebar } from "./navigation";
import { Empty, IconButton } from "./ui";

function SearchBox() {
  const { data, viewNote, editTask, navigate } = useWorkspace();
  const [value, set] = useState("");
  const query = value.trim().toLowerCase();
  const results = [
    ...data.notes.map(n => ({ type: "Note", label: n.title, text: n.text + " " + n.summary, icon: FileText, run: () => viewNote(n) })),
    ...data.tasks.map(t => ({ type: "Task", label: t.title, text: t.owner, icon: CheckCircle2, run: () => editTask(t) })),
    ...data.projects.map(p => ({ type: "Project", label: p.name, text: "", icon: Folder, run: () => navigate("Project", p.id) })),
  ].filter(item => (item.label + " " + item.text).toLowerCase().includes(query));
  return <>
    <div className="search-field"><Search size={18}/><input autoFocus aria-label="Search workspace" placeholder="Search notes, tasks and projects…" value={value}
      onKeyDown={e => { if (e.key === "Enter") results[0]?.run(); }} onChange={e => set(e.target.value)}/></div>
    <div className="result-list">
      {results.map(({ label, type, icon: Icon, run }, i) => <button key={i} onClick={run}>
        <Icon size={18}/><span>{label}</span><small>{type}</small>
      </button>)}
      {!results.length && <p className="subtle">No matches found. Try a different word.</p>}
    </div>
  </>;
}

function Settings() {
  const { data, update, open, backup } = useWorkspace();
  const [name, setName] = useState(data.name);
  const [dark, setDark] = useState(data.dark);
  const [remove, setRemove] = useState(false);
  const hasExamples = data.notes.some(n => ["sync", "sprint", "week"].includes(n.id)) || data.tasks.some(t => t.id.length === 1);
  return <form className="form" onSubmit={e => {
    e.preventDefault();
    update(d => ({ ...d, name: name.trim(), dark,
      notes: remove ? d.notes.filter(n => !["sync", "sprint", "week"].includes(n.id)) : d.notes,
      tasks: remove ? d.tasks.filter(t => t.id.length > 1) : d.tasks,
    }));
    open(null);
    toast.success("Workspace settings saved");
  }}>
    <div className="form-fields">
    <label>Display name<input value={name} maxLength={50} required onChange={e => setName(e.target.value)}/></label>
    <label className="toggle"><input type="checkbox" checked={dark} onChange={e => setDark(e.target.checked)}/>Dark mode</label>
    {hasExamples && <label className="toggle"><input type="checkbox" checked={remove} onChange={e => setRemove(e.target.checked)}/>Remove example notes and tasks when saving</label>}
    <BackupSettings backup={backup}/>
    </div>
    <div className="form-footer"><button className="secondary push" type="button" onClick={() => open(null)}>Cancel</button>
      <button disabled={!name.trim()} className="primary">Save changes</button></div>
  </form>;
}

function Help() {
  return <div className="form-fields help-body">
    <p className="help-text">Paste notes or attach a text file, then choose <b>Organise</b>. Mira sends that note and its date to Gemini. Check the suggested tasks against their sources before saving. Flag a task to keep it in Today. If Gemini is unavailable you can choose a local draft using simple rules.</p>
    <div className="result-list">
      {[["Search", "Ctrl / ⌘ K"], ["New note", "N"], ["New task", "T"], ["Organise note", "Ctrl / ⌘ Enter"], ["Help", "?"], ["Close a window", "Esc"]].map(([title, key]) =>
        <div key={title}>{title}<kbd>{key}</kbd></div>)}
    </div>
  </div>;
}

function Notifications() {
  const { data, today, editTask } = useWorkspace();
  const due = data.tasks.filter(t => !t.completed && t.date && t.date <= today).sort((a,b) => a.date.localeCompare(b.date));
  if (!due.length) return <Empty icon={Bell} title="All caught up" hint="There are no outstanding deadlines for today."/>;
  return <div className="result-list">
    {due.map(t => <button key={t.id} onClick={() => editTask(t)}>
      <CheckCircle2 size={18}/><span>{t.title}</span>
      <small className={t.date < today ? "danger" : ""}>{t.date < today ? "Overdue" : relative(t.date, today)}</small><ChevronRight size={15}/>
    </button>)}
  </div>;
}

export function WorkspaceDialog({ editor }: { editor: Editor }) {
  return editor.kind === "organise" ? <AgentScreen request={editor}/> : <EditorDialog editor={editor}/>;
}

function EditorDialog({ editor }: { editor: Exclude<Editor, { kind: "organise" }> }) {
  const { open, data } = useWorkspace();
  const drawer = editor.kind === "navigation";
  function body() {
    switch (editor.kind) {
      case "task": return <TaskEditor task={editor.task}/>;
      case "note": return <NoteEditor note={editor.note}/>;
      case "review": return <NoteEditor note={editor.note} review={editor}/>;
      case "project": return <ProjectEditor project={editor.project}/>;
      case "compose": return <Composer expanded/>;
      case "settings": return <Settings/>;
      case "search": return <SearchBox/>;
      case "help": return <Help/>;
      case "notifications": return <Notifications/>;
      case "navigation": return <Sidebar drawer/>;
    }
  }
  const title = {
    task: editor.kind === "task" && data.tasks.some(t => t.id === editor.task.id) ? "Edit task" : "New task",
    note: "Note details", review: "Review your note", compose: "New note", settings: "Workspace settings",
    project: editor.kind === "project" && data.projects.some(p => p.id === editor.project.id) ? "Edit project" : "New project",
    search: "Search", help: "Help & shortcuts", notifications: "Due and overdue", navigation: "Menu",
  }[editor.kind];
  return <Dialog.Root open onOpenChange={next => { if (!next) open(null); }}>
    <Dialog.Portal>
      <Dialog.Overlay className="scrim"/>
      <Dialog.Content aria-describedby={undefined} className={"dialog " + editor.kind}>
        <div className="dialog-title">
          <Dialog.Title>{title}</Dialog.Title>
          <IconButton icon={X} label="Close" onClick={() => open(null)}/>
        </div>
        {drawer && <Dialog.Description className="visually-hidden">Workspace menu</Dialog.Description>}
        <div className="dialog-content">{body()}</div>
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}
