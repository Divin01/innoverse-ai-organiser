import { useRef } from "react";
import { CalendarDays, ChevronDown, FileText, Maximize2, Paperclip, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { pretty, samples } from "@/lib/organiser";
import { IconButton, Options } from "./ui";
import { useWorkspace } from "./context";

export function Composer({ expanded = false }: { expanded?: boolean }) {
  const { open, screen, project, backup, draft, setDraft, anchor, setAnchor, today } = useWorkspace();
  const field = useRef<HTMLTextAreaElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const picker = useRef<HTMLInputElement>(null);

  function review() {
    if (!draft.trim()) {
      field.current?.focus();
      toast("Paste some notes or try an example first.");
      return;
    }
    if (draft.trim().length > 50000) {
      toast.error("Please split this note into sections of up to 50,000 characters.");
      return;
    }
    open({ kind: "organise", text: draft.trim(), date: anchor, projectId: project?.id ?? "", fromHome: !expanded && screen === "Home" });
  }

  async function importText(file: File) {
    if (!/\.(txt|md)$/i.test(file.name) || file.size > 100000) {
      toast.error("Choose a .txt or .md file under 100 KB.");
      return;
    }
    try {
      const text = await file.text();
      if (!text.trim()) throw new Error();
      setDraft([draft, text].filter(Boolean).join("\n\n"));
      field.current?.focus();
    } catch {
      toast.error("Couldn’t read text from this file.");
    }
  }

  return <div className={"composer" + (expanded ? " expanded" : "")}
    onDragOver={e => e.preventDefault()} onDrop={e => {
      if (e.dataTransfer.files.length) {
        e.preventDefault();
        void importText(e.dataTransfer.files[0]);
      }
    }}>
    <div className="writing">
      <textarea ref={field} aria-label="Note text" placeholder="Paste your notes, meeting transcript, or a quick thought…"
        rows={expanded ? 10 : 2} value={draft} onChange={e => setDraft(e.target.value)}
        onKeyDown={e => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); review(); } }} />
      {!expanded && <IconButton icon={Maximize2} size={16} label="Expand editor" onClick={() => open({ kind: "compose" })}/>}
    </div>
    {draft.trim() && <p className="composer-disclosure">Mira sends this note and its date to an external AI service.{backup.state.mode === "saved" && " Saved work syncs to Firestore."}</p>}
    <div className="composer-tools">
      <input hidden ref={input} type="file" aria-label="Choose a text file" accept=".txt,.md,text/plain,text/markdown" onChange={e => {
        const file = e.currentTarget.files?.[0];
        if (file) void importText(file);
        e.currentTarget.value = "";
      }}/>
      <IconButton icon={Paperclip} label="Attach text file (.txt or .md)" onClick={() => input.current?.click()} size={19}/>
      <div className="date-picker">
        <IconButton icon={CalendarDays} className={anchor !== today ? "selected-date" : ""} label={"Note date · " + pretty(anchor)} size={18}
          onClick={() => { if (picker.current?.showPicker) picker.current.showPicker(); else picker.current?.focus(); }}/>
        <input type="date" aria-label="Note date" ref={picker} value={anchor} onChange={e => { if (e.target.value) setAnchor(e.target.value); }}/>
      </div>
      <span className="tool-divider" />
      <Options label="Try an example" trigger={<>Try an example <ChevronDown size={15}/></>} className="example-btn" align="start"
        items={[...samples].reverse().map(sample => ({ label: sample.title, icon: FileText, action() {
          setDraft([draft.trim(), sample.text].filter(Boolean).join("\n\n"));
          requestAnimationFrame(() => field.current?.focus());
        }}))}/>
      <button className="primary organise push" onClick={review} title="Organise notes (Ctrl + Enter)">
        <Sparkles size={18}/> Organise
      </button>
    </div>
  </div>;
}
