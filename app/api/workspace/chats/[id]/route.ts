import type { NextRequest } from "next/server";
import { forward } from "../../../forward";

async function one(request: NextRequest, { params }: RouteContext<"/api/workspace/chats/[id]">) {
  return forward(request, "workspace/chats", (await params).id);
}

export { one as GET, one as PUT, one as DELETE };
