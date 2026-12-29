import { createContext, useContext } from "react";
import type { Dispatch, SetStateAction } from "react";
import type { Data, Editor, Note, Project, Screen, Task, View } from "@/lib/organiser";
import type { Review } from "@/lib/analysis";

export type NoteReference = { date: string; time: string };
/** The note box: its words, the name on the card and the day someone chose for them. */
export type NoteBox = { draft: string; attachment: string; reference?: NoteReference };

export type Profile = { id: string; name: string };
export type Profiles = {
  current: Profile;
  list: Profile[];
  create: (name: string, dark: boolean) => void;
  switchTo: (id: string) => void;
  discover: (profiles: Profile[]) => void;
};

type WorkspaceState = {
  profiles: Profiles;
  attachment: string;
  attach: (name: string) => void;
  backup: ReturnType<typeof import("./backup").useBackup>;
  data: Data;
  update: (fn: (current: Data) => Data) => void;
  today: string;
  clock: string;
  screen: Screen;
  project?: Project;
  editor: Editor | null;
  open: Dispatch<SetStateAction<Editor | null>>;
  /** Filters, sorting and the calendar day of the open page. */
  view: View;
  navigate: (screen: Screen, projectId?: string, view?: Partial<View>) => void;
  editTask: (task: Task, editing?: boolean) => void;
  viewNote: (note: Note) => void;
  deleteTask: (task: Task) => void;
  editProject: (project?: Project) => void;
  createTask: (date?: string) => void;
  clear: () => void;
  addStarter: () => void;
  draft: string;
  setDraft: (value: string) => void;
  /** Puts another note in the box in place of the one that is there. */
  replaceDraft: (next: NoteBox) => void;
  /** Opens a finished draft and empties the box it came from. */
  showReview: (review: Review) => void;
  discard: (review: Review) => void;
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
