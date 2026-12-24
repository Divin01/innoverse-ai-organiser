import { existsSync } from "node:fs";
import { join } from "node:path";
import { concurrently } from "concurrently";

const python = join(".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const runtime = existsSync(python) ? python : "python";
const { result } = concurrently([
  { name: "web", command: "next dev" },
  { name: "agent", command: runtime + " -m uvicorn server.main:app --host 127.0.0.1 --port 8010" },
], { killOthersOn: ["failure", "success"] });

result.catch(() => { process.exitCode = 1; });
