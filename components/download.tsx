import { useState } from "react";
import { Download } from "lucide-react";
import { toast } from "sonner";
import { pretty, withTime, type Note, type Task } from "@/lib/organiser";

export function DownloadNote({ note, tasks, project }: { note: Note; tasks: Task[]; project?: string }) {
  const [busy, setBusy] = useState(false);
  async function download() {
    setBusy(true);
    try {
      const insights = note.insights ?? [];
      const points = [
        ...insights.map(i => i.kind + " · " + i.text),
        ...(note.highlights || []).filter(q => !insights.some(i => i.excerpt.includes(q) || q.includes(i.excerpt))),
      ];
      const payload = {
        title: note.title, day: note.date, time: note.time || "", project: project || "",
        summary: note.summary, original: note.text, points,
        items: tasks.map(t => ({
          title: t.title, description: t.description, owner: t.owner, done: !!t.completed,
          due: t.date ? "Due " + withTime(pretty(t.date, { day: "numeric", month: "short", year: "numeric" }), t.time) : "",
        })),
      };
      const response = await fetch("/api/export", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload), signal: AbortSignal.timeout(20000),
      });
      if (!response.ok || !response.headers.get("content-type")?.includes("application/pdf")) throw new Error();
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.download = note.title.replace(/[^\p{L}\p{N} ._-]/gu, "").trim().slice(0,90) + " - " + note.date + ".pdf";
      link.href = url;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch { toast.error("Couldn’t create the PDF. Check the note and try again."); }
    finally { setBusy(false); }
  }
  return <button className="small-link" type="button" aria-label="Download PDF" title="Download PDF including the original note"
    disabled={busy || !note.title.trim() || tasks.some(t => !t.title.trim())} onClick={download}>
    <Download size={17}/>{busy ? "Preparing…" : "PDF"}
  </button>;
}
