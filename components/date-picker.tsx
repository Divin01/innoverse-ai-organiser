import * as Dialog from "@radix-ui/react-dialog";
import { CalendarDays, ChevronLeft, ChevronRight, X } from "lucide-react";
import { useRef, useState } from "react";
import { dateKey, dateOf, pretty, shift } from "@/lib/organiser";
import { useWorkspace } from "./context";
import { IconButton } from "./ui";

const full = { weekday: "long", day: "numeric", month: "long", year: "numeric" } as const;
const short = { day: "numeric", month: "short", year: "numeric" } as const;
const week = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];

function changeMonth(day: string, delta: number) {
  const next = dateOf(day);
  const target = next.getDate();
  next.setDate(1);
  next.setMonth(next.getMonth() + delta + 1, 0);
  next.setDate(Math.min(target, next.getDate()));
  return dateKey(next);
}

export function DatePicker({ label, value, onChange, optional, readOnly, id, hideLabel }: {
  label: string; value: string; onChange: (value: string) => void;
  optional?: boolean; readOnly?: boolean; id?: string; hideLabel?: boolean;
}) {
  const { today } = useWorkspace();
  const [open, toggle] = useState(false);
  const [choice, select] = useState(value || today);
  const [cursor, move] = useState(value || today);
  const grid = useRef<HTMLDivElement>(null);
  const start = cursor.slice(0, 8) + "01";
  const first = shift(start, -((dateOf(start).getDay() + 6) % 7));
  function focusDay() {
    grid.current?.querySelector<HTMLButtonElement>('[tabindex="0"]')?.focus();
  }
  function pick(day: string) {
    move(day);
    select(day);
  }
  function save(day: string) {
    onChange(day);
    toggle(false);
  }

  return <div className="picker-field date-field">
    {!hideLabel && <span>{label}</span>}
    <Dialog.Root open={open} onOpenChange={next => { if (next) pick(value || today); toggle(next); }}>
      <Dialog.Trigger type="button" id={id} disabled={readOnly} aria-label={label} aria-description={pretty(value, full)} className="picker-trigger">
        <span>{pretty(value, short)}</span><CalendarDays size={16}/>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="scrim picker-overlay"/>
        <Dialog.Content className="dialog picker-dialog date-dialog" aria-describedby={undefined} onOpenAutoFocus={event => {
          event.preventDefault();
          focusDay();
        }}>
          <div className="dialog-title"><Dialog.Title>{label}</Dialog.Title>
            <IconButton icon={X} label="Cancel date selection" onClick={() => toggle(false)}/>
          </div>
          <div className="date-body">
            <div className="date-navigation">
              <IconButton icon={ChevronLeft} label="Previous month" onClick={() => move(changeMonth(cursor, -1))}/>
              <strong aria-live="polite">{pretty(cursor, { month: "long", year: "numeric" })}</strong>
              <IconButton icon={ChevronRight} label="Next month" onClick={() => move(changeMonth(cursor, 1))}/>
            </div>
            <div className="date-grid" ref={grid} role="group" aria-label="Choose a day" onKeyDown={event => {
              const offset = (dateOf(cursor).getDay() + 6) % 7;
              const keys: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7, Home: -offset, End: 6 - offset };
              const delta = event.shiftKey ? 12 : 1;
              if (event.key in keys) move(shift(cursor, keys[event.key]));
              else if (event.key === "PageDown" || event.key === "PageUp") move(changeMonth(cursor, event.key === "PageDown" ? delta : -delta));
              else return;
              event.preventDefault();
              requestAnimationFrame(focusDay);
            }}>
              {week.map(day => <span key={day} aria-hidden>{day}</span>)}
              {Array.from({ length: 42 }, (_, index) => {
                const day = shift(first, index);
                return <button key={day} type="button" aria-label={pretty(day, full)} tabIndex={day === cursor ? 0 : -1}
                  data-outside={day.slice(0, 7) !== start.slice(0, 7)} aria-current={day === today ? "date" : undefined}
                  aria-pressed={day === choice} onClick={() => pick(day)}>{dateOf(day).getDate()}</button>;
              })}
            </div>
            <div className="date-shortcuts">
              <button type="button" className="small-link" onClick={() => pick(today)}>Today</button>
              <button type="button" className="small-link" onClick={() => pick(shift(today, 1))}>Tomorrow</button>
            </div>
          </div>
          <footer className="form-footer">
            {optional ? <button type="button" className="small-link" onClick={() => save("")}>Clear date</button> : <span>{pretty(choice, short)}</span>}
            <button type="button" className="primary push" onClick={() => save(choice)}>Set date</button>
          </footer>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  </div>;
}
