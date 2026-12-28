import { useEffect, useEffectEvent, useState } from "react";
import { MessagesSquare, RotateCcw, Trash2 } from "lucide-react";
import { byDay, type Chat } from "@/lib/chats";
import { timeKey } from "@/lib/organiser";
import { useWorkspace } from "./context";
import { Empty, IconButton } from "./ui";

type Listed = { chats: Chat[]; more: boolean };

/** Every conversation of this profile, to look back at, continue or delete. */
export function PastChats({ current, list, open, remove }: {
  current?: string; list: (before?: string) => Promise<Listed>; open: (id: string) => Promise<void>; remove: (id?: string) => Promise<void>;
}) {
  const { today } = useWorkspace();
  const load = useEffectEvent(list);
  const [found, setFound] = useState<Listed | "failed" | null>(null);
  const [attempt, setAttempt] = useState(0);
  // A deletion waits here for its second click: the name of a chat, or "all".
  const [asking, ask] = useState("");
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");

  useEffect(() => {
    let active = true;
    load().then(newest => { if (active) setFound(newest); }, () => { if (active) setFound("failed"); });
    return () => { active = false; };
  }, [attempt]);

  /** One thing at a time. If it fails, the list stays as it is and says so. */
  async function run(name: string, work: () => Promise<void>, failure: string) {
    setBusy(name);
    setProblem("");
    try { await work(); } catch { setProblem(failure + " Try again in a moment."); }
    setBusy("");
  }

  if (!found) return <div className="ask-body past-chats"><p className="subtle" role="status">Opening your chats…</p></div>;
  if (found === "failed") return <div className="ask-body past-chats"><div className="empty" role="alert">
    <MessagesSquare size={26}/><h3>Your chats couldn’t be opened</h3><p>They are still saved. Firebase just didn’t answer.</p>
    <button className="secondary" onClick={() => { setFound(null); setAttempt(attempt + 1); }}><RotateCcw size={16}/>Try again</button>
  </div></div>;
  const { chats, more } = found;
  if (!chats.length) return <div className="ask-body past-chats">
    <Empty icon={MessagesSquare} title="No past chats yet" hint="What you ask Mira in this profile is kept here, together with every change you confirmed."/>
  </div>;

  const confirmation = (name: string, text: string, work: () => Promise<void>, failure: string) =>
    <div className="past-confirm" role="alertdialog" aria-label={text}>
      <p>{text}</p>
      <button autoFocus disabled={!!busy} onClick={() => ask("")}>Keep</button>
      <button className="danger" disabled={!!busy} onClick={() => run(name, async () => { await work(); ask(""); }, failure)}>{busy === name ? "Deleting…" : "Delete"}</button>
    </div>;

  return <div className="ask-body past-chats" aria-busy={!!busy}>
    {problem && <p className="ask-problem" role="alert">{problem}</p>}
    {byDay(chats, today).map(([day, rows]) => <section key={day}>
      <h3>{day}</h3>
      <ul>{rows.map(chat => <li key={chat.id}>
        {asking === chat.id ? confirmation(chat.id, "Delete this chat for good?", async () => {
          await remove(chat.id);
          setFound({ more, chats: chats.filter(c => c.id !== chat.id) });
        }, "This chat couldn’t be deleted.") : <>
          <button className="past-open" disabled={!!busy} title={chat.title}
            onClick={() => run(chat.id, () => open(chat.id), "This chat couldn’t be opened.")}>
            <strong>{chat.title}</strong>
            <small>{busy === chat.id ? "Opening…" : (chat.id === current ? "Open now" : timeKey(new Date(chat.updated))) + " · " + chat.total + (chat.total === 1 ? " question" : " questions")}</small>
          </button>
          <IconButton icon={Trash2} size={16} label={"Delete chat: " + chat.title} disabled={!!busy} onClick={() => { setProblem(""); ask(chat.id); }}/>
        </>}
      </li>)}</ul>
    </section>)}
    <div className="past-more">
      {more && <button className="secondary" disabled={!!busy} onClick={() => run("more", async () => {
        const older = await list(chats.at(-1)!.updated);
        setFound({ more: older.more, chats: [...chats, ...older.chats] });
      }, "Older chats couldn’t be loaded.")}>{busy === "more" ? "Loading…" : "Show older chats"}</button>}
      {asking === "all" ? confirmation("all", "Delete every chat of this profile for good?", async () => {
        await remove();
        setFound({ more: false, chats: [] });
      }, "Your chats couldn’t be deleted.") : <button className="small-link danger" disabled={!!busy} onClick={() => { setProblem(""); ask("all"); }}><Trash2 size={15}/>Delete all chats</button>}
    </div>
  </div>;
}
