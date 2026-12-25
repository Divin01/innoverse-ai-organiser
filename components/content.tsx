import { useState } from "react";
import { motion } from "motion/react";
import { ArrowRight, Bell, CalendarDays, CheckCircle2, ChevronLeft, ChevronRight, Menu, Moon, Pencil, Plus, Search, Sun } from "lucide-react";
import { compareDue, dateKey, dateOf, focusTasks, localDateTime, pretty, shift, visibleTasks, type Task } from "@/lib/organiser";
import { useWorkspace } from "./context";
import { Assistant } from "./assistant";
import Landscape from "./landscape";
import { Composer } from "./composer";
import { AllTasks, Notes, TaskList } from "./lists";
import { Empty, IconButton } from "./ui";

const fullDate = { weekday: "long", day: "numeric", month: "long", year: "numeric" } as const;

function Calendar({ selected, setSelected, list }: { selected: string; setSelected: (value: string) => void; list: Task[] }) {
  const { data, today, createTask } = useWorkspace();
  const start = selected.slice(0, 8) + "01";
  const gridStart = shift(start, -(dateOf(start).getDay() + 6) % 7);
  function flip(amount: number) {
    const month = dateOf(start);
    month.setMonth(month.getMonth() + amount);
    setSelected(dateKey(month));
  }
  return <>
    <div className="calendar">
      <div className="section-heading">
        <h2>{pretty(start, { month: "long", year: "numeric" })}</h2>
        <button className="small-link push" onClick={() => setSelected("")}>Today</button>
        <IconButton icon={ChevronLeft} label="Previous month" onClick={() => flip(-1)}/>
        <IconButton icon={ChevronRight} label="Next month" onClick={() => flip(1)}/>
      </div>
      <div className="calendar-grid">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(day => <strong key={day}>{day}</strong>)}
        {Array.from({ length: 42 }, (_, i) => {
          const date = shift(gridStart, i);
          const tasks = data.tasks.filter(t => t.date === date);
          return <button key={date} onClick={() => setSelected(date)} aria-label={pretty(date, fullDate) + ", " + tasks.length + " tasks"}
              aria-pressed={date === selected} aria-current={date === today ? "date" : undefined}
              className={date.slice(0, 7) !== start.slice(0, 7) ? "other-month" : ""}>
            {dateOf(date).getDate()}
            <span>{tasks.slice(0, 4).map(t => <i key={t.id} data-colour={data.projects.find(p => p.id === t.projectId)?.colour || "violet"}/>)}</span>
          </button>;
        })}
      </div>
    </div>
    <div className="section-heading">
      <h2>{pretty(selected, { weekday: "long", month: "long", day: "numeric" })}</h2>
      <button className="small-link push" onClick={() => createTask(selected)}><Plus size={16}/>Add task</button>
    </div>
    {list.length ? <TaskList tasks={list}/> : <Empty icon={CalendarDays} title="Nothing scheduled" hint="No tasks are due on this date."/>}
  </>;
}

function HomeHeading({ hour }: { hour: number }) {
  const { data, today, profiles } = useWorkspace();
  const focus = focusTasks(data.tasks, today);
  const pending = focus.filter(t => !t.completed).length;
  const greeting = hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening";
  return <div className="greeting">
      <h1>Good {greeting}, {profiles.current.name.split(" ")[0]}</h1>
      <p>{!data.notes.length && !data.tasks.length ? "Turn a rough note into a summary and tasks you can track." :
        pending ? <>You have <strong>{pending} {pending === 1 ? "task" : "tasks"}</strong> left for today.</> : "You're all caught up for today."}</p>
    </div>;
}

function Home({ hour }: { hour: number }) {
  const { data, today, navigate, createTask } = useWorkspace();
  const focus = focusTasks(data.tasks, today);
  const pending = focus.filter(t => !t.completed).length;
  return <>
    <HomeHeading hour={hour}/>
    <Composer/>
    <section className="home-tasks">
      <div className="section-heading">
        <h2>Today’s tasks</h2>
        {focus.length > 0 && <span className="progress" title={`${focus.length - pending} of ${focus.length} complete`}>
          <svg width="16" height="16" viewBox="0 0 20 20" aria-hidden>
            <circle cx="10" cy="10" r="8" fill="none" stroke="var(--line)" strokeWidth="3" />
            <circle cx="10" cy="10" r="8" fill="none" stroke="var(--accent)" strokeWidth="3" strokeLinecap="round" pathLength="100"
              strokeDasharray="100" strokeDashoffset={100 * pending / focus.length} transform="rotate(-90 10 10)"/>
          </svg>{focus.length - pending}/{focus.length}<span className="visually-hidden"> completed</span>
        </span>}
        <IconButton icon={Plus} size={18} label="Add task" onClick={() => createTask()}/>
        <button className="small-link push" onClick={() => navigate("My tasks")}>View all <ArrowRight size={16}/></button>
      </div>
      {focus.length ? <TaskList tasks={focus}/> :
        <Empty icon={CheckCircle2} title="Your day is clear" hint="Pin a task or set a deadline to see it here." action="New task" add={() => createTask()}/>}
    </section>
    <section className="home-notes">
      <div className="section-heading">
        <h2>Recent notes</h2>
        <button className="small-link push" onClick={() => navigate("Notes")}>View all <ArrowRight size={16}/></button>
      </div>
      <Notes notes={data.notes.slice(0, 3)}/>
    </section>
  </>;
}

function LibraryHeading() {
  const { screen, project, open, createTask, editProject } = useWorkspace();
  return <div className="page-heading">
      <h1>{project?.name ?? screen}</h1>
      {project && <IconButton icon={Pencil} label="Edit project" size={16} onClick={() => editProject(project)}/>}
      <div className="push page-actions">
        {project && <button className="secondary" onClick={() => open({ kind: "compose" })}><Plus size={17}/>New note</button>}
        {screen !== "Calendar" && <button className="primary" onClick={() => screen === "Notes" ? open({ kind: "compose" }) : createTask()}>
          <Plus size={18}/>{screen === "Notes" ? "New note" : "New task"}
        </button>}
      </div>
    </div>;
}

export function Content({ hour }: { hour: number }) {
  const { screen, today, clock, open, data, update, navigate, backup, project } = useWorkspace();
  const home = screen === "Home";
  const [filter, setFilter] = useState("All");
  const [sort, setSort] = useState("Default order");
  const [noteSort, setNoteSort] = useState("Recently added");
  const [chosenDay, setSelected] = useState("");
  const selected = chosenDay || today;
  const notes = screen === "Notes" ? [...data.notes] : project ? data.notes.filter(n => n.projectId === project.id) : [];
  if (noteSort === "Note date") notes.sort((a,b) => localDateTime(b.date, b.time).localeCompare(localDateTime(a.date, a.time)));
  if (noteSort === "Title") notes.sort((a,b) => a.title.localeCompare(b.title));
  const noteIds = screen === "Notes" ? new Set(notes.map(n => n.id)) : undefined;
  const visible = screen === "Calendar" ? data.tasks.filter(t => t.date === selected).sort(compareDue)
    : noteIds ? data.tasks.filter(t => t.noteId && noteIds.has(t.noteId))
    : home ? [] : visibleTasks(project ? data.tasks.filter(t => t.projectId === project.id) : data.tasks, filter, sort, today);
  return <div className={home ? "home" : "library"}>
    {home && <Landscape/>}
    <header className="workspace-header">
      <div className="container">
        <div className="toolbar">
        <IconButton className="mobile-only" icon={Menu} label="Open menu" onClick={() => open({ kind: "navigation" })}/>
        <button className="date-label" onClick={() => navigate("Calendar")}><CalendarDays size={17}/>
          <time dateTime={localDateTime(today, clock)} title={pretty(today, fullDate) + " · " + clock}>
            <span className="long-date">{pretty(today, fullDate)}</span><span className="short-date">{pretty(today, { day: "numeric", month: "short", year: "numeric" })}</span>
            <span className="clock">{clock}</span>
          </time>
        </button>
        <div className="toolbar-actions push">
          {backup.state.mode !== "off" && <button className="sync-indicator" onClick={() => open({ kind: "settings" })}>
            <span data-sync={backup.state.mode}/>{backup.pending ? "Syncing" : backup.state.mode === "saved" ? "Synced" : "Check sync"}
          </button>}
          <IconButton className="mobile-only" icon={Search} label="Search workspace" onClick={() => open({ kind: "search" })}/>
          <IconButton icon={data.dark ? Sun : Moon} label={data.dark ? "Use light mode" : "Use dark mode"} onClick={() => update(d => ({ ...d, dark: !d.dark }))}/>
          <IconButton icon={Bell} label="Notifications" className={data.tasks.some(t => !t.completed && t.date && t.date <= today) ? "has-alert" : ""}
            onClick={() => open({ kind: "notifications" })}/>
        </div>
        </div>
        {!home && <LibraryHeading/>}
      </div>
    </header>
    <div className="workspace-scroll" role="region" aria-label="Workspace content" tabIndex={0}>
      <div className="container">
        <motion.div initial={{ opacity: .4, y: 3 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .18 }}>
          {home && <Home hour={hour}/>}
          {screen === "Calendar" && <Calendar {...{ selected, setSelected, list: visible }}/> }
          {screen === "Notes" && <Notes notes={notes} sort={noteSort} setSort={setNoteSort}/>}
          {project && <h2>Tasks</h2>}
          {(screen === "My tasks" || project) && <AllTasks {...{ visible, filter, setFilter, sort, setSort }}/>}
          {project && <section><div className="section-heading"><h2>Notes</h2></div><Notes notes={notes}/></section>}
        </motion.div>
      </div>
    </div>
    {!home && <Assistant tasks={visible} notes={notes}
      scope={project?.name ?? screen} detail={screen === "Calendar" ? pretty(selected, { weekday: "short", day: "numeric", month: "short", year: "numeric" }) : screen === "Notes" ? noteSort : filter + " tasks"}
      day={screen === "Calendar" ? selected : undefined}/>}
  </div>;
}
