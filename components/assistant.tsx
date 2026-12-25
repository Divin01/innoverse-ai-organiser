import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { ArrowUp, ArrowUpRight, CalendarDays, Check, Circle, CircleCheck, FileText, ListChecks, Pin, RotateCcw, Square, X } from "lucide-react";
import { applyChanges, prepareView, proposeChanges, responseSchema, sourcesFor, verbs, type Changes, type Operation, type Source } from "@/lib/assistant";
import { isOverdue, pretty, shift, withTime, type Note, type Task } from "@/lib/organiser";
import { useWorkspace } from "./context";
import { IconButton } from "./ui";

type Props = { tasks: Task[]; notes: Note[]; scope: string; detail: string; day?: string };
type Message = {
  question: string; answer: string; sources: Source[]; operation?: Operation | null;
  local?: boolean; error?: boolean; changes?: Changes; status?: "applied" | "dismissed" | "undone" | "stale";
};

function MiraFace() {
  return <span className="mira-face" aria-hidden="true">
    <svg viewBox="0 0 48 48" fill="none">
      <path fill="currentColor" d="M6 23C6 12 13 7 24 7s18 5 18 16c0 10-7 16-18 16-2 0-4 0-6-.5L10 42l1-8C8 31 6 28 6 23Z"/>
      <g className="mira-eyes" strokeWidth="3.4" strokeLinecap="round" stroke="var(--face-ink)">
        <path d="M17 20v3m14-3v3"/>
      </g>
      <path d="M20 28q4 4 8 0" stroke="var(--face-ink)" strokeLinecap="round" strokeWidth="2.3"/>
      <path className="mira-glint" d="M37 1c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8Z" fill="#ffe6a4" stroke="var(--face-ink)" strokeWidth="1.4"/>
    </svg>
  </span>;
}

const desktop = "(min-width: 1280px)";
function subscribe(fn: () => void) {
  const query = matchMedia(desktop);
  query.addEventListener("change", fn);
  return () => query.removeEventListener("change", fn);
}
const isWide = () => matchMedia(desktop).matches;

export function Assistant(props: Props) {
  const [expanded, show] = useState(false);
  const [hint, setHint] = useState(true);
  useEffect(() => {
    const timer = window.setTimeout(() => setHint(false), 6500);
    return () => window.clearTimeout(timer);
  }, []);
  // Keep the panel open when filtering, but never carry messages or targets into a different view.
  return <Conversation key={props.detail} {...props} expanded={expanded} hint={hint}
    show={value => { setHint(false); show(value); }}/>;
}

function Conversation({ tasks, notes, scope, detail, day, expanded, hint, show }: Props & {
  expanded: boolean; hint: boolean; show: (open: boolean) => void;
}) {
  const { data, today, clock, screen, editTask, viewNote, update } = useWorkspace();
  const wide = useSyncExternalStore(subscribe, isWide, () => false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, write] = useState("");
  const [waiting, setWaiting] = useState("");
  const request = useRef<AbortController | null>(null);
  const transcript = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const open = tasks.filter(t => !t.completed);
  const late = open.filter(t => isOverdue(t, today, clock));
  const context = scope + " · " + detail;
  const doneOnly = tasks.length > 0 && !open.length;
  const unpinned = open.filter(t => !t.pinned);
  const unpinnedLate = late.filter(t => !t.pinned).length;
  const title = screen === "Notes" ? "What’s in your notes?" : doneOnly ? "What’s been completed?" : day ? "Let’s plan your day" :
    screen === "Project" ? "How’s the project going?" : "What needs attention?";
  const suggestions = screen === "Notes" || (!tasks.length && notes.length)
    ? ["Summarise my latest notes", "What decisions were made?", open.some(t => !t.owner) ? "Which actions still need an owner?" : "Which risks were raised?"]
    : doneOnly ? ["Summarise the completed work", "Which task was finished last?", "Group completed tasks by owner"]
    : day ? ["What’s scheduled for this day?", "Which tasks are still open?", unpinned.length ? "Pin the most urgent task" : "What’s pinned to Today?"]
    : [screen === "Project" ? "Give me a project update" : "What should I focus on first?",
      late.length ? "Show overdue tasks" : "What’s left to do?",
      unpinnedLate > 0 && unpinnedLate <= 5 ? "Pin overdue tasks" : open.some(t => !t.owner) ? "Which tasks are unassigned?"
        : unpinned.length ? "Pin the most urgent task" : "What’s pinned to Today?"];

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (!expanded) return;
    const area = transcript.current;
    if (area) area.scrollTop = area.scrollHeight;
  }, [messages, waiting, expanded, wide]);
  useEffect(() => {
    if (expanded && wide) input.current?.focus();
  }, [expanded, wide]);

  function stop() {
    request.current?.abort();
    request.current = null;
    setWaiting("");
  }
  function close() {
    stop();
    show(false);
    requestAnimationFrame(() => trigger.current?.focus({ preventScroll: true }));
  }
  function inspect(source: Source) {
    if (!wide) close();
    if (source.kind === "note") {
      const item = data.notes.find(n => n.id === source.item.id);
      if (item) viewNote(item);
    } else {
      const item = data.tasks.find(t => t.id === source.item.id);
      if (item) editTask(item);
    }
  }

  async function ask(text: string) {
    const prompt = text.trim();
    if (!prompt || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    const last = messages.at(-1);
    const previous = last?.sources.map(s => s.kind === "task"
      ? tasks.find(task => task.id === s.item.id)
      : notes.find(note => note.id === s.item.id)).filter(item => item !== undefined) || [];
    const followUp = last && previous.length && previous.length === last.sources.length && !last.error
      ? [last.question, last.status || last.answer, ...previous.map(item => item.title)].join("\n").slice(0,1400) : "";
    const now = today + " " + clock;
    const { sources, ...view } = prepareView(data,tasks,notes,now,prompt,previous.map(item => item.id));
    const prior = previous.map(item => sources.findIndex(source => source.item === item));
    const previousReferences = followUp && prior.every(i => i >= 0) ? prior : [];
    setWaiting(prompt);
    write("");
    try {
      const response = await fetch("/api/assistant", {
        method: "POST", headers: { "Content-Type": "application/json" },
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(23500)]),
        body: JSON.stringify({ question: prompt, now, scope: context, page: screen, followUp, previousReferences, ...view }),
      });
      if (!response.ok) throw new Error();
      const reply = responseSchema.parse(await response.json());
      const selected = sourcesFor(reply, sources);
      if (!controller.signal.aborted) setMessages(items => [...items, { question: prompt, ...reply, sources: selected }]);
    } catch {
      if (!controller.signal.aborted) setMessages(items => [...items, {
        question: prompt, answer: "I couldn’t check this view. Try again in a moment.", sources: [], error: true,
      }]);
    } finally {
      if (request.current === controller) { request.current = null; setWaiting(""); }
    }
  }

  function act(message: Message, undo = false) {
    if (!message.operation) return;
    const targets = message.sources.flatMap(s => s.kind === "task" ? [s.item] : []);
    const changes = message.changes || proposeChanges(targets, message.operation, today, clock, shift(today, 1));
    const stale = (!undo && targets.some(t => !tasks.includes(t))) || applyChanges(data,changes,undo) === data;
    if (!stale) update(current => applyChanges(current,changes,undo));
    setMessages(items => items.map(m => m === message ? { ...m, changes, status: stale ? "stale" : undo ? "undone" : "applied" } : m));
  }

  const header = <div className="ask-header">
    <MiraFace/>
    <div><strong>Mira</strong><span title={context}>{context}</span></div>
    {!!messages.length && <IconButton label="Reset chat" icon={RotateCcw} onClick={() => { stop(); setMessages([]); write(""); input.current?.focus(); }}/>}
    <IconButton label="Close assistant" icon={X} onClick={close}/>
  </div>;

  const panel = <>
    {header}
    <div className="ask-body" ref={transcript} role="log" aria-label="Conversation" aria-live="polite">
      {!messages.length && !waiting && <div className="ask-start">
        <div className="ask-portrait"><MiraFace/></div>
        <h2>{title}</h2>
        <p>{!tasks.length && !notes.length ? "This view is empty. Add a task or note, or try another view." :
          [notes.length ? notes.length + (notes.length === 1 ? " note" : " notes") : "",
            doneOnly ? tasks.length + " done" : open.length + " open", !doneOnly && late.length + " overdue"].filter(Boolean).join(" · ")}</p>
        {(tasks.length > 0 || notes.length > 0) && <div className="ask-prompts">
          {suggestions.map((s,i) => {
            const Icon = i === 0 ? ListChecks : i === 1 ? CalendarDays : Pin;
            return <button key={s} onClick={() => ask(s)}><Icon size={17}/>{s}<ArrowUpRight size={16}/></button>;
          })}
        </div>}
      </div>}
      {messages.map((m,i) => <div key={i} className="ask-turn">
        <p className="ask-user">{m.question}</p>
        <div className="ask-name"><MiraFace/>Mira{m.local && <small>Quick lookup</small>}</div>
        {m.operation ? <h3>{verbs[m.operation]}{m.operation === "tomorrow" && " · " + pretty(shift(today,1))}</h3> : null}
        <p>{m.status === "stale" ? "These tasks changed. Ask again for a fresh preview." : m.status === "dismissed" ? "No changes made." :
          m.status === "applied" ? "Updated " + m.sources.length + (m.sources.length === 1 ? " task." : " tasks.") :
          m.status === "undone" ? "Changes undone." : m.answer}</p>
        {m.sources.length > 0 && <div className="ask-sources">
          {m.sources.map(s => {
            const task = s.kind === "task" ? data.tasks.find(t => t.id === s.item.id) : undefined;
            const item = task || (s.kind === "note" && data.notes.find(n => n.id === s.item.id));
            const Icon = s.kind === "note" ? FileText : task?.completed ? CircleCheck : Circle;
            return <button key={s.kind + s.item.id} disabled={!item} onClick={() => inspect(s)}>
              <Icon size={16}/><span>{item ? item.title : "Item removed"}
                {item && <small>{task ? (task.completed ? "Done" : task.owner || "Unassigned") + " · " : ""}
                  {withTime(pretty(item.date, item.date.slice(0,4) === today.slice(0,4) ? undefined : { day: "numeric", month: "short", year: "numeric" }),item.time)}</small>}
              </span><ArrowUpRight size={15}/>
            </button>;
          })}
        </div>}
        {m.operation && !m.status && <div className="ask-actions">
          <button className="primary" onClick={() => act(m)}><Check size={15}/>Apply</button>
          <button className="secondary" onClick={() => setMessages(items => items.map(item => item === m ? {...item,status:"dismissed"} : item))}>Dismiss</button>
        </div>}
        {m.status === "applied" && <button className="small-link" onClick={() => act(m,true)}><RotateCcw size={14}/>Undo</button>}
        {m.error && <button className="small-link" disabled={!!waiting} onClick={() => ask(m.question)}>Retry</button>}
      </div>)}
      {waiting && <div className="ask-turn">
        <p className="ask-user">{waiting}</p>
        <div className="ask-name"><MiraFace/>Checking this view<span className="ask-wait">•••</span></div>
      </div>}
    </div>
    <form className="ask-footer" onSubmit={e => { e.preventDefault(); void ask(question); }}>
      <div>
        <textarea aria-label="Ask Mira" ref={input} rows={1} maxLength={600} placeholder="Ask about this view…" value={question}
          onChange={e => write(e.target.value)} onKeyDown={e => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(question); }
          }}/>
        {waiting ? <button type="button" aria-label="Stop response" onClick={stop}><Square size={15} fill="currentColor"/></button> :
          <button aria-label="Send question" disabled={!question.trim()}><ArrowUp size={19}/></button>}
      </div>
      <small>Asking shares relevant items from this view with the AI service.</small>
    </form>
  </>;

  return <>
    {!expanded && <button ref={trigger} className="ask-launch" aria-label="Ask Mira" onClick={() => show(true)}>
      {hint && <span className="ask-tip">Hey, ask me anything</span>}<MiraFace/>
    </button>}
    {wide && expanded && <aside aria-label="Ask Mira" className="ask-panel dock" onKeyDown={e => { if (e.key === "Escape") close(); }}>{panel}</aside>}
    {!wide && <Dialog.Root open={expanded} onOpenChange={next => { if (!next) close(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="scrim ask-overlay"/>
        <Dialog.Content aria-describedby={undefined} className="ask-panel drawer-chat" onOpenAutoFocus={e => e.preventDefault()}>
          <Dialog.Title className="visually-hidden">Ask Mira</Dialog.Title>
          {panel}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>}
  </>;
}
