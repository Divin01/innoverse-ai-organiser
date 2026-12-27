import type { NextRequest } from "next/server";
import { forward } from "../../forward";

export function POST(request: NextRequest) {
  return forward(request, "organise/resume");
}
