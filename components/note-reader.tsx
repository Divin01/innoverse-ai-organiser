import { CalendarDays, CheckCircle2, ChevronRight, Circle, Copy, FileText, Pin, Folder, Pencil, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { localDateTime, pretty, relative, withTime, type Note, type Task } from "@/lib/organiser";
import { DownloadNote } from "./download";
import { useWorkspace } from "./context";

export function SourceQuote({ task }: { task: Task }) {
  if (!task.excerpt) return null;
  const body = task.excerpt.replace(/^\[?\d{1,3}:\d\d(?::\d\d)?\]?\s+(?:[-–—]\s+)?/, "");
  const quote = task.speaker && body.startsWith(task.speaker + ":") ? body.slice(task.speaker.length + 1).trim() : task.excerpt;
  return <blockquote>
    {(task.timestamp || task.speaker) && <span className="quote-label">{task.timestamp && <span className="offset">Transcript {task.timestamp}</span>}{task.speaker || "Unidentified speaker"}</span>}
    {quote}
  </blockquote>;
}

export function KeyPoints({ note }: { note: Note }) {
  const insights = note.insights || [];
  const extra = note.highlights?.filter(quote => !insights.some(i => i.excerpt.includes(quote) || quote.includes(i.excerpt)));
  if (!insights.length && !extra?.length) return null;
  return <div className="reader-highlights">
    <h4><Sparkles size={16}/>Key points</h4>
    {insights.map(({kind, text, excerpt}, i) =>
      <details key={i} className="insight">
        <summary><span data-kind={kind}>{kind}</span>{text}</summary>
        <blockquote>{excerpt}</blockquote>
      </details>)}
    {!!extra?.length && <ul>{extra.map(quote => <li key={quote}>{quote}</li>)}</ul>}
  </div>;
}

export function TaskReader({ task }: { task: Task }) {
  const { data, viewNote, editTask, open } = useWorkspace();
  const note = data.notes.find(n => n.id === task.noteId);
  const project = data.projects.find(p => p.id === task.projectId);
  const due = task.date ? withTime(pretty(task.date, { day: "numeric", month: "short", year: "numeric" }), task.time) : "No due date";
  const context = task.excerpt || note?.summary;
  const fallback = [task.owner || "Unassigned", project?.name, task.date && "Due " + due].filter(Boolean).join(" · ");
  const description = task.description || (context && context.length > 230 ? context.slice(0,227) + "…" : context) || fallback;
  return <article className="form reader">
    <div className="form-fields">
      <div className="task-status"><CheckCircle2 size={16}/>{task.completed ? "Completed " + withTime(pretty(task.completed), task.completedTime) : "Open task"}{task.pinned && <Pin size={15}/>}</div>
      <h3 className="task-heading">{task.title}</h3>
      <p className="reader-summary">{description}</p>
      <dl className="task-facts">
        <div><dt>Owner</dt><dd>{task.owner || "Unassigned"}</dd></div>
        <div><dt>Due</dt><dd>{due}</dd></div>
        <div><dt>Project</dt><dd>{project?.name || "No project"}</dd></div>
      </dl>
      {note && <button type="button" className="source" onClick={() => viewNote(note)}><FileText size={16}/>{note.title}<ChevronRight size={16}/></button>}
      {task.excerpt && description !== task.excerpt && <details><summary>Source text</summary><SourceQuote task={task}/></details>}
    </div>
    <footer className="form-footer">
      <button type="button" className="secondary push" onClick={() => open(null)}>Done</button>
      <button type="button" className="primary" onClick={() => editTask(task, true)}><Pencil size={16}/>Edit task</button>
    </footer>
  </article>;
}

export function NoteReader({ note }: { note: Note }) {
  const { data, today, open, editTask } = useWorkspace();
  const project = data.projects.find(item => item.id === note.projectId);
  const tasks = data.tasks.filter(item => item.noteId === note.id);
  const completed = tasks.filter(item => item.completed).length;
  async function copy() {
    try {
      await navigator.clipboard.writeText(note.text);
      toast.success("Original note copied");
    } catch { toast.error("Open the original note to copy the text manually."); }
  }
  return <article className="form reader" data-colour={project?.colour || note.colour}>
    <div className="form-fields" tabIndex={0} aria-label="Saved note">
      <header className="reader-heading">
        <span className="file-icon"><FileText size={23}/></span>
        <div>
          <h3>{note.title}</h3>
          <div className="reader-meta">
            <time dateTime={localDateTime(note.date, note.time)}><CalendarDays size={14}/>{withTime(pretty(note.date, { day: "numeric", month: "long", year: "numeric" }), note.time)}</time>
            {project && <span><Folder size={14}/>{project.name}</span>}
          </div>
        </div>
      </header>
      {note.summary && <p className="reader-summary">{note.summary}</p>}
      <KeyPoints note={note}/>
      <div>
        <h4>Action items{tasks.length > 0 && <span className="push">{completed} of {tasks.length} done</span>}</h4>
        {tasks.length ? <div className="reader-tasks">{tasks.map(task =>
          <button type="button" key={task.id} data-done={!!task.completed} onClick={() => editTask(task)}>
            {task.completed ? <CheckCircle2 size={19}/> : <Circle size={19}/>}
            <span><b>{task.title}</b>
              <small>{task.timestamp && <span className="offset">Transcript {task.timestamp}</span>}{task.owner || "Unassigned"}<span>·</span>{task.completed ? "Done " + withTime(relative(task.completed, today), task.completedTime) : withTime(relative(task.date, today), task.time)}</small>
            </span>
            {task.pinned && <Pin size={15} fill="currentColor"/>}<ChevronRight size={16}/>
          </button>
        )}</div> : <p className="subtle">No action items linked to this note.</p>}
      </div>
      <details><summary>Original note</summary><p className="original">{note.text}</p></details>
    </div>
    <footer className="form-footer">
      <DownloadNote note={note} tasks={tasks} project={project?.name}/>
      <button type="button" className="small-link" aria-label="Copy original" title="Copy original" onClick={copy}><Copy size={16}/><span>Copy original</span></button>
      <button type="button" className="primary push" onClick={() => open({ kind: "note", note, editing: true })}><Pencil size={16}/>Edit</button>
    </footer>
  </article>;
}
