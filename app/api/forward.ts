import { randomBytes } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";

const api = process.env.MIRA_SERVER_URL || "http://127.0.0.1:8010";
const cookie = "mira-guest";

async function readBody(request: Request, limit: number) {
  if (!request.body || Number(request.headers.get("content-length")) > limit) return null;
  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  while (true) {
    const { value, done } = await reader.read();
    if (done) return Buffer.concat(chunks);
    size += value.length;
    if (size > limit) {
      await reader.cancel();
      return null;
    }
    chunks.push(value);
  }
}

// Only known private endpoints are reachable. Never forward user-supplied headers.
export async function forward(request: NextRequest, path: "assistant" | "organise" | "organise/resume" | "workspace" | "workspace/chats" | "health" | "export", chat = "") {
  const { method } = request;
  const streamed = path === "organise" || path === "organise/resume" || path === "assistant";
  const origin = request.headers.get("origin");
  if ((origin && URL.parse(origin)?.host !== request.headers.get("host")) || request.headers.get("sec-fetch-site") === "cross-site") {
    return new Response(null, { status: 403 });
  }
  if (method !== "GET" && request.headers.get("content-type")?.split(";")[0] !== "application/json") {
    return new Response(null, { status: 415 });
  }

  const headers = new Headers({ "Content-Type": "application/json" });
  if (process.env.MIRA_INTERNAL_KEY) headers.set("x-mira-service", process.env.MIRA_INTERNAL_KEY);
  let guest = request.cookies.get(cookie)?.value;
  const before = path === "workspace/chats" && request.nextUrl.searchParams.get("before") || "";
  if (chat && !/^\d{8}-\d{9}-[0-9a-f]{6}$/.test(chat)) return new Response(null, { status: 400 });
  if (path.startsWith("workspace")) {
    if (!guest || !/^[a-f0-9]{64}$/.test(guest)) {
      if (method !== "GET" || path !== "workspace") return new Response(null, { status: 409 });
      guest = randomBytes(32).toString("hex");
    }
    const profile = request.headers.get("x-mira-profile");
    if (profile && !/^[0-9a-f]{32}$/.test(profile)) return new Response(null, { status: 400 });
    if (profile) headers.set("X-Mira-Profile", profile);
    if (request.headers.has("x-mira-background")) headers.set("X-Mira-Background", "true");
    headers.set("X-Mira-Guest", guest);
  }
  try {
    const body = method === "GET" || method === "DELETE" ? undefined : await readBody(request, path === "organise" ? 320000 : 720000);
    if (body === null) return new Response(null, { status: 413 });
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(streamed ? 60000 : 12000)]);
    const url = api + "/" + path + (chat && "/" + chat) + (before && "?before=" + encodeURIComponent(before));
    const send = () => fetch(url, { method, headers, body, redirect: "error", cache: "no-store", signal });
    // After a quiet spell the reused connection may be closed already, and the request is lost.
    // Sending it again is safe. The AI routes keep nothing, a save of the workspace has a name
    // of its own and the same chat message is written to the same place.
    const upstream = await send().catch(error => {
      if (signal.aborted) throw error;
      return send();
    });
    const response = new NextResponse(upstream.ok ? upstream.body : null, {
      status: upstream.status,
      headers: {
        "Content-Type": streamed ? "application/x-ndjson" : path === "export" ? "application/pdf" : "application/json",
        "Cache-Control": "private, no-store, no-transform",
        "X-Accel-Buffering": "no",
        "X-Content-Type-Options": "nosniff",
      },
    });
    if (path === "workspace" && guest && upstream.ok && method === "GET") {
      response.cookies.set(cookie, guest, {
        httpOnly: true, sameSite: "strict", secure: request.nextUrl.protocol === "https:",
        path: "/api/workspace", maxAge: 365 * 86400,
      });
    }
    return response;
  } catch {
    return new Response(null, { status: 503 });
  }
}
