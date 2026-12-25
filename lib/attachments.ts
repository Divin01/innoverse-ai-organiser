const limit = 50_000;
export const supported = ".pdf,.docx,.txt,.md,.csv,.tsv,.srt,.vtt,.log,.json";

async function pdfText(file: File) {
  const pdf = await import("pdfjs-dist");
  pdf.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
  const loading = pdf.getDocument({ data: new Uint8Array(await file.arrayBuffer()), useWorkerFetch: false });
  try {
    const doc = await loading.promise;
    if (doc.numPages > 100) throw new RangeError("Choose a PDF with up to 100 pages.");
    let text = "";
    for (let i = 1; i <= doc.numPages; i++) {
      const page = await doc.getPage(i);
      const content = await page.getTextContent();
      for (const item of content.items) {
        if ("str" in item) text += item.str + (item.hasEOL ? "\n" : " ");
      }
      text += "\n";
      page.cleanup();
      if (text.length > limit) break;
    }
    return text;
  } finally { await loading.destroy(); }
}

async function wordText(file: File) {
  const { unzipSync, strFromU8 } = await import("fflate");
  const xml = unzipSync(new Uint8Array(await file.arrayBuffer()), {
    filter: f => f.name === "word/document.xml" && f.originalSize <= 4_000_000,
  })["word/document.xml"];
  if (!xml) throw new Error();
  const source = strFromU8(xml);
  if (/<!DOCTYPE/i.test(source)) throw new Error();
  const doc = new DOMParser().parseFromString(source, "application/xml");
  if (doc.querySelector("parsererror")) throw new Error();
  return Array.from(doc.getElementsByTagNameNS("*", "p"), p =>
    Array.from(p.getElementsByTagNameNS("*", "t"), t => t.textContent).join("")).join("\n");
}

export async function attachmentText(file: File) {
  const ext = "." + file.name.toLowerCase().split(".").pop();
  if (!supported.split(",").includes(ext)) throw new RangeError("Choose a PDF, DOCX or plain text document.");
  if (file.size > 10_000_000) throw new RangeError("Choose a file smaller than 10 MB.");
  const text = (ext === ".pdf" ? await pdfText(file) : ext === ".docx" ? await wordText(file) : await file.text()).trim();
  if (!text || text.includes("\0")) throw new RangeError("No readable text found. For a scan, paste the transcript instead.");
  if (text.length > limit) throw new RangeError("Split the document into sections of up to 50,000 characters.");
  return text;
}
