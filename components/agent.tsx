import { useCallback, useEffect, useRef, useState } from "react";
import { CalendarDays, Check, FileText, ListChecks, MessagesSquare, RotateCw, ScanSearch, ShieldCheck, X } from "lucide-react";
import { toast } from "sonner";
import { analyse, type Questions, type Reply, type RequestDraft, type Review, type Thought } from "@/lib/analysis";
import { draftNote, pretty, withTime } from "@/lib/organiser";
import { advance, begin, type Steps } from "@/lib/progress";
import { useWorkspace } from "./context";
import { Clarification, DayQuestion } from "./clarification";

const errors: Record<string, string> = {
  offline: "The analysis service is offline. Check your connection or start Mira’s Python server.",
  setup: "Cloud analysis is unavailable. You can still create a draft on this device.",
  busy: "Mira is busy. Wait a moment and try again.",
  invalid: "Some suggestions couldn’t be verified against the note. Try again or split it into shorter sections.",
  input: "Check the note date and time and keep the text under 50,000 characters.",
  timeout: "Analysis took longer than expected. Try again or use a shorter note.",
  blocked: "Mira couldn’t process this note. Check the text and try again.",
  interrupted: "The connection closed before the analysis finished. Please try again.",
};

const labels = [
  { icon: CalendarDays, label: "Work out the day of the meeting" },
  { icon: ScanSearch, label: "Read the note line by line" },
  { icon: ListChecks, label: "Identify action items" },
  { icon: ShieldCheck, label: "Check for missed tasks and deadlines" },
];

function MiraOrb() {
  return <div className="mira-orb" aria-hidden>
    <div className="orb-halo"/>
    <div className="orb-core">
      <div className="orb-wave"/><div className="orb-wave"/><div className="orb-wave"/>
      <svg viewBox="0 0 80 80" fill="white">
        <path d="M40 4C44 29 51 36 76 40C51 44 44 51 40 76C36 51 29 44 4 40C29 36 36 29 40 4Z"/>
      </svg>
    </div>
    <div className="orb-stars"><i/><i/><i/><i/></div>
  </div>;
}

function Activity({ steps, day, ready }: { steps: Steps; day: string; ready: boolean }) {
  const { found, summary, count, doing } = steps;
  const current = ready ? labels.length : steps.current;
  const results = [current > 0 && day, found > 0 && found + (found === 1 ? " piece" : " pieces") + " of work mentioned", summary];
  return <ol className="activity" aria-label="Analysis steps">
    {labels.map(({ label, icon: Icon }, i) => {
      const status = i < current ? "done" : i === current ? "current" : "pending";
      const detail = results[i] || (i === current && doing);
      return <li key={label} data-step={status} aria-current={i === current ? "step" : undefined}>
        <span className="step-symbol">{i < current ? <Check size={16}/> : <Icon size={17}/>}</span>
        {/* The number of findings changes several times per second, so it is not announced. */}
        <div>{label}{detail && <p aria-live={i === 1 ? "off" : undefined}>{detail}</p>}</div>
        {i === 2 && count > 0 && <b>{count}</b>}
        {i === current && <span className="step-pulse" aria-hidden><i/><i/><i/></span>}
      </li>;
    })}
  </ol>;
}

function Thoughts({ items }: { items: Thought[] }) {
  if (!items.length) return null;
  return <section className="thoughts" aria-label="Questions Mira asked itself">
    <h3><MessagesSquare size={15}/>Mira is questioning itself</h3>
    <dl>{items.slice(-2).map(({ question, answer }) => <div key={question + answer}>
      <dt>{question}</dt><dd>{answer}</dd>
    </div>)}</dl>
  </section>;
}

export function AgentScreen({ request: original }: { request: RequestDraft }) {
  const { open, project, draft: written, setAnchor, showReview } = useWorkspace();
  const [request, setRequest] = useState(original);
  const [questions, ask] = useState<Questions | null>(null);
  const [reference, setReference] = useState({ date: original.date, time: original.time });
  /** Continue with the day the reviewer chose. All other steps follow from it. */
  function resume(date: string) {
    const time = date === request.date ? request.time : "";
    setReference({ date, time });
    if (written.trim() === request.text) setAnchor({ date, time });
    const confirmed: RequestDraft = { ...request, date, time, reference: "confirmed" };
    setRequest(confirmed);
    setSteps(begin(confirmed));
    setThoughts([]);
    ask(null);
  }
  const [reply, setReply] = useState<Reply | undefined>(original.reply);
  const [thoughts, setThoughts] = useState<Thought[]>([]);
  const panel = useRef<HTMLDivElement>(null);
  // If there is a draft already, leaving returns to it.
  const previous = reply?.fallback ?? original.previous;
  const back = useCallback(() => {
    if (previous) showReview(previous);
    else open(request.fromHome ? null : { kind: "compose" });
  }, [open, previous, request.fromHome, showReview]);
  useEffect(() => { panel.current?.focus(); }, [request, reply]);
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape" && !e.defaultPrevented && !document.querySelector(".picker-dialog")) back();
    }
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [back]);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const [steps, setSteps] = useState(() => begin(original, original.reply));
  const [ready, setReady] = useState<Review | null>(null);
  const words = request.text.split(/\s+/).length;

  useEffect(() => {
    if (!ready) return;
    // Show the completed steps briefly before the review opens.
    const transition = window.setTimeout(() => showReview(ready), window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 180);
    return () => window.clearTimeout(transition);
  }, [ready, showReview]);

  useEffect(() => {
    const stop = new AbortController();
    const timeout = AbortSignal.timeout(65000);
    const signal = AbortSignal.any([stop.signal, timeout]);
    // Wait for the mount to complete, including the extra cleanup of React's development mode.
    queueMicrotask(async () => {
      if (signal.aborted) return;
      try {
        const next = await analyse(request, signal, event => {
          if (signal.aborted) return;
          setSteps(steps => advance(steps, event));
          if (event.type === "reference") setReference({ date: event.date, time: event.time });
          if (event.type === "thinking") setThoughts(items => [...items, event]);
          // After a retry, the reasoning of the previous attempt is no longer valid.
          if (event.type === "retry") setThoughts([]);
        }, reply);
        if (signal.aborted) return;
        if ("kind" in next) setReady(next);
        else ask(next);
      } catch (cause) {
        if (stop.signal.aborted) return;
        // If the request fails, the answers are applied to the existing draft. A corrected
        // meeting day affects other deadlines, so in that case the user can try again.
        if (reply && reply.date === reply.fallback.note.date) {
          toast("Mira couldn’t rethink the draft. Your answers are in it.");
          setReady(reply.fallback);
          return;
        }
        const code = timeout.aborted ? "timeout" : cause instanceof Error ? cause.message : "";
        setError(errors[code] ?? "Mira couldn’t finish the analysis. Please try again.");
      }
    });
    return () => stop.abort();
  }, [request, attempt, reply]);

  return <div className="agent-screen" ref={panel} tabIndex={-1} role="region" aria-labelledby="agent-title">
        <div className="agent-top">
          <span className="analysis-context"><FileText size={17}/>{project?.name || "New note"}</span>
          {ready ? <button className="secondary" onClick={() => showReview(ready)}>Review now</button>
            : <button className="secondary" onClick={back}><X size={16}/>{!error ? "Cancel" : previous ? "Back to draft" : "Back to note"}</button>}
        </div>
        <div className="agent-body">
          <div className={"agent-centre" + (questions ? " has-questions" : "")}>
            <MiraOrb/>
            {questions?.type === "clarify" ? <DayQuestion prompt={questions} request={request} resume={resume}/> :
            questions ? <Clarification prompt={questions}
              reply={value => {
                setSteps(begin(request, value));
                setThoughts([]);
                ask(null);
                setReply(value);
              }}
              finish={review => { ask(null); showReview(review); }}/> : <>
            <h2 id="agent-title">{error ? "Your note is still here" : ready ? "Ready for review" : reply ? "Thinking it through again" : "Organising your note"}</h2>
            {error ? <div className="agent-failure">
              <p role="alert">{error}</p>
              <div>
                <button className="secondary" onClick={() => showReview({
                  kind: "review", source: "Local", fromHome: request.fromHome,
                  ...draftNote(request.text, reference.date, request.projectId, reference.time || undefined),
                })}>Create on-device draft</button>
                <button className="primary" onClick={() => {
                  setSteps(begin(request, reply));
                  setThoughts([]);
                  setError("");
                  setAttempt(n => n + 1);
                }}><RotateCw size={16}/>Try again</button>
              </div>
            </div> : <>
              <p className="agent-meta">{words.toLocaleString()} {words === 1 ? "word" : "words"}</p>
              <div role="status" aria-live="polite"><Activity steps={steps} ready={!!ready}
                day={withTime(pretty(reference.date, { weekday: "long", day: "numeric", month: "long", year: "numeric" }), reference.time)}/></div>
              <Thoughts items={thoughts}/>
              <p className="agent-hint">You’ll review everything before it’s saved.</p>
            </>}
            </>}
          </div>
        </div>
      </div>;
}
