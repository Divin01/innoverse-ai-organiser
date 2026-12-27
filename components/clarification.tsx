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
  // Start from the day Mira finds likeliest, never from the day the note was pasted.
  const [date, choose] = useState(prompt.type === "clarify" ? prompt.dates[0] || request.date : prompt.review.note.date);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  useEffect(() => { heading.current?.focus(); }, []);
  const pickingDate = prompt.type === "clarify";
  const day = pickingDate ? undefined : prompt.day;
  const count = pickingDate ? 1 : prompt.fields.length + (day ? 1 : 0);
  const changed = !pickingDate && (date !== prompt.review.note.date || Object.values(answers).some(value => value.trim()));

  function submit() {
    if (pickingDate) return resume(date);
    // The answers go back to Mira, which works out what else they change.
    if (changed) reply(answerQuestions(prompt, answers, date));
    else finish(prompt.review);
  }

  return <form className="clarification" onSubmit={event => { event.preventDefault(); submit(); }}>
    <h2 id="agent-title" tabIndex={-1} ref={heading}>
      {pickingDate || (day && count === 1) ? "When was this meeting?" : prompt.round > 1 ? "One more thing" : "I need your help with " + (count === 1 ? "one detail" : count + " details")}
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
      </> : <>
        {day && <section>
          <label htmlFor="meeting-day"><span><CalendarDays size={16}/>{count === 1 ? "Pick the right day" : "When was this meeting?"}</span></label>
          <p className="question-why">{day.why}</p>
          {day.decides && <p className="question-why">Depends on it: {day.decides}</p>}
          <DatePicker id="meeting-day" label="Meeting date" hideLabel value={date} onChange={choose}/>
          <div className="answer-options">
            {(day.options.length > 1 ? day.options : [request.date, shift(request.date, -1)]).map(option =>
              <button key={option} type="button" aria-pressed={date === option} onClick={() => choose(option)}>
                {date === option && <Check size={14}/>}{fullDay(option)}
              </button>)}
          </div>
        </section>}
        {prompt.fields.map(({ field, taskId, question, why, options }, i) => {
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
      </>}
      <footer>
        <button type="button" className="small-link" onClick={() => pickingDate ? resume(request.date) : finish(prompt.review)}>
          {pickingDate ? (prompt.reason ? "Keep " : "Skip · use ") + pretty(request.date, { day: "numeric", month: "short", year: "numeric" }) : "Skip and review"}
        </button>
        <button className="primary">{pickingDate ? "Continue analysis" : changed || !day ? "Send to Mira" : "Continue"}<ArrowRight size={16}/></button>
      </footer>
    </div>
  </form>;
}
