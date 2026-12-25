import { createContext, useContext } from "react";
import type { Dispatch, SetStateAction } from "react";
import type { Data, Editor, Note, Project, Screen, Task } from "@/lib/organiser";

export type NoteReference = { date: string; time: string };

type WorkspaceState = {
  backup: ReturnType<typeof import("./backup").useBackup>;
  data: Data;
  update: (fn: (current: Data) => Data) => void;
  today: string;
  clock: string;
  screen: Screen;
  project?: Project;
  open: Dispatch<SetStateAction<Editor | null>>;
  navigate: (screen: Screen, projectId?: string) => void;
  editTask: (task: Task) => void;
  viewNote: (note: Note) => void;
  deleteTask: (task: Task) => void;
  editProject: (project?: Project) => void;
  createTask: (date?: string) => void;
  draft: string;
  setDraft: (value: string) => void;
  reference?: NoteReference;
  setAnchor: (value?: NoteReference) => void;
  compact: boolean;
  setCompact: (compact: boolean) => void;
};

export const Context = createContext<WorkspaceState | null>(null);
export function useWorkspace(){
  const value = useContext(Context);
  if (!value) throw new Error("Missing workspace");
  return value;
}
