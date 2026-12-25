import { useEffect, useRef, useState } from "react";
import { ArrowRight, CalendarDays, Check, UserRound } from "lucide-react";
import { pretty, shift } from "@/lib/organiser";
import type { Questions, RequestDraft, Review } from "@/lib/analysis";

const fullDay = (date: string) => pretty(date, { weekday: "short", day: "numeric", month: "short", year: "numeric" });

export function Clarification({ prompt, request, resume, finish }: {
  prompt: Questions;
  request: RequestDraft;
  resume: (date: string) => void;
  finish: (review: Review) => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const [date, choose] = useState(prompt.type === "clarify" ? prompt.dates[0] || request.date : request.date);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  useEffect(() => { heading.current?.focus(); }, []);
  const pickingDate = prompt.type === "clarify";

  function submit() {
    if (pickingDate) return resume(date);
    // Bind each correction to its verified source and task id, never to a similar title.
    const checks = { ...prompt.review.checks };
    const tasks = prompt.review.tasks.map(task => {
      const patch = { ...task };
      if (!task.excerpt || !request.text.includes(task.excerpt)) return task;
      prompt.fields.forEach(({ taskId, field }, i) => {
        const answer = answers[i]?.trim();
        if (task.id !== taskId || !answer) return;
        if (field === "owner") patch.owner = answer;
        else patch.date = answer;
      });
      const answered = prompt.fields.every(({ taskId }, i) => taskId !== task.id || answers[i]?.trim());
      if (answered && (patch.owner !== task.owner || patch.date !== task.date)) {
        checks[task.id] = "Updated with your answer. The original quote is unchanged.";
      }
      return patch;
    });
    finish({ ...prompt.review, tasks, checks });
  }

  return <form className="clarification" onSubmit={event => { event.preventDefault(); submit(); }}>
    <h2 id="agent-title" tabIndex={-1} ref={heading}>
      {pickingDate ? "When was this meeting?" : "A quick check before review"}
    </h2>
    <p>{pickingDate
      ? prompt.dates.length ? "I found different dates. Which one should I use for the deadlines?" : "The note uses relative dates. I’ll use the meeting date to work out the deadlines."
      : "These details are unclear in the note. Answer what you know or leave them open."}</p>
    <div className="question-card">
      {pickingDate ? <>
        {prompt.excerpt && <blockquote>{prompt.excerpt}</blockquote>}
        <label><span><CalendarDays size={16}/>Meeting date</span>
          <input type="date" required value={date} onChange={event => choose(event.target.value)}/>
        </label>
        <div className="answer-options">
          {(prompt.dates.length ? Array.from(new Set([...prompt.dates, request.date])) : [request.date, shift(request.date, -1)]).map(day =>
            <button key={day} type="button" aria-pressed={date === day} onClick={() => choose(day)}>
              {date === day && <Check size={14}/>}{prompt.dates.length ? fullDay(day) : day === request.date ? "Today" : "Yesterday"}
            </button>)}
        </div>
      </> : prompt.fields.map(({ field, taskId }, i) => {
        const task = prompt.review.tasks.find(item => item.id === taskId)!;
        const owner = field === "owner";
        const change = (value: string) => setAnswers(previous => ({ ...previous, [i]: value }));
        return <section key={taskId + field}>
          <label htmlFor={"answer-" + i}><span>{owner ? <UserRound size={16}/> : <CalendarDays size={16}/>}
            {owner ? "Who will handle this?" : "When is this due?"}</span></label>
          <strong>{task.title}</strong>
          <blockquote>{task.excerpt}</blockquote>
          <input id={"answer-" + i} type={owner ? "text" : "date"} value={answers[i] || ""}
            placeholder={owner ? "Leave unassigned" : undefined} maxLength={80} onChange={e => change(e.target.value)}/>
          {owner && prompt.people.length > 0 && <div className="answer-options">
            {prompt.people.slice(0, 5).map(person => <button key={person} type="button"
              aria-pressed={answers[i] === person} onClick={() => change(answers[i] === person ? "" : person)}>
              {answers[i] === person && <Check size={14}/>}{person}
            </button>)}
          </div>}
        </section>;
      })}
      <footer>
        <button type="button" className="small-link" onClick={() => pickingDate ? resume(request.date) : finish(prompt.review)}>
          {pickingDate ? "Skip · use " + pretty(request.date, { day: "numeric", month: "short", year: "numeric" }) : "Skip and review"}
        </button>
        <button className="primary">{pickingDate ? "Continue analysis" : "Review answers"}<ArrowRight size={16}/></button>
      </footer>
    </div>
  </form>;
}
