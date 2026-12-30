import * as Dialog from "@radix-ui/react-dialog";
import { ArrowUpRight, Bell, Database, Moon, Plus, CheckCircle2, ChevronRight, FileText, Folder, Search, X } from "lucide-react";
import { useState } from "react";
import { compareDue, isBlank, isOverdue, relative, withTime, type Editor } from "@/lib/organiser";
import { themes } from "@/lib/theme";
import { useWorkspace } from "./context";
import { Composer } from "./composer";
import { BackupSettings } from "./backup";
import { NoteEditor, ProjectEditor, TaskEditor } from "./editors";
import { NoteReader, TaskReader } from "./note-reader";
import { Avatar, Sidebar } from "./navigation";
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

function Credit() {
  return <a className="creator" href="https://www.divindaniel.com/about" target="_blank" rel="noopener noreferrer">
    Created by <strong>Divin Daniel</strong><ArrowUpRight size={14}/>
  </a>;
}

function Settings() {
  const { data, profiles, update, open, backup, clear, addStarter } = useWorkspace();
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [remove, setRemove] = useState(false);
  const displayName = name.trim().replace(/\s+/g, " ");
  const duplicate = profiles.list.some(p => p.name.toLowerCase() === displayName.toLowerCase());
  const issue = ["error","conflict"].includes(backup.state.mode);
  if (adding) return <form className="form" onSubmit={event => {
    event.preventDefault();
    if (!displayName || duplicate || backup.pending) return;
    profiles.create(displayName, data.theme);
  }}>
    <div className="form-fields">
      <div className="new-profile">
        <Avatar profile={{ id: "preview", name: displayName || "+" }}/>
        <h3>New profile workspace</h3>
        <p>Start with an empty dashboard. Your other profiles stay as they are.</p>
      </div>
      <label>Your name<input autoFocus autoComplete="name" required maxLength={50} value={name} placeholder="First and last name"
        aria-invalid={duplicate} onChange={e => setName(e.target.value)}/></label>
      {duplicate ? <p role="alert" className="danger profile-hint">This name is already in use. Choose another or switch to that profile.</p>
        : <p className="profile-hint subtle">Your initials appear on the profile. Anyone using this browser can switch to it.</p>}
    </div>
    <footer className="form-footer">
      <Credit/>
      <button type="button" className="secondary push" onClick={() => { setName(""); setAdding(false); }}>Back</button>
      <button className="primary" disabled={!displayName || duplicate || backup.pending}>Create profile</button>
    </footer>
  </form>;
  return <div className="form">
    <div className="form-fields">
    <div className="profile-list" aria-label="Browser profiles">
      {profiles.list.map(p => <button type="button" key={p.id} aria-pressed={p.id === profiles.current.id}
        disabled={backup.pending} onClick={() => profiles.switchTo(p.id)}>
        <Avatar profile={p}/><strong>{p.name}</strong>
        {p.id === profiles.current.id ? <CheckCircle2 size={17}/> : <ChevronRight size={17}/>}
      </button>)}
    </div>
    <button className="add-profile" type="button" disabled={backup.pending} onClick={() => setAdding(true)}>
      <Plus size={18}/>Create new profile workspace
    </button>
    <div className="theme-row" role="group" aria-label="Theme">
      <Moon size={17}/>Theme
      <div className="segmented">
        {themes.map(theme => <button type="button" key={theme} aria-pressed={data.theme === theme}
          onClick={() => update(d => ({ ...d, theme }))}>{{ auto: "Automatic", light: "Light", dark: "Dark" }[theme]}</button>)}
      </div>
      {data.theme === "auto" && <p>Follows your device and is dark from 18:00 to 08:00.</p>}
    </div>
    <details className="data-panel" open={issue || undefined}>
      <summary><Database size={16}/>Data &amp; storage<ChevronRight size={16}/></summary>
      <div className="data-controls">
      <BackupSettings backup={backup} data={data}/>
    {!isBlank(data) && data.starter !== "added" && !data.notes.some(n => ["sync", "sprint", "week"].includes(n.id)) &&
      <button type="button" className="secondary" disabled={backup.pending} onClick={addStarter}>Add example workspace</button>}
    {isBlank(data) ? <button type="button" className="secondary" disabled={backup.pending} onClick={addStarter}>Restore example workspace</button> :
      <div className="notice workspace-clear">
        {remove ? <>
          <strong>Clear {profiles.current.name}’s workspace?</strong>
          <p>Remove {data.notes.length} notes, {data.tasks.length} tasks and {data.projects.length} projects, including your own work. {backup.state.mode === "saved" && "The copy in Firebase is cleared too. "}Your settings{backup.chats && " and past chats"} will stay. This cannot be undone.</p>
          <div><button type="button" onClick={() => setRemove(false)}>Cancel</button>
            <button type="button" className="danger" disabled={backup.pending || ["error","conflict"].includes(backup.state.mode)} onClick={clear}>Confirm clear</button>
          </div>
        </> : <button className="danger" type="button" onClick={() => setRemove(true)}>Clear workspace</button>}
        {["error","conflict"].includes(backup.state.mode) && <p>Settle the saving issue above before clearing.</p>}
      </div>}
      </div>
    </details>
    </div>
    <footer className="form-footer">
      <Credit/>
      <button className="secondary push" type="button" onClick={() => open(null)}>Done</button>
    </footer>
  </div>;
}

function Help() {
  return <div className="form-fields help-body">
    <p className="help-text">Paste notes or attach a text file, PDF or Word document, then choose <b>Organise</b>. Mira sends the current note, date and time to an external AI service for analysis. If the note doesn’t say when the meeting was, Mira asks you first. Check the suggested tasks against their sources before saving. Pin a task to keep it in Today. If the service is unavailable, Mira can extract a simpler draft. Always check the source before saving.</p>
    <div className="result-list">
      {[["Search", "Ctrl / ⌘ K"], ["New note", "N"], ["New task", "T"], ["Organise note", "Ctrl / ⌘ Enter"], ["Help", "?"], ["Close a window", "Esc"]].map(([title, key]) =>
        <div key={title}>{title}<kbd>{key}</kbd></div>)}
    </div>
    <Credit/>
  </div>;
}

function Notifications() {
  const { data, today, clock, editTask } = useWorkspace();
  const due = data.tasks.filter(t => !t.completed && t.date && t.date <= today).sort(compareDue);
  if (!due.length) return <Empty icon={Bell} title="All caught up" hint="There are no outstanding deadlines for today."/>;
  return <div className="result-list">
    {due.map(t => <button key={t.id} onClick={() => editTask(t)}>
      <CheckCircle2 size={18}/><span>{t.title}</span>
      <small>{isOverdue(t, today, clock) && <strong className="danger">Overdue</strong>}{withTime(relative(t.date, today), t.time)}</small><ChevronRight size={15}/>
    </button>)}
  </div>;
}

export function WorkspaceDialog({ editor }: { editor: Exclude<Editor, { kind: "organise" }> }) {
  const { open, data, discard } = useWorkspace();
  const close = () => editor.kind === "review" ? discard(editor) : open(null);
  const drawer = editor.kind === "navigation";
  function body() {
    switch (editor.kind) {
      case "task": {
        const live = data.tasks.find(t => t.id === editor.task.id);
        return live && !editor.editing ? <TaskReader task={live}/> : <TaskEditor task={live ?? editor.task}/>;
      }
      case "note": {
        const live = data.notes.find(n => n.id === editor.note.id) ?? editor.note;
        return editor.editing ? <NoteEditor note={live}/> : <NoteReader note={live}/>;
      }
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
    task: editor.kind === "task" && data.tasks.some(t => t.id === editor.task.id) ? editor.editing ? "Edit task" : "Task details" : "New task",
    note: editor.kind === "note" && editor.editing ? "Edit note" : "Note details", review: "Review your note", compose: "Note editor", settings: "Workspace settings",
    project: editor.kind === "project" && data.projects.some(p => p.id === editor.project.id) ? "Edit project" : "New project",
    search: "Search", help: "Help & shortcuts", notifications: "Due and overdue", navigation: "Menu",
  }[editor.kind];
  return <Dialog.Root open onOpenChange={next => { if (!next) close(); }}>
    <Dialog.Portal>
      <Dialog.Overlay className="scrim"/>
      <Dialog.Content aria-describedby={undefined} className={"dialog " + editor.kind}
        onInteractOutside={e => {
          // Prevent an outside click from discarding an unsaved draft.
          if (editor.kind === "review" || (e.target as Element).closest("[data-sonner-toast]")) e.preventDefault();
        }}>
        <div className="dialog-title">
          <Dialog.Title>{title}</Dialog.Title>
          <IconButton icon={X} label="Close" onClick={close}/>
        </div>
        {drawer && <Dialog.Description className="visually-hidden">Workspace menu</Dialog.Description>}
        <div className="dialog-content">{body()}</div>
      </Dialog.Content>
    </Dialog.Portal>
  </Dialog.Root>;
}
