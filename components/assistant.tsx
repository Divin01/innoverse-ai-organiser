import { useEffect, useEffectEvent, useRef, useState, useSyncExternalStore } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { ArrowLeft, ArrowUp, ArrowUpRight, Check, Circle, CircleCheck, Copy, FileText, History, ListChecks, Pencil, Plus, RotateCcw, Sparkles, Square, SquarePen, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { applyPlan, askMira, describe, isDestructive, isEmpty, makePlan, snapshot, stamp, type Command, type Plan, type Reply, type Show, type Turn } from "@/lib/assistant";
import { chatKey, listChats, moment, readChat, recorder, type Kept } from "@/lib/chats";
import { dateKey, isOverdue, onScreen, pretty, relative, timeKey, withTime, type Screen } from "@/lib/organiser";
import { isOff } from "./backup";
import { useWorkspace } from "./context";
import { DownloadNote } from "./download";
import { PastChats } from "./history";
import { IconButton } from "./ui";

/** What is kept for later, and what only works while this page is open. */
type Message = Kept & {
  error?: boolean; choices: string[]; plan?: Plan; problem?: string;
  // Set until it has been opened, for example while a form was in the way.
  show?: Show | null; organise?: Reply["organise"];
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
const pages: Partial<Record<Show["open"], Screen>> = { home: "Home", tasks: "My tasks", notes: "Notes", calendar: "Calendar", project: "Project" };
const icons = { add: Plus, edit: Pencil, delete: Trash2 };
const LISTED = 8;
const dayOf = (message: Kept) => dateKey(new Date(message.at));

function confirmLabel({ command, ...plan }: Plan, rows: Kept["changes"]) {
  const labels: Partial<Record<Command["action"], string>> = {
    clear_workspace: "Clear workspace", delete_sync: "Delete from Firebase", delete_chats: "Delete all chats",
    use_cloud_copy: "Replace browser version", keep_browser_copy: "Replace Firebase version",
  };
  if (command) return labels[command.action] ?? "Confirm";
  if (rows.every(row => row.kind === "delete")) return "Delete" + (rows.length > 1 ? " " + rows.length + " items" : "");
  return "Confirm" + (rows.length > 1 ? " " + rows.length + " changes" : "") + (isDestructive(plan) ? ", including deletions" : "");
}

function PlanCard({ message, confirm, dismiss, undo, again }: {
  message: Message; confirm: () => Promise<void>; dismiss: () => void; undo: () => void; again: () => void;
}) {
  const [all, showAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const { plan, changes: rows, status, problem } = message;
  if (!plan && !rows.length) return null;
  // In a chat from the past the words remain, but not the plan itself.
  const outcome = {
    waiting: "Never confirmed. Nothing changed.", applied: "Done", dismissed: "Dismissed. Nothing changed.", undone: "Undone. Everything is back as it was.",
    replaced: "Replaced by a newer plan.", stale: "Something in this plan has changed since, so nothing was saved.",
  }[status || "waiting"];
  return <section className="ask-plan" data-status={status} aria-label="Planned changes">
    <ul>{(all ? rows : rows.slice(0, LISTED)).map((row, i) => {
      const Icon = icons[row.kind];
      return <li key={i} data-kind={row.kind}>
        <span className="plan-icon"><Icon size={14}/></span>
        <div><small>{row.label}</small><strong>{row.title}</strong>
          {row.lines.map(line => <p key={line}>{line}</p>)}
        </div>
      </li>;
    })}</ul>
    {!all && rows.length > LISTED && <button className="small-link" onClick={() => showAll(true)}>Show {rows.length - LISTED} more</button>}
    <div className="ask-actions">
      {status === "waiting" && plan ? <>
        <button className={"primary" + (isDestructive(plan) ? " risky" : "")} disabled={busy} onClick={async () => {
          setBusy(true);
          await confirm();
          setBusy(false);
        }}><Check size={15}/>{confirmLabel(plan, rows)}</button>
        <button className="secondary" disabled={busy} onClick={dismiss}>Dismiss</button>
      </> : <>
        <span role="status">{status === "applied" && <CircleCheck size={16}/>}{outcome}</span>
        {status === "applied" && plan && !plan.command && <button className="small-link" onClick={undo}><RotateCcw size={14}/>Undo</button>}
        {(status === "stale" || status === "waiting") && <button className="small-link" onClick={again}><RotateCcw size={14}/>Plan again</button>}
      </>}
    </div>
    {problem && <p className="ask-problem" role="alert">{problem}</p>}
  </section>;
}

export function Assistant() {
  const workspace = useWorkspace();
  const { data, today, clock, screen, project, view, profiles, backup, editTask, viewNote } = workspace;
  // A reply can arrive after the page has moved on, so act on what is there by then.
  const latest = useRef(workspace);
  const wide = useSyncExternalStore(subscribe, isWide, () => false);
  const [expanded, setExpanded] = useState(false);
  const [hint, setHint] = useState(true);
  const [messages, setMessages] = useState<Message[]>([]);
  // The same list for code that runs between two renders. Only revise and begin change it.
  const history = useRef(messages);
  const book = useRef<ReturnType<typeof recorder> | null>(null);
  const [unsaved, setUnsaved] = useState(false);
  const [past, setPast] = useState(false);
  useEffect(() => { latest.current = workspace; });
  const [question, write] = useState("");
  const [waiting, setWaiting] = useState<{ prompt: string; step: string } | null>(null);
  const request = useRef<AbortController | null>(null);
  const transcript = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  const { tasks, notes } = onScreen(data, screen, project?.id ?? "", view, today);
  const open = tasks.filter(t => !t.completed);
  const late = open.filter(t => isOverdue(t, today, clock));
  const detail = screen === "Home" ? "Today" : screen === "Notes" ? view.noteSort : screen === "Calendar"
    ? pretty(view.day || today, { weekday: "short", day: "numeric", month: "short", year: "numeric" }) : view.filter + " tasks";
  const label = (project?.name ?? screen) + " · " + detail;
  const blank = !data.tasks.length && !data.notes.length;
  const suggestions = blank ? ["Add a task for tomorrow", "Create a new project", "What can you do for me?"] : [
    screen === "Notes" ? "Summarise my latest notes" : screen === "Project" ? "Give me a project update"
      : screen === "Calendar" ? "What’s scheduled for this day?" : "What should I focus on first?",
    late.length ? "Move " + (late.length > 1 ? "the " + late.length + " overdue tasks" : "the overdue task") + " to tomorrow"
      : open.some(t => !t.owner) ? "Which tasks still need an owner?" : "Add a task for tomorrow",
    screen === "Notes" ? "What decisions were made?" : open.some(t => !t.pinned) ? "Pin my most urgent task" : "Create a new project",
  ];

  useEffect(() => {
    const timer = window.setTimeout(() => setHint(false), 6500);
    return () => { window.clearTimeout(timer); request.current?.abort(); };
  }, []);
  useEffect(() => {
    const area = transcript.current;
    if (expanded && area) area.scrollTop = area.scrollHeight;
  }, [messages, waiting, expanded, wide, past]);
  useEffect(() => {
    if (expanded && wide && !past) input.current?.focus();
  }, [expanded, wide, past]);
  const saveAgain = useEffectEvent(record);
  const behind = unsaved && backup.chats;
  useEffect(() => {
    // What was said before Firebase answered.
    if (backup.chats) saveAgain();
  }, [backup.chats]);
  const stopping = backup.state.mode === "deleting";
  useEffect(() => {
    if (!stopping) return;
    // A message may still be on its way. This deletion waits for it, so that none stays behind.
    book.current?.forget().catch(() => {});
    book.current = null;
  }, [stopping]);
  useEffect(() => {
    if (!behind) return;
    const timer = window.setInterval(() => saveAgain(), 15000);
    return () => window.clearInterval(timer);
  }, [behind]);

  function stop() {
    request.current?.abort();
    request.current = null;
    setWaiting(null);
  }
  function show() {
    setHint(false);
    setExpanded(true);
  }
  function close() {
    stop();
    setHint(false);
    setExpanded(false);
    setPast(false);
    requestAnimationFrame(() => trigger.current?.focus({ preventScroll: true }));
  }
  function inspect({ kind, id }: { kind?: "task" | "note"; id?: string }, editing = false) {
    const { data, open } = latest.current;
    const task = kind === "task" && data.tasks.find(t => t.id === id);
    const note = kind === "note" && data.notes.find(n => n.id === id);
    if (task) editTask(task, editing);
    else if (note && editing) open({ kind: "note", note, editing });
    else if (note) viewNote(note);
  }
  function follow(target: Show) {
    const { navigate, open, screen, project, setCompact } = latest.current;
    if (target.open === "past chats") return setPast(true);
    if (target.open === "new chat") { begin(); return setPast(false); }
    if (!wide) close();
    if (target.sidebar) setCompact(target.sidebar === "collapsed");
    if (target.open === "item") return inspect(target, target.edit);
    if (target.open === "new note") return open({ kind: "compose" });
    if (target.open === "search" || target.open === "notifications" || target.open === "settings" || target.open === "help") return open({ kind: target.open });
    const { filter, sort, day, layout } = target;
    const noteSort = sort === "Recently added" || sort === "Note date" || sort === "Title" ? sort : undefined;
    const page = pages[target.open] ?? screen;
    navigate(page, target.open === "project" ? target.project : target.open === "here" ? project?.id : "", {
      ...(filter && { filter }), ...(noteSort ? { noteSort } : sort && { sort }), ...(day && { day }), ...(layout && { list: layout === "list" }),
    });
  }
  function organise({ text, date, time, project: folder }: NonNullable<Reply["organise"]>) {
    const { open, project, today, clock } = latest.current;
    if (!wide) close();
    open({ kind: "organise", text, date: date || today, time: time || (date ? "" : clock), reference: date ? "selected" : "auto",
      projectId: folder || project?.id || "", fromHome: true });
  }

  const chats = () => book.current ??= recorder(latest.current.profiles.current.id);
  /** A chat has the name of its first message. */
  const chatId = () => history.current.find(m => !m.error)?.id;
  /** Keep the conversation in Firebase, so the person can look back at it. */
  function record() {
    // Another tab may have stopped saving in the meantime.
    if (!latest.current.backup.chats || isOff(latest.current.profiles.current.id)) return;
    chats().keep(history.current.filter(m => !m.error)).then(() => setUnsaved(false), () => setUnsaved(true));
  }
  function revise(change: (items: Message[]) => Message[]) {
    history.current = change(history.current);
    setMessages(history.current);
    record();
  }
  function patch(id: string, change: Partial<Message>) {
    revise(items => items.map(m => m.id === id ? { ...m, ...change } : m));
  }
  /** Leave this conversation, for an empty one or for one from the past. */
  function begin(items: Message[] = []) {
    stop();
    history.current = items;
    setMessages(items);
  }
  async function listed(before?: string) {
    // The newest message may still be on its way.
    await chats().keep([]).catch(() => {});
    return listChats(profiles.current.id, before);
  }
  async function reopen(id: string) {
    // The one that is open already still has working buttons.
    if (id !== chatId()) {
      const found = await readChat(profiles.current.id, id);
      chats().known(found);
      begin(found.map(m => ({ ...m, choices: [] })));
    }
    setPast(false);
  }

  /** Returns why it can't be done, with the same limits as Settings. */
  async function runCommand({ action, name = "" }: Command): Promise<string | void> {
    const { backup, profiles, data, clear, addStarter } = latest.current;
    const mode = backup.state.mode;
    if (action === "delete_chats") {
      try { return await chats().forget(); }
      catch { return "Firebase didn’t answer, so your chats are still there. Try again in a moment."; }
    }
    if (backup.pending) return "Your work is still being saved. Try again in a moment.";
    if (action === "clear_workspace") {
      if (mode === "error" || mode === "conflict") return "Settle the saving issue in Settings before clearing.";
      clear();
    } else if (action === "add_examples") addStarter();
    else if (action === "enable_sync") backup.connect();
    else if (action === "delete_sync") {
      if (mode !== "saved") return "There is no saved copy to delete.";
      backup.remove();
    } else if (action === "use_cloud_copy" || action === "keep_browser_copy") {
      if (mode !== "conflict") return "This is settled already.";
      backup.resolve(action === "use_cloud_copy");
    } else {
      const match = profiles.list.find(p => p.name.toLowerCase() === name.toLowerCase());
      if (action === "create_profile") {
        if (!name || match) return "This name is already in use.";
        profiles.create(name, data.dark);
      } else if (match) profiles.switchTo(match.id);
      else return "This profile no longer exists.";
    }
  }
  async function confirm(message: Message) {
    if (!message.plan) return;
    const { data, today, clock, update } = latest.current;
    const { command } = message.plan;
    if (command) {
      const problem = await runCommand(command);
      if (problem) return patch(message.id, { problem });
      // The messages above are deleted too. This one opens a new chat and says what happened.
      if (command.action === "delete_chats") begin(history.current.filter(m => m.id === message.id));
      return patch(message.id, { status: "applied", problem: undefined });
    }
    const plan = stamp(message.plan, today, clock);
    if (applyPlan(data, plan) === data) return patch(message.id, { status: "stale" });
    update(current => applyPlan(current, plan));
    patch(message.id, { status: "applied", plan, show: null });
    if (message.show) follow(message.show);
  }
  function undo(message: Message) {
    const { data, update } = latest.current;
    const { plan } = message;
    if (!plan) return;
    if (applyPlan(data, plan, true) === data) return patch(message.id, { problem: "These items have changed since. Undo would overwrite that, so nothing was changed." });
    update(current => applyPlan(current, plan, true));
    patch(message.id, { status: "undone", problem: undefined });
  }

  async function ask(text: string) {
    const prompt = text.trim();
    if (!prompt || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    const last = history.current.at(-1);
    const earlier: Turn[] = history.current.filter(m => !m.error).slice(-6).map(m => ({
      day: dayOf(m), question: m.question.slice(0, 1200), answer: m.answer, items: m.items.map(item => item.id),
      // A plan from an earlier visit can't be confirmed any more.
      status: m.status === "waiting" && !m.plan ? "dismissed" : m.status,
      plan: m.changes.map(row => [row.label + " “" + row.title + "”", ...row.lines].join("; ")),
    }));
    const mode = backup.state.mode;
    const now = new Date();
    const base = { id: chatKey(now), at: moment(now), page: label, question: prompt, status: "" as const, local: false, items: [], changes: [], files: [], choices: [] };
    setWaiting({ prompt, step: "" });
    write("");
    try {
      const { answer, ...reply } = await askMira({
        question: prompt, now: today + " " + clock, workspace: snapshot(data), earlier,
        confirmable: last?.status === "waiting" && !!last.plan && !last.plan.command && !isDestructive(last.plan),
        view: { screen, label, project: project?.id ?? "", day: screen === "Calendar" ? view.day || today : "", items: [...tasks, ...notes].map(item => item.id) },
        profile: profiles.current.name, profiles: profiles.list.map(p => p.name), chats: backup.chats,
        sync: backup.pending ? "busy" : mode === "saved" || mode === "conflict" || mode === "error" ? mode : "off",
      }, AbortSignal.any([controller.signal, AbortSignal.timeout(62000)]), step => {
        if (!controller.signal.aborted) setWaiting({ prompt, step });
      });
      if (controller.signal.aborted) return;
      if (reply.confirm) {
        // The buttons still work while Mira reads a typed "yes", so check what became of the plan.
        const target = history.current.find(m => m.id === last?.id && m.status === "waiting");
        revise(items => [...items, { ...base, answer: target ? answer : "That plan is no longer waiting, so I left everything as it is." }]);
        if (target) void confirm(target);
        return;
      }
      const plan = makePlan(data, reply.changes, reply.command);
      const planned = !isEmpty(plan);
      // Never close a form someone is filling in. A button waits in the chat instead.
      const free = !planned && !latest.current.editor;
      const titles = new Map([...data.tasks, ...data.notes].map(item => [item.id, item.title]));
      const message: Message = {
        ...base, answer, choices: reply.choices, files: reply.files, local: reply.local,
        items: planned ? [] : reply.items.map(item => ({ ...item, title: titles.get(item.id) ?? "" })),
        ...(planned && { plan, changes: describe(plan, data, today, profiles.current.name, backup.chats), status: "waiting" }),
        show: free ? null : reply.show, organise: free ? null : reply.organise,
      };
      revise(items => [...items.map(m => planned && m.plan && m.status === "waiting" ? { ...m, status: "replaced" as const } : m), message]);
      if (free && reply.organise) organise(reply.organise);
      else if (free && reply.show) follow(reply.show);
    } catch (cause) {
      if (controller.signal.aborted) return;
      const code = cause instanceof Error ? cause.message : "";
      revise(items => [...items, { ...base, error: true, answer:
        code === "busy" ? "I’m busy right now. Wait a moment and try again." :
        code === "large" ? "This workspace is too large for me to read. Ask about it page by page, or remove some older notes." :
        "I couldn’t finish that, and nothing was changed. Try again in a moment." }]);
    } finally {
      if (request.current === controller) { request.current = null; setWaiting(null); }
    }
  }

  const panel = past && backup.chats ? <>
    <div className="ask-header">
      <IconButton autoFocus label="Back to the chat" icon={ArrowLeft} onClick={() => setPast(false)}/>
      <div><strong>Past chats</strong><span title={profiles.current.name}>{profiles.current.name}</span></div>
      <IconButton label="Close assistant" icon={X} onClick={close}/>
    </div>
    <PastChats current={messages.find(m => !m.error)?.id} list={listed} open={reopen} remove={async id => {
      await chats().forget(id);
      if (!id || id === chatId()) begin();
    }}/>
  </> : <>
    <div className="ask-header">
      <MiraFace/>
      <div><strong>Mira</strong><span title={label}>{label}</span></div>
      {!!messages.length && <IconButton label="New chat" icon={SquarePen} onClick={() => { begin(); write(""); input.current?.focus(); }}/>}
      {backup.chats && <IconButton label="Past chats" icon={History} onClick={() => setPast(true)}/>}
      <IconButton label="Close assistant" icon={X} onClick={close}/>
    </div>
    <div className="ask-body" ref={transcript} role="log" aria-label="Conversation" aria-live="polite">
      {!messages.length && !waiting && <div className="ask-start">
        <div className="ask-portrait"><MiraFace/></div>
        <h2>What can I do for you?</h2>
        <p>Ask about your work, or tell me what to add, change, move or open. You confirm every change.</p>
        <div className="ask-prompts">
          {suggestions.map((s, i) => {
            const Icon = i === 0 ? ListChecks : i === 1 ? Sparkles : Pencil;
            return <button key={s} onClick={() => ask(s)}><Icon size={17}/>{s}<ArrowUpRight size={16}/></button>;
          })}
        </div>
        {backup.chats && <button className="small-link" onClick={() => setPast(true)}><History size={15}/>Past chats</button>}
      </div>}
      {messages.map((m, i) => <div key={m.id} className="ask-turn">
        {dayOf(m) !== (i ? dayOf(messages[i - 1]) : today) && <p className="ask-day">{relative(dayOf(m), today)}</p>}
        <p className="ask-user">{m.question.length > 400 ? m.question.slice(0, 400) + "…" : m.question}</p>
        <div className="ask-name"><MiraFace/>Mira<small><time dateTime={m.at}>{timeKey(new Date(m.at))}</time>{m.local && " · Quick lookup"}</small></div>
        <p>{m.answer}</p>
        {m.items.length > 0 && <div className="ask-sources">
          {m.items.map(source => {
            const task = source.kind === "task" ? data.tasks.find(t => t.id === source.id) : undefined;
            const item = task ?? (source.kind === "note" ? data.notes.find(n => n.id === source.id) : undefined);
            const Icon = source.kind === "note" ? FileText : task?.completed ? CircleCheck : Circle;
            return <button key={source.kind + source.id} disabled={!item} onClick={() => { if (!wide) close(); inspect(source); }}>
              <Icon size={16}/><span>{item?.title ?? (source.title || "Item")}
                {!item && <small>Removed since</small>}
                {item && <small>{task ? (task.completed ? "Done" : task.owner || "Unassigned") + " · " : ""}
                  {withTime(pretty(item.date, item.date.slice(0, 4) === today.slice(0, 4) ? undefined : { day: "numeric", month: "short", year: "numeric" }), item.time)}</small>}
              </span><ArrowUpRight size={15}/>
            </button>;
          })}
        </div>}
        {m.files.length > 0 && <div className="ask-actions">
          {m.files.map(({ note: id, format }) => {
            const note = data.notes.find(n => n.id === id);
            if (!note) return null;
            return format === "pdf" ? <DownloadNote key={id + format} note={note} tasks={data.tasks.filter(t => t.noteId === id)} project={data.projects.find(p => p.id === note.projectId)?.name}/>
              : <button key={id + format} type="button" className="small-link" onClick={async () => {
                try { await navigator.clipboard.writeText(note.text); toast.success("Note copied"); }
                catch { toast.error("Couldn’t access the clipboard. Open the note to copy it."); }
              }}><Copy size={16}/>Copy original</button>;
          })}
        </div>}
        <PlanCard message={m} confirm={() => confirm(m)} undo={() => undo(m)} dismiss={() => patch(m.id, { status: "dismissed" })} again={() => ask(m.question)}/>
        {!m.plan && (m.show || m.organise) && <button className="small-link" onClick={() => {
          patch(m.id, { show: null, organise: null });
          if (m.organise) organise(m.organise);
          else if (m.show) follow(m.show);
        }}>Open<ArrowUpRight size={15}/></button>}
        {i === messages.length - 1 && !waiting && m.choices.length > 0 && <div className="ask-choices">
          {m.choices.map(choice => <button key={choice} onClick={() => ask(choice)}>{choice}</button>)}
        </div>}
        {m.error && <button className="small-link" disabled={!!waiting} onClick={() => ask(m.question)}>Retry</button>}
      </div>)}
      {waiting && <div className="ask-turn">
        <p className="ask-user">{waiting.prompt.length > 400 ? waiting.prompt.slice(0, 400) + "…" : waiting.prompt}</p>
        <div className="ask-name"><MiraFace/>{waiting.step || "Thinking"}<span className="ask-wait">•••</span></div>
      </div>}
    </div>
    <form className="ask-footer" onSubmit={e => { e.preventDefault(); void ask(question); }}>
      <div>
        <textarea aria-label="Ask Mira" ref={input} rows={1} maxLength={20000} placeholder="Ask, or say what to do…" value={question}
          onChange={e => write(e.target.value)} onKeyDown={e => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(question); }
          }}/>
        {waiting ? <button type="button" aria-label="Stop response" onClick={stop}><Square size={15} fill="currentColor"/></button> :
          <button aria-label="Send question" disabled={!question.trim()}><ArrowUp size={19}/></button>}
      </div>
      <small role={behind ? "status" : undefined}>{behind ? "Your latest messages aren’t in your past chats yet. Mira keeps trying to save them."
        : "Relevant items are shared with the AI service. Nothing changes until you confirm."}</small>
    </form>
  </>;

  return <>
    {!expanded && screen !== "Home" && <button ref={trigger} className="ask-launch" aria-label="Ask Mira" onClick={show}>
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
