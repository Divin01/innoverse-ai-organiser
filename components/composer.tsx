import { useRef, useState } from "react";
import { CalendarDays, ChevronDown, FileText, Maximize2, Paperclip, Pencil, Sparkles, X } from "lucide-react";
import { toast } from "sonner";
import { pretty, withTime } from "@/lib/organiser";
import { isExample, samples } from "@/lib/samples";
import { IconButton, Options } from "./ui";
import { attachmentText, supported } from "@/lib/attachments";
import { DatePicker } from "./date-picker";
import { TimePicker } from "./time-picker";
import { useWorkspace } from "./context";

export function Composer({ expanded = false }: { expanded?: boolean }) {
  const { open, screen, project, backup, draft, setDraft, replaceDraft, attachment, attach, reference, setAnchor, today, clock } = useWorkspace();
  const { date, time } = reference ?? { date: today, time: clock };
  const typing = useRef(false);
  const field = useRef<HTMLTextAreaElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [showDate, setShowDate] = useState(false);

  const [reading, setReading] = useState(false);
  const compact = !expanded && draft && (attachment || draft.split("\n").length >= 5 || draft.length > 420);

  function review() {
    if (reading) return;
    if (!draft.trim()) {
      field.current?.focus();
      toast("Paste some notes or try an example first.");
      return;
    }
    if (draft.trim().length > 50000) {
      toast.error("Please split this note into sections of up to 50,000 characters.");
      return;
    }
    setShowDate(false);
    open({ kind: "organise", text: draft.trim(), date, time, reference: reference ? "selected" : "auto", projectId: project?.id ?? "", fromHome: !expanded && screen === "Home" });
  }

  async function importText(file: File) {
    if (reading) return;
    setReading(true);
    try {
      const text = await attachmentText(file);
      // Two documents are read together, but an untouched example makes way for a real one.
      const kept = isExample(draft) ? "" : draft;
      const value = [kept, text].filter(Boolean).join("\n\n");
      if (value.length > 50000) throw new RangeError("Combined notes exceed 50,000 characters.");
      setDraft(value);
      attach(kept ? "Combined notes" : file.name);
    } catch (err) {
      toast.error(err instanceof RangeError ? err.message : "Couldn’t open this document. Try an unlocked file or paste the text.");
    } finally { setReading(false); }
  }

  return <div className={"composer" + (expanded ? " expanded" : "")}
    onDragOver={e => e.preventDefault()} onDrop={e => {
      if (e.dataTransfer.files.length) {
        e.preventDefault();
        void importText(e.dataTransfer.files[0]);
      }
    }}>
    {compact ? <div className="attachment">
      <button type="button" className="attachment-open" disabled={reading} onClick={() => open({ kind: "compose" })}>
        <FileText size={22}/>
        <span><strong>{attachment || "Pasted note"}</strong><small>{draft.trim().split(/\s+/).length.toLocaleString()} words · View and edit</small></span>
        <Pencil size={16}/>
      </button>
      <IconButton icon={X} label="Remove attachment" disabled={reading} onClick={() => {
        setDraft("");
        toast("Attachment removed", { action: { label: "Undo", onClick: () => { setDraft(draft); attach(attachment); } } });
      }}/>
    </div> : <div className="writing">
      <textarea ref={field} autoFocus={expanded} aria-label="Note text" placeholder="Paste your notes, meeting transcript, or a quick thought…"
        rows={expanded ? 12 : 2} value={draft} readOnly={reading} onChange={e => {
          const el = e.currentTarget;
          setDraft(el.value);
          if (!expanded && el.value) {
            const height = parseFloat(getComputedStyle(el).lineHeight);
            if (el.scrollHeight > height * 4.5 || el.value.length > 420 || el.value.split("\n").length >= 5) {
              attach("Pasted note");
              if (typing.current) open({ kind: "compose" });
            }
          }
        }}
        onKeyUp={() => { typing.current = false; }}
        onPaste={() => { typing.current = false; }}
        onKeyDown={e => {
          typing.current = !e.metaKey && !e.ctrlKey && (e.key.length === 1 || e.key === "Enter");
          if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); review(); }
        }} />
      {!expanded && <IconButton icon={Maximize2} size={16} label="Expand editor" onClick={() => open({ kind: "compose" })}/>}
    </div>}
    {reading && <p className="composer-disclosure" role="status">Reading document…</p>}
    {draft.trim() && <p className="composer-disclosure">Mira sends this note, date and time to an external AI service.{backup.state.mode === "saved" && " Saved notes are kept in Firebase."}</p>}
    {(showDate || reference) && <div className="note-reference">
      {showDate ? <>
        <DatePicker label="Note date" value={date} onChange={date => setAnchor({ date, time })}/>
        <TimePicker label="Note time" value={time} onChange={time => setAnchor({ date, time })}/>
        <button type="button" className="small-link" onClick={() => { setAnchor(); setShowDate(false); }}>Use now</button>
      </> : <button type="button" className="small-link" onClick={() => setShowDate(true)}>
        {withTime(pretty(date, { day: "numeric", month: "short", year: "numeric" }), time)}
      </button>}
    </div>}
    <div className="composer-tools">
      <input hidden ref={input} type="file" aria-label="Choose a document" accept={supported} onChange={e => {
        const file = e.currentTarget.files?.[0];
        if (file) void importText(file);
        e.currentTarget.value = "";
      }}/>
      <IconButton icon={Paperclip} disabled={reading} label="Attach PDF, Word or text document" onClick={() => input.current?.click()} size={19}/>
      <IconButton icon={CalendarDays} className={reference || showDate ? "selected-date" : ""}
        label={"Note date and time · " + withTime(pretty(date), time)} size={18}
        aria-expanded={showDate} onClick={() => setShowDate(!showDate)}/>
      <span className="tool-divider" />
      {!reading && <Options label="Try an example" trigger={<>Try an example <ChevronDown size={15}/></>} className="example-btn" align="start"
        items={[...samples].reverse().map(sample => ({ label: sample.title, icon: FileText, action() {
          replaceDraft({ draft: sample.text, attachment: sample.title, reference });
          // Start reading at the top. On Home the example is a card, so there is no field to focus.
          requestAnimationFrame(() => {
            field.current?.focus();
            field.current?.setSelectionRange(0, 0);
            field.current?.scrollTo(0, 0);
          });
        }}))}/>}
      {expanded && <button type="button" className="secondary push" disabled={reading} onClick={() => open(null)}>Done</button>}
      <button disabled={reading} className={"primary organise" + (expanded ? "" : " push")} onClick={review} title="Organise notes (Ctrl + Enter)">
        <Sparkles size={18}/> Organise
      </button>
    </div>
  </div>;
}
