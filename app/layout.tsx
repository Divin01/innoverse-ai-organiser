import type { Metadata, Viewport } from "next";
import { Analytics } from "@vercel/analytics/next";
import "@fontsource-variable/figtree";
import "./globals.css";
import "./workspace.css";
import "./dialogs.css";
import "./mobile.css";
import "./agent.css";
import "./details.css";
import "./assistant.css";

export const metadata: Metadata = {
  title: "Mira - Notes & tasks",
  description: "Collect notes, review action items and plan your day in one personal workspace.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}<Analytics/></body></html>;
}
