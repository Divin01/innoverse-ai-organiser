import * as Dialog from "@radix-ui/react-dialog";
import { Clock3, X } from "lucide-react";
import { useRef, useState } from "react";
import { IconButton } from "./ui";

function TimeColumn({ label, count, value, select }: {
  label: string; count: number; value: string; select: (value: string) => void;
}) {
  const list = useRef<HTMLDivElement>(null);
  return <div className="time-column">
    <span>{label}</span>
    <div ref={list} role="listbox" aria-label={label} onKeyDown={event => {
      const current = Number(value);
      const keys: Record<string, number> = { ArrowDown: current + 1, ArrowUp: current - 1, Home: 0, End: count - 1, PageDown: current + 5, PageUp: current - 5 };
      if (!(event.key in keys)) return;
      event.preventDefault();
      const next = Math.max(0, Math.min(count - 1, keys[event.key]));
      select(String(next).padStart(2, "0"));
      list.current?.querySelectorAll("button")[next]?.focus();
    }}>
      {Array.from({ length: count }, (_, i) => {
        const digits = String(i).padStart(2, "0");
        return <button key={digits} role="option" aria-selected={digits === value} type="button"
          tabIndex={digits === value ? 0 : -1} onClick={() => select(digits)}>{digits}</button>;
      })}
    </div>
  </div>;
}

export function TimePicker({ label, value, onChange, readOnly }: {
  label: string; value?: string; onChange: (value: string) => void; readOnly?: boolean;
}) {
  const [open, toggle] = useState(false);
  const [choice, set] = useState("09:00");
  const [hour, minute] = choice.split(":");
  const panel = useRef<HTMLDivElement>(null);
  return <div className="picker-field"><span>{label}</span>
    <Dialog.Root open={open} onOpenChange={next => { if (next) set(value || "09:00"); toggle(next); }}>
      <Dialog.Trigger type="button" disabled={readOnly} aria-label={label} aria-description={value || "No time"} className="picker-trigger">
        <span>{value || "No time"}</span><Clock3 size={16}/>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="scrim picker-overlay"/>
        <Dialog.Content ref={panel} className="dialog picker-dialog time-dialog" aria-describedby={undefined} onOpenAutoFocus={e => {
          e.preventDefault();
          const selected = panel.current?.querySelectorAll<HTMLButtonElement>('[aria-selected="true"]');
          selected?.forEach(button => button.scrollIntoView({ block: "center" }));
          selected?.[0]?.focus({ preventScroll: true });
        }}>
          <div className="dialog-title"><Dialog.Title>{label}</Dialog.Title>
            <IconButton icon={X} label="Cancel time selection" onClick={() => toggle(false)}/>
          </div>
          <output>{hour}<span>:</span>{minute}</output>
          <div className="time-options">
            <TimeColumn label="Hours" count={24} value={hour} select={h => set(h + ":" + minute)}/>
            <TimeColumn label="Minutes" count={60} value={minute} select={m => set(hour + ":" + m)}/>
          </div>
          <footer className="form-footer">
            <button type="button" className="small-link" onClick={() => { onChange(""); toggle(false); }}>Clear time</button>
            <button type="button" className="primary push" onClick={() => { onChange(choice); toggle(false); }}>Set time</button>
          </footer>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  </div>;
}
