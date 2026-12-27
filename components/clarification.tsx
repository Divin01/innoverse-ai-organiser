import { useEffect, useRef, useState } from "react";
import { ArrowRight, CalendarDays, Check, MessageCircleQuestion, UserRound } from "lucide-react";
import { DatePicker } from "./date-picker";
import { pretty, shift } from "@/lib/organiser";
import { answerQuestions } from "@/lib/answers";
import type { Questions, Reply, RequestDraft, Review } from "@/lib/analysis";

const fullDay = (date: string) => pretty(date, { weekday: "short", day: "numeric", month: "short", year: "numeric" });

export function Clarification({ prompt, request, resume, reply, finish }: {
  prompt: Questions;
  request: RequestDraft;
  resume: (date: string) => void;
  reply: (value: Reply) => void;
  finish: (review: Review) => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const [date, choose] = useState(prompt.type === "clarify" ? prompt.dates[0] || request.date : request.date);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  useEffect(() => { heading.current?.focus(); }, []);
  const pickingDate = prompt.type === "clarify";

  function submit() {
    if (pickingDate) return resume(date);
    // The answers go back to Mira, which works out what else they change.
    if (Object.values(answers).some(value => value.trim())) reply(answerQuestions(prompt, answers));
    else finish(prompt.review);
  }

  return <form className="clarification" onSubmit={event => { event.preventDefault(); submit(); }}>
    <h2 id="agent-title" tabIndex={-1} ref={heading}>
      {pickingDate ? "When was this meeting?" : prompt.round > 1 ? "One more thing" : "I need your help with " + (prompt.fields.length === 1 ? "one detail" : prompt.fields.length + " details")}
    </h2>
    <p>{pickingDate
      ? prompt.reason ?? (prompt.dates.length ? "I found different dates. Which one should I use for the deadlines?" : "The note uses relative dates. I’ll use the meeting date to work out the deadlines.")
      : "I reread the note and couldn’t settle this myself. I’ll rethink the draft with what you tell me."}</p>
    <div className="question-card">
      {pickingDate ? <>
        {prompt.excerpt && <blockquote>{prompt.excerpt}</blockquote>}
        <DatePicker label="Meeting date" value={date} onChange={choose}/>
        <div className="answer-options">
          {(prompt.dates.length ? Array.from(new Set([...prompt.dates, request.date])) : [request.date, shift(request.date, -1)]).map(day =>
            <button key={day} type="button" aria-pressed={date === day} onClick={() => choose(day)}>
              {date === day && <Check size={14}/>}{prompt.dates.length ? fullDay(day) : day === request.date ? "Today" : "Yesterday"}
            </button>)}
        </div>
      </> : prompt.fields.map(({ field, taskId, question, why, options }, i) => {
        const task = prompt.review.tasks.find(item => item.id === taskId)!;
        const change = (value: string) => setAnswers(previous => ({ ...previous, [i]: value }));
        const choices = Array.from(new Set(field === "owner" ? [...options, ...prompt.people] : options)).slice(0, 5);
        const Icon = field === "owner" ? UserRound : field === "deadline" ? CalendarDays : MessageCircleQuestion;
        return <section key={taskId + field}>
          <label htmlFor={"answer-" + i}><span><Icon size={16}/>{question}</span></label>
          <strong>{task.title}</strong>
          {why && <p className="question-why">{why}</p>}
          {task.excerpt && <blockquote>{task.excerpt}</blockquote>}
          {field === "deadline" ?
            <DatePicker id={"answer-" + i} label="Due date" optional hideLabel value={answers[i] || ""} onChange={change}/> :
            <input id={"answer-" + i} type="text" value={answers[i] || ""} placeholder={field === "owner" ? "Leave unassigned" : "Tell Mira what was agreed"}
              maxLength={field === "owner" ? 80 : 500} onChange={e => change(e.target.value)}/>}
          {choices.length > 0 && <div className="answer-options">
            {choices.map(choice => <button key={choice} type="button"
              aria-pressed={answers[i] === choice} onClick={() => change(answers[i] === choice ? "" : choice)}>
              {answers[i] === choice && <Check size={14}/>}{field === "deadline" ? fullDay(choice) : choice}
            </button>)}
          </div>}
        </section>;
      })}
      <footer>
        <button type="button" className="small-link" onClick={() => pickingDate ? resume(request.date) : finish(prompt.review)}>
          {pickingDate ? (prompt.reason ? "Keep " : "Skip · use ") + pretty(request.date, { day: "numeric", month: "short", year: "numeric" }) : "Skip and review"}
        </button>
        <button className="primary">{pickingDate ? "Continue analysis" : "Send to Mira"}<ArrowRight size={16}/></button>
      </footer>
    </div>
  </form>;
}
