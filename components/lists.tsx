import { useState } from "react";
import { motion } from "motion/react";
import { CalendarDays, Check, CheckCircle2, ChevronDown, Copy, Ellipsis, FileText, Flag, LayoutGrid, List, ListChecks, Pencil, Pin, PinOff, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { compareDue, dateKey, focusTasks, isOverdue, localDateTime, relative, timeKey, withTime, type Note, type Task } from "@/lib/organiser";
import { useWorkspace } from "./context";
import { Empty, IconButton, Options } from "./ui";

function TaskRow({ task }: { task: Task }) {
  const { update, data, today, clock, editTask, deleteTask, viewNote } = useWorkspace();
  const project = data.projects.find(p => p.id === task.projectId);
  const note = data.notes.find(n => n.id === task.noteId);
  const late = isOverdue(task, today, clock);
  const due = withTime(relative(task.date, today), task.time);
  const done = !!task.completed;
  const action = task.pinned ? "Unpin task" : "Pin to Today";
  function change(patch: Partial<Task>) {
    update(d => ({ ...d, tasks: d.tasks.map(t => t.id === task.id ? { ...t, ...patch } : t) }));
  }
  const togglePin = () => change({ pinned: !task.pinned });
  return <motion.div layout="position" transition={{ duration: .2 }} className={"task-row" + (done ? " done" : "")}>
    <button type="button" role="checkbox" aria-checked={done} aria-label={task.title} className="check-btn" onClick={() => {
      const now = new Date();
      change({ completed: done ? "" : dateKey(now), completedTime: done ? undefined : timeKey(now) });
      toast(done ? "Task reopened" : "Task completed", { action: { label: "Undo", onClick: () => change({ completed: task.completed, completedTime: task.completedTime }) } });
    }}><span>{done && <Check size={13} strokeWidth={3}/>}</span></button>
    <button type="button" className="task-title" aria-label={task.title} title={task.title} onClick={() => editTask(task)}>
      <span>{task.title}</span>
      <small>{task.owner || "Unassigned"}{note && <> · {note.title}</>}</small>
      {done && <small className="completion">Done · {withTime(relative(task.completed, today), task.completedTime)}</small>}
    </button>
    <div className="task-schedule">
      <div className="project-col">
        {project && <span className="tag" data-colour={project.colour} title={project.name}><i/>{project.name}</span>}
      </div>
      <button type="button" className={"due" + (late ? " late" : "")} onClick={() => editTask(task)}
        aria-label={"Change due date for " + task.title + " · " + (late ? "Overdue · " : "") + due}>
        <CalendarDays size={15}/>{task.date ? <time dateTime={localDateTime(task.date, task.time)}>{due}</time> : due}
      </button>
    </div>
    <IconButton icon={Flag} className={"priority" + (task.pinned ? " pinned" : "")} label={action} aria-pressed={task.pinned} onClick={togglePin} size={16}/>
    <Options label={"Actions for " + task.title} trigger={<Ellipsis size={18}/>} items={[
      { label: "Edit task", icon: Pencil, action: () => editTask(task) },
      { label: action, icon: task.pinned ? PinOff : Pin, action: togglePin },
      ...(note ? [{ label: "View source note", icon: FileText, action: () => viewNote(note) }] : []),
      { label: "Delete task", icon: Trash2, danger: true, action: () => deleteTask(task) },
    ]}/>
  </motion.div>;
}

export function TaskList({ tasks }: { tasks: Task[] }) {
  return <div className="task-list">{tasks.map(task => <TaskRow key={task.id} task={task}/>)}</div>;
}

export function AllTasks({ tasks }: { tasks: Task[] }) {
  const { today } = useWorkspace();
  const [filter, setFilter] = useState("All");
  const [sort, setSort] = useState("Default order");
  const visible = filter === "Today" ? focusTasks(tasks, today) : tasks.filter(task => {
    if (filter === "Done") return !!task.completed;
    if (filter === "Due") return !task.completed && !!task.date && task.date <= today;
    if (filter === "Open") return !task.completed;
    return true;
  });
  if (sort === "Due date") visible.sort(compareDue);
  if (sort === "Pinned first") visible.sort((a, b) => Number(b.pinned) - Number(a.pinned));
  return <>
    <div className="list-tools">
      <div className="segmented">
        {["All", "Today", "Due", "Open", "Done"].map(name => <button key={name} aria-pressed={filter === name} onClick={() => setFilter(name)}>{name}</button>)}
      </div>
      <Options label="Sort tasks" className="sort" trigger={<>{sort}<ChevronDown size={15}/></>}
        items={["Default order", "Due date", "Pinned first"].map(order => ({ label: order, selected: order === sort, action: () => setSort(order) }))}/>
    </div>
    {visible.length ? <TaskList tasks={visible}/> :
      <Empty icon={CheckCircle2} title="No tasks here" hint={filter === "Done" ? "Completed tasks will appear here." : filter === "Due" ? "Tasks due today or overdue appear here." : "Add a task or choose another filter."}/>}
  </>;
}

function NoteCard({ note }: { note: Note }) {
  const { data, today, viewNote, update } = useWorkspace();
  const count = data.tasks.filter(t => t.noteId === note.id).length;
  function remove() {
    const sources = new Map(data.tasks.filter(t => t.noteId === note.id).map(t => [t.id, { excerpt: t.excerpt, speaker: t.speaker, timestamp: t.timestamp }]));
    update(d => ({ ...d, notes: d.notes.filter(n => n.id !== note.id),
      tasks: d.tasks.map(t => t.noteId === note.id ? { ...t, noteId: undefined, excerpt: undefined, speaker: undefined, timestamp: undefined } : t) }));
    toast("Note deleted. Tasks kept.", { action: { label: "Undo", onClick: () => update(d => ({
      ...d, notes: [note, ...d.notes],
      tasks: d.tasks.map(t => sources.has(t.id) ? { ...t, noteId: note.id, ...sources.get(t.id) } : t),
    })) } });
  }
  return <article className="note-card" data-colour={note.colour}>
    <div className="note-top">
      <span className="file-icon"><FileText size={20}/></span>
      <Options label={"Actions for " + note.title} trigger={<Ellipsis size={19}/>} items={[
        { label: "Open note", icon: FileText, action: () => viewNote(note) },
        { label: "Copy original text", icon: Copy, action: async () => {
          try { await navigator.clipboard.writeText(note.text); toast.success("Note copied"); }
          catch { toast.error("Couldn’t access the clipboard. Open the note to copy it."); }
        } },
        { label: "Delete note", icon: Trash2, danger: true, action: remove },
      ]}/>
    </div>
    <div className="note-main">
      <h3>{note.title}</h3>
      <button type="button" className="open-card" aria-label={note.title} onClick={() => viewNote(note)}/>
      <p>{note.summary || note.text}</p>
    </div>
    <div className="note-meta">
      <time dateTime={localDateTime(note.date, note.time)}>{withTime(relative(note.date, today), note.time)}</time><span><ListChecks size={15}/>{count} {count === 1 ? "task" : "tasks"}</span>
    </div>
  </article>;
}

export function Notes({ notes, withTools = false }: { notes: Note[]; withTools?: boolean }) {
  const { screen, open } = useWorkspace();
  const [list, setList] = useState(false);
  const [sort, setSort] = useState("Recently added");
  const visible = [...notes];
  if (sort === "Note date") visible.sort((a, b) => localDateTime(b.date, b.time).localeCompare(localDateTime(a.date, a.time)));
  if (sort === "Title") visible.sort((a, b) => a.title.localeCompare(b.title));
  return <>
    {withTools && <div className="list-tools">
      <Options label="Sort notes" className="sort" align="start" trigger={<>{sort}<ChevronDown size={15}/></>}
        items={["Recently added", "Note date", "Title"].map(order => ({ label: order, selected: order === sort, action: () => setSort(order) }))}/>
      <div className="segmented layout-toggle">
        <IconButton label="Grid view" aria-pressed={!list} icon={LayoutGrid} onClick={() => setList(false)} />
        <IconButton label="List view" aria-pressed={list} icon={List} onClick={() => setList(true)} />
      </div>
    </div>}
    {visible.length ? <div className={"notes-grid" + (list ? " as-list" : "")}>
      {visible.map(note => <NoteCard note={note} key={note.id}/>)}
    </div> : <Empty title="No notes yet" hint="Your summaries and their linked tasks will appear here." icon={FileText} action={screen === "Home" ? undefined : "New note"} add={() => open({ kind: "compose" })}/>}
  </>;
}
