import { useState } from "react";
import { CalendarDays, Check, FileText, Pencil, Pin, FolderPlus, Plus, Sparkles, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { colours, newTask, pretty, projectKey, projectSuggestion, recordId, saveReview, withTime, type Editor, type Note, type Project, type Task } from "@/lib/organiser";
import { DownloadNote } from "./download";
import { useWorkspace } from "./context";
import { KeyPoints, SourceQuote } from "./note-reader";
import { DatePicker } from "./date-picker";
import { TimePicker } from "./time-picker";
import { TaskList } from "./lists";
import { IconButton, ProjectSelect } from "./ui";

function Footer({ save, discard, cancel, disabled, children }: {
  save: string; discard?: () => void; cancel?: () => void; disabled?: boolean; children?: React.ReactNode;
}) {
  const { open } = useWorkspace();
  return <div className="form-footer">{children}
    <button type="button" className="secondary push" onClick={discard || cancel || (() => open(null))}>{discard ? "Discard" : "Cancel"}</button>
    <button className="primary" disabled={disabled}>{save}</button>
  </div>;
}

function DueFields({ task, change }: { task: Task; change: (patch: Partial<Task>) => void }) {
  return <>
    <DatePicker label="Due date" optional value={task.date} onChange={date => change(date ? { date } : { date: "", time: undefined })}/>
    <TimePicker label="Due time" value={task.time} onChange={time => change({ time: time || undefined })}/>
    {task.time && !task.date && <small className="missing-date" role="alert">Select a due date or clear the time.</small>}
  </>;
}

export function TaskEditor({ task }: { task: Task }) {
  const { data, update, open, viewNote, deleteTask } = useWorkspace();
  const [form, set] = useState(task);
  const exists = data.tasks.some(t => t.id === form.id);
  const note = data.notes.find(n => n.id === task.noteId);
  return <form className="form" onSubmit={e => {
    e.preventDefault();
    const value = { ...form, title: form.title.trim(), owner: form.owner.trim() };
    update(d => ({ ...d, tasks: exists ? d.tasks.map(t => t.id === task.id ? value : t) : [value, ...d.tasks] }));
    open(exists ? { kind: "task", task: value } : null);
    toast.success(exists ? "Task updated" : "Task added");
  }}>
    <div className="form-fields">
    {task.completed && <p className="subtle">Completed · {withTime(pretty(task.completed, { day: "numeric", month: "long", year: "numeric" }), task.completedTime)}</p>}
    <label>Task<input autoFocus required maxLength={300} placeholder="What needs doing?" value={form.title} onChange={e => set({ ...form, title: e.target.value })}/></label>
    <label>Description<textarea rows={2} value={form.description || ""} maxLength={500} placeholder="Add context or the expected outcome" onChange={e => set({ ...form, description: e.target.value })}/></label>
    <div className="form-row schedule-fields">
      <label>Owner<input placeholder="Unassigned" maxLength={80} value={form.owner} onChange={e => set({ ...form, owner: e.target.value })}/></label>
      <DueFields task={form} change={patch => set({ ...form, ...patch })}/>
    </div>
    <ProjectSelect value={form.projectId} onChange={projectId => set({ ...form, projectId })}/>
    <button type="button" className="pin-button" aria-pressed={form.pinned} onClick={() => set({ ...form, pinned: !form.pinned })}>
      <Pin size={17}/> Pin to Today {form.pinned && <Check size={16}/>}
    </button>
    {note && <div>
      <button type="button" className="source" onClick={() => viewNote(note)}><FileText size={16}/>Source · {note.title}</button>
      <SourceQuote task={task}/>
    </div>}
    </div>
    <Footer cancel={exists ? () => open({ kind: "task", task }) : undefined} save={exists ? "Save changes" : "Add task"} disabled={!form.title.trim() || !!(form.time && !form.date)}>
      {exists && <IconButton label="Delete task" icon={Trash2} className="danger" onClick={() => { deleteTask(task); open(null); }}/>}
    </Footer>
  </form>;
}

export function ProjectEditor({ project }: { project: Project }) {
  const { data, update, navigate, open } = useWorkspace();
  const [form, set] = useState(project);
  const [confirm, setConfirm] = useState(false);
  const exists = data.projects.some(p => p.id === form.id);
  const duplicate = data.projects.some(p => p.id !== form.id && projectKey(p.name) === projectKey(form.name));
  return <form className="form" onSubmit={e => {
    e.preventDefault();
    const value = { ...form, name: form.name.trim() };
    update(d => ({ ...d, projects: exists ? d.projects.map(p => p.id === project.id ? value : p) : [...d.projects, value] }));
    open(null);
    navigate("Project", project.id);
  }}>
    <div className="form-fields">
    <label>Project name<input autoFocus required placeholder="Project name" maxLength={40} value={form.name} onChange={e => set({ ...form, name: e.target.value })}/></label>
    {duplicate && <p className="danger">This project name is already in use.</p>}
    <fieldset><legend>Folder colour</legend><div className="colours">
      {colours.map(colour => <button type="button" aria-label={colour} aria-pressed={form.colour === colour} data-colour={colour}
        key={colour} onClick={() => set({ ...form, colour })}>{form.colour === colour && <Check size={18} />}</button>)}
    </div></fieldset>
    {confirm && <div className="notice">This will remove the folder and keep its notes and tasks.
      <button type="button" className="danger" onClick={() => {
        const clear = <T extends Task | Note,>(item: T) => item.projectId === project.id ? { ...item, projectId: "" } : item;
        update(d => ({ ...d, projects: d.projects.filter(p => p.id !== project.id), notes: d.notes.map(clear), tasks: d.tasks.map(clear) }));
        navigate("Home");
        toast("Project removed");
      }}>Remove project</button>
    </div>}
    </div>
    <Footer save={exists ? "Save changes" : "Create project"} disabled={duplicate || !form.name.trim()}>
      {exists && <IconButton label="Delete project" className="danger" icon={Trash2} onClick={() => setConfirm(!confirm)}/>}
    </Footer>
  </form>;
}

type Review = Extract<Editor, { kind: "review" }>;
export function NoteEditor({ note, review }: { note: Note; review?: Review }) {
  const { data, update, open, replaceDraft, discard, editTask, viewNote } = useWorkspace();
  const [match] = useState(() => !note.projectId ? projectSuggestion(note.text, review?.suggestedProject, data.projects) : undefined);
  const [form, set] = useState(() => review && match?.identified && match.existing ? { ...note, projectId: match.existing.id } : note);
  const [tasks, setTasks] = useState(review?.tasks || []);
  const [suggest, setSuggest] = useState(!review || !match?.identified);
  function makeProject(name: string): Project {
    return { name, colour: colours[data.projects.length % colours.length], id: recordId() };
  }
  const [pendingProject, propose] = useState<Project | undefined>(() =>
    review && match?.identified && !match.existing ? makeProject(match.name) : undefined);
  const suggestion = suggest && !pendingProject ? match : undefined;
  const duplicate = pendingProject && data.projects.find(p => projectKey(p.name) === projectKey(pendingProject.name));
  const related = data.tasks.filter(t => t.noteId === note.id);
  const filingCount = review ? tasks.length : related.filter(t => !t.projectId || t.projectId === note.projectId).length;
  const linked = filingCount ? " and " + filingCount + (filingCount === 1 ? " task" : " tasks") : "";
  function changeTask(id: string, patch: Partial<Task>) {
    setTasks(items => items.map(t => t.id === id ? { ...t, ...patch } : t));
  }
  function add() {
    const task = { ...newTask(form.projectId), noteId: note.id };
    if (review) setTasks([...tasks, task]);
    else editTask(task);
  }
  // Restore the note text to the composer, which was cleared when the draft opened.
  function rewrite() {
    replaceDraft({ draft: note.text, attachment: note.title, reference: { date: form.date, time: form.time ?? "" } });
    open({ kind: "compose" });
  }
  // Relative deadlines depend on the note date, so a corrected date starts a new analysis of the draft.
  function recount(draft: Review) {
    const { text } = note;
    const time = form.time ?? "";
    open({ kind: "organise", text, date: form.date, time, reference: "confirmed", projectId: form.projectId, fromHome: draft.fromHome, previous: draft,
      reply: draft.state ? { state: draft.state, round: Math.min(draft.round ?? 1, 2), date: form.date, time: time || undefined, answers: [], fallback: draft } : undefined });
  }
  return <form className="form" onSubmit={e => {
    e.preventDefault();
    const colour = data.projects.find(p => p.id === form.projectId)?.colour || (review ? colours[data.notes.length % colours.length] : note.colour);
    const folder = duplicate || (pendingProject && { ...pendingProject, name: pendingProject.name.trim() });
    if (folder && !folder.name) return;
    const value = { ...form, title: form.title.trim(), summary: form.summary.trim(), colour: folder?.colour || colour, projectId: folder?.id || form.projectId };
    if (review) {
      const actions = tasks.map(t => ({ ...t, title: t.title.trim(), owner: t.owner.trim(), projectId: form.projectId }));
      update(d => saveReview(d, value, actions, folder));
      toast.success("Note saved" + (actions.length ? " with " + actions.length + (actions.length === 1 ? " task" : " tasks") : ""), {
        action: { label: "View note", onClick: () => viewNote(value) },
      });
    } else {
      update(d => ({
        ...d, projects: folder && !duplicate ? [...d.projects, folder] : d.projects,
        notes: d.notes.map(n => n.id === value.id ? value : n),
        tasks: d.tasks.map(t => t.noteId === note.id && t.projectId !== value.projectId &&
          (!t.projectId || t.projectId === note.projectId) ? { ...t, projectId: value.projectId } : t),
      }));
      toast.success("Note updated");
      viewNote(value);
      return;
    }
    open(null);
  }}>
    <div className="form-fields">
    <div className="note-fields">
    {review && <div className="draft-caption">
      {review.source === "Local" ? <><FileText size={17}/>On-device draft</> : <><Sparkles size={17}/>Mira {review.source === "Extractive" ? "· Extractive draft" : "AI draft"}</>}
    </div>}
    {review?.unchecked && <p className="draft-check">Mira ran out of time to reread this draft. Check the owners and dates.</p>}
    {review?.source === "Extractive" && <p className="subtle">Cloud analysis was unavailable. Mira used its smaller model. Check the task list against the original.</p>}
    <label>Title<input autoFocus={!review} required maxLength={120} value={form.title} onChange={e => set({ ...form, title: e.target.value })}/></label>
    <div className="form-row schedule-fields">
      {pendingProject ? <label>New project<input required maxLength={40} value={pendingProject.name} onChange={e => propose({ ...pendingProject, name: e.target.value })}/></label> :
        <ProjectSelect value={form.projectId} onCreate={() => { setSuggest(false); propose(makeProject("")); }} onChange={projectId => { setSuggest(false); set({ ...form, projectId }); }}/>}
      <DatePicker label="Note date" value={form.date} onChange={date => set({ ...form, date, ...(review && date !== form.date && { time: undefined }) })}/>
      <TimePicker label="Note time" readOnly={!!review} value={form.time} onChange={time => set({ ...form, time: time || undefined })}/>
    </div>
    {review && form.date !== note.date && <div className="project-hint" role="status"><CalendarDays size={17}/>
      <span>These deadlines still count from <strong>{pretty(note.date, { weekday: "short", day: "numeric", month: "short" })}</strong>. Updating replaces any edits you made here.</span>
      <button type="button" className="small-link" onClick={() => recount(review)}>Update deadlines</button>
    </div>}
    {review?.day && form.date === note.date && <details className="draft-reason"><summary>How Mira worked out this date</summary><p>{review.day}</p></details>}
    {suggestion && <div className="project-hint">
      <FolderPlus size={17}/><span>{suggestion.existing ? "Link to " : "Create "}<strong>{suggestion.name}</strong>?</span>
      <button type="button" className="small-link" onClick={() => {
        if (suggestion.existing) set({ ...form, projectId: suggestion.existing.id });
        else propose(makeProject(suggestion.name));
        setSuggest(false);
      }}>{suggestion.existing ? "Link" : "Create"}</button>
      <IconButton icon={X} size={16} label="Dismiss project suggestion" onClick={() => setSuggest(false)}/>
    </div>}
    {pendingProject && <div className="project-hint"><FolderPlus size={17}/>
      <span>{duplicate ? <>Use <strong>{duplicate.name}</strong> when you save.</> : <>Save to create this project and link the note{linked}.</>}</span>
      <button type="button" className="small-link" onClick={() => { propose(undefined); setSuggest(false); }}>Cancel</button></div>}
    {(review || form.projectId !== note.projectId) && form.projectId && !pendingProject && <div className="project-hint"><FolderPlus size={17}/><span>The note{linked} will go to <strong>{data.projects.find(p => p.id === form.projectId)?.name}</strong>.</span></div>}
    <label>Summary<textarea rows={3} value={form.summary} onChange={e => set({ ...form, summary: e.target.value })}/></label>
    <KeyPoints note={form}/>
    <details><summary>Original note</summary><p className="original">{form.text}</p>
      {review && <button type="button" className="small-link rewrite" onClick={rewrite}><Pencil size={15}/>Change it and organise again</button>}
    </details>
    </div>
    <div className="note-actions">
    <div className="section-heading"><h3>Action items {review && <span>({tasks.length})</span>}</h3>
      <button className="small-link push" type="button" onClick={add}><Plus size={15}/>Add task</button>
    </div>
    {review && <datalist id="meeting-owners">{Array.from(new Set(tasks.flatMap(t => [t.speaker, t.owner]).filter(Boolean))).map(name => <option key={name} value={name}/>)}</datalist>}
    {review ? tasks.map((t, i) => <div key={t.id} className="action-draft">
      <div className="action-title"><input aria-label={"Task " + (i + 1)} maxLength={300} placeholder="Describe the task" value={t.title} required onChange={e => changeTask(t.id, { title: e.target.value })}/>
        <IconButton icon={Pin} size={16} className="priority" label={"Pin task " + (i + 1) + " to Today"} aria-pressed={t.pinned} onClick={() => changeTask(t.id, { pinned: !t.pinned })}/>
        <IconButton label={"Remove task " + (i + 1)} icon={X} onClick={() => setTasks(tasks.filter(other => t.id !== other.id))}/>
      </div>
      <div className="form-row schedule-fields">
        <label>Owner<input maxLength={80} placeholder="Unassigned" list="meeting-owners" value={t.owner} onChange={e => changeTask(t.id, { owner: e.target.value })}/></label>
        <DueFields task={t} change={patch => changeTask(t.id, patch)}/>
      </div>
      <SourceQuote task={t}/>
      {review.checks?.[t.id] && <p className="draft-check">{review.checks[t.id]}</p>}
      {review.reasons?.[t.id] && <details className="draft-reason"><summary>How Mira worked this out</summary><p>{review.reasons[t.id]}</p></details>}
    </div>) : <TaskList tasks={related}/>}
    {!(review ? tasks : related).length && <p className="subtle">No action items. You can save the note on its own.</p>}
    </div>
    </div>
    <Footer save={review ? "Save note" : "Save changes"} discard={review ? () => discard(review) : undefined} cancel={() => viewNote(note)} disabled={!form.title.trim() || !!(pendingProject && !pendingProject.name.trim()) || tasks.some(t => !t.title.trim() || (t.time && !t.date))}>
      {review && <DownloadNote note={form} tasks={tasks} project={pendingProject?.name || data.projects.find(p => p.id === form.projectId)?.name}/>}
    </Footer>
  </form>;
}
