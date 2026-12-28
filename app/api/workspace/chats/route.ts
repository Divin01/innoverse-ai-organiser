import type { NextRequest } from "next/server";
import { forward } from "../../forward";

export function GET(request: NextRequest) {
  return forward(request, "workspace/chats");
}

export function DELETE(request: NextRequest) {
  return forward(request, "workspace/chats");
}
