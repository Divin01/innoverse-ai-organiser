import { CalendarDays, CheckCircle2, ChevronRight, Circle, Copy, FileText, Flag, Folder, Pencil, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { pretty, relative, type Note, type Task } from "@/lib/organiser";
import { useWorkspace } from "./context";

export function SourceQuote({ task }: { task: Task }) {
  if (!task.excerpt) return null;
  return <blockquote>
    {(task.timestamp || task.speaker) && <span className="quote-label">{task.timestamp && <time>{task.timestamp}</time>}{task.speaker || "Unidentified speaker"}</span>}
    {task.excerpt}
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
            <time dateTime={note.date}><CalendarDays size={14}/>{pretty(note.date, { day: "numeric", month: "long", year: "numeric" })}</time>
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
              <small>{task.timestamp && <time>{task.timestamp}</time>}{task.owner || "Unassigned"}<span>·</span>{task.completed ? "Done" : relative(task.date, today)}</small>
            </span>
            {task.pinned && <Flag size={15} fill="currentColor"/>}<ChevronRight size={16}/>
          </button>
        )}</div> : <p className="subtle">No action items linked to this note.</p>}
      </div>
      <details><summary>Original note</summary><p className="original">{note.text}</p></details>
    </div>
    <footer className="form-footer">
      <button type="button" className="small-link" onClick={copy}><Copy size={16}/>Copy original</button>
      <button type="button" className="primary push" onClick={() => open({ kind: "note", note, editing: true })}><Pencil size={16}/>Edit</button>
    </footer>
  </article>;
}
