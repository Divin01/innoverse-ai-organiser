import type { NextRequest } from "next/server";
import { forward } from "../forward";

export function GET(request: NextRequest) {
  return forward(request, "workspace");
}

export function PUT(request: NextRequest) {
  return forward(request, "workspace");
}
