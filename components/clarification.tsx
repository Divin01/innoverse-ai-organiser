import { useEffect, useRef, useState } from "react";
import { ArrowRight, CalendarDays, Check, MessageCircleQuestion, UserRound } from "lucide-react";
import { useWorkspace } from "./context";
import { DatePicker } from "./date-picker";
import { pretty, shift } from "@/lib/organiser";
import { answerQuestions } from "@/lib/answers";
import type { DayPrompt, Details, Reply, RequestDraft, Review } from "@/lib/analysis";

const fullDay = (date: string) => pretty(date, { weekday: "short", day: "numeric", month: "short", year: "numeric" });

/** The question that comes before everything else, because all deadlines count from this day. */
export function DayQuestion({ prompt, request, resume }: {
  prompt: DayPrompt;
  request: RequestDraft;
  resume: (date: string) => void;
}) {
  const { today } = useWorkspace();
  const heading = useRef<HTMLHeadingElement>(null);
  const days = prompt.dates.length ? prompt.dates : [request.date, shift(request.date, -1)];
  // Preselect the most likely day.
  const [date, choose] = useState(days[0]);
  useEffect(() => { heading.current?.focus(); }, []);

  return <form className="clarification" onSubmit={event => { event.preventDefault(); resume(date); }}>
    <h2 id="agent-title" tabIndex={-1} ref={heading}>When was this meeting?</h2>
    <p>Every “tomorrow” and “Friday” counts from that day, so I need to be sure before I go on.</p>
    <div className="question-card">
      {prompt.excerpt && <blockquote>{prompt.excerpt}</blockquote>}
      {prompt.reason && <p className="question-why">{prompt.reason}</p>}
      {prompt.decides && <p className="question-why">Depends on it: {prompt.decides}</p>}
      <DatePicker label="Meeting date" value={date} onChange={choose}/>
      <div className="answer-options">
        {days.map(day => <button key={day} type="button" aria-pressed={date === day} onClick={() => choose(day)}>
          {date === day && <Check size={14}/>}{day === today ? "Today" : day === shift(today, -1) ? "Yesterday" : fullDay(day)}
        </button>)}
      </div>
      <footer>
        {request.reference === "selected" && <button type="button" className="small-link" onClick={() => resume(request.date)}>
          Keep {pretty(request.date, { day: "numeric", month: "short", year: "numeric" })}
        </button>}
        <button className="primary">Continue analysis<ArrowRight size={16}/></button>
      </footer>
    </div>
  </form>;
}

/** Details of single tasks that the whole note could not settle. */
export function Clarification({ prompt, reply, finish }: {
  prompt: Details;
  reply: (value: Reply) => void;
  finish: (review: Review) => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  useEffect(() => { heading.current?.focus(); }, []);
  const count = prompt.fields.length;

  function submit() {
    // Answers are sent to the model. Without any, the draft opens directly.
    if (Object.values(answers).some(value => value.trim())) reply(answerQuestions(prompt, answers));
    else finish(prompt.review);
  }

  return <form className="clarification" onSubmit={event => { event.preventDefault(); submit(); }}>
    <h2 id="agent-title" tabIndex={-1} ref={heading}>
      {prompt.round > 1 ? "One more thing" : "I need your help with " + (count === 1 ? "one detail" : count + " details")}
    </h2>
    <p>I reread the note and couldn’t settle this myself. I’ll rethink the draft with what you tell me.</p>
    <div className="question-card">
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
      <footer>
        <button type="button" className="small-link" onClick={() => finish(prompt.review)}>Skip and review</button>
        <button className="primary">Send to Mira<ArrowRight size={16}/></button>
      </footer>
    </div>
  </form>;
}
