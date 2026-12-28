"""The tools Mira works with: one for everything a person can do in the app.

They act on a draft copy of the workspace that lives for a single request. Nothing here can
save. The difference between the draft and the original becomes the plan a person confirms.
The model decides what to do. These tools only find records, keep the same rules as the
app's own forms and report back exactly what each step would change.
"""

import json
import re
import unicodedata
from datetime import date, timedelta
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

COLOURS = ("violet", "blue", "amber", "mint", "rose")
Colour = Literal["violet", "blue", "amber", "mint", "rose"]
Kind = Literal["tasks", "notes", "projects"]
SHOWN = 40
BULK = 500


class Entry(BaseModel):
    """A record as the browser keeps it. Fields this version does not know are ignored."""

    model_config = ConfigDict(extra="ignore")
    id: str = Field(min_length=1, max_length=80)


class Task(Entry):
    title: str
    description: str | None = None
    noteId: str | None = None
    excerpt: str | None = None
    timestamp: str | None = None
    speaker: str | None = None
    owner: str = ""
    date: str = ""
    time: str | None = None
    projectId: str = ""
    pinned: bool = False
    completed: str = ""
    completedTime: str | None = None


class Insight(BaseModel):
    kind: str
    text: str


class Note(Entry):
    title: str
    text: str = ""
    # The browser shortens long notes when a workspace is too large to send whole.
    cut: bool = False
    summary: str = ""
    insights: list[Insight] | None = None
    date: str = ""
    time: str | None = None
    projectId: str = ""
    colour: str = "violet"


class Project(Entry):
    name: str
    colour: str = "violet"


class Workspace(BaseModel):
    model_config = ConfigDict(extra="ignore")
    starter: str | None = None
    dark: bool = False
    projects: list[Project] = Field(max_length=2000)
    notes: list[Note] = Field(max_length=5000)
    tasks: list[Task] = Field(max_length=10_000)


class View(BaseModel):
    """What is on the person's screen."""

    model_config = ConfigDict(extra="ignore")
    screen: Literal["Home", "My tasks", "Notes", "Calendar", "Project"] = "Home"
    label: str = Field(default="", max_length=160)
    project: str = Field(default="", max_length=80)
    day: str = Field(default="", max_length=10)
    items: list[str] = Field(default_factory=list, max_length=15_000)


class Refused(Exception):
    """Told to the model, so it can correct the call or ask the person."""


class Args(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    @model_validator(mode="before")
    @classmethod
    def unsent(cls, value):
        """A model may send null for a field it means to leave alone."""
        if isinstance(value, dict):
            return {key: item for key, item in value.items() if item is not None}
        return value

    def given(self, name: str):
        return name in self.model_fields_set


TASKS = "Task ids such as T3, or one group id from find_tasks such as G1."
DAY = "YYYY-MM-DD. An empty string removes it."
CLOCK = "24-hour HH:MM. An empty string removes it."
FOLDER = "Project id or exact name. An empty string means no project."


class FindTasks(Args):
    """Look up tasks anywhere in the workspace. Leave out every filter you don't need. The
    result has a group id that stands for every match, including those not listed."""

    query: str = Field(default="", description="Words from the title, details or note.")
    status: Literal["any", "open", "done", "overdue"] = "any"
    owner: str = Field(default="", description='A name, or "none" for unassigned.')
    project: str = Field(default="", description='Project id or name, or "none".')
    note: str = Field(default="", description="Note id the tasks came from.")
    due_from: str = Field(default="", description="Due on or after YYYY-MM-DD.")
    due_to: str = Field(default="", description="Due on or before YYYY-MM-DD.")
    undated: bool = Field(default=False, description="Only tasks without a due date.")
    pinned: bool = Field(default=False, description="Only tasks pinned to Today.")
    on_screen: bool = Field(default=False, description="Only tasks in the open view.")


class FindNotes(Args):
    """Look up notes by words in their title, summary, key points or full text."""

    query: str = ""
    project: str = Field(default="", description='Project id or name, or "none".')
    date_from: str = Field(default="", description="Dated on or after YYYY-MM-DD.")
    date_to: str = Field(default="", description="Dated on or before YYYY-MM-DD.")


class ReadNote(Args):
    """Read one note in full: original text, summary, key points and its tasks."""

    note: str = Field(description="Note id such as N2.")


class NewTask(Args):
    title: str = Field(description="Short and specific, starting with a verb.")
    description: str = ""
    owner: str = Field(default="", description="Only when the person named someone.")
    date: str = Field(
        default="", description="Due date as YYYY-MM-DD, if one was given."
    )
    time: str = Field(default="", description="24-hour HH:MM. Needs a date.")
    project: str = Field(default="", description="Project id or exact name.")
    note: str = Field(default="", description="Note id, only to link it to a note.")
    pinned: bool = Field(default=False, description="Pin to Today.")


class AddTasks(Args):
    """Plan one or more new tasks."""

    tasks: list[NewTask] = Field(min_length=1)


class EditTasks(Args):
    """Plan the same change for one or many tasks: rename, describe, assign, reschedule,
    file, pin, complete or reopen. Only the fields you send change. Call it again for tasks
    that need different values."""

    tasks: list[str] = Field(min_length=1, description=TASKS)
    title: str = ""
    description: str = Field(default="", description="An empty string removes it.")
    owner: str = Field(default="", description="An empty string means unassigned.")
    date: str = Field(default="", description="Due date. " + DAY)
    move_days: int = Field(
        default=0,
        description="Instead of date: shift each task's own due date by this many days.",
    )
    time: str = Field(default="", description="Due time. " + CLOCK)
    project: str = Field(default="", description=FOLDER)
    pinned: bool = Field(default=False, description="true pins to Today, false unpins.")
    done: bool = Field(default=False, description="true completes, false reopens.")


class DeleteTasks(Args):
    """Plan to delete tasks. Completing a task is edit_tasks, not this."""

    tasks: list[str] = Field(min_length=1, description=TASKS)


class EditNotes(Args):
    """Plan a change to notes: title, summary, date, time or project. Their tasks move with
    them, except tasks filed elsewhere. Task deadlines keep their dates."""

    notes: list[str] = Field(min_length=1, description="Note ids such as N2.")
    title: str = ""
    summary: str = ""
    date: str = Field(default="", description="YYYY-MM-DD.")
    time: str = Field(default="", description=CLOCK)
    project: str = Field(default="", description=FOLDER)


class DeleteNotes(Args):
    """Plan to delete notes. Their tasks are kept without the link."""

    notes: list[str] = Field(min_length=1, description="Note ids such as N2.")


class SaveProject(Args):
    """Plan a new project folder, or rename or recolour one. To put things in a new project,
    call this first, then use its name."""

    project: str = Field(
        default="", description="Id of the project to change. Leave out for a new one."
    )
    name: str = ""
    colour: Colour = "violet"


class DeleteProjects(Args):
    """Plan to remove project folders. Their notes and tasks are kept without a project."""

    projects: list[str] = Field(min_length=1, description="Project ids or names.")


class OrganiseNote(Args):
    """Turn rough notes or a transcript in the person's message into a summary and tasks.
    Opens Mira's reading screen, then a review where they save it. Don't add its tasks
    yourself."""

    begins_with: str = Field(
        description="The first few words of the note itself, copied exactly from the message."
    )
    date: str = Field(
        default="", description="Day it was written, only if the person said so."
    )
    time: str = Field(default="", description="HH:MM, only if the person said so.")
    project: str = Field(default="", description="Project id or exact name, if given.")


class Show(Args):
    """Open something for the person, or filter and sort what is open. It changes nothing
    saved, so it needs no confirmation. Use it only when they ask to see, open, sort or go
    to something. past chats lists their earlier conversations with you, which you can't read
    yourself."""

    open: Literal[
        "here", "home", "tasks", "notes", "calendar", "project", "item", "new note",
        "search", "notifications", "settings", "help", "past chats", "new chat",
    ] = Field(description="here keeps the open page, to filter, sort or lay it out.")  # fmt: skip
    project: str = Field(default="", description="Project id or name, with project.")
    item: str = Field(default="", description="Task or note id, with item.")
    edit: bool = Field(default=False, description="Open the item ready to edit.")
    day: str = Field(default="", description="YYYY-MM-DD, with calendar.")
    filter: Literal["All", "Today", "Due", "Open", "Done"] = Field(
        default="All", description="With tasks or project. Due means today or overdue."
    )
    sort: Literal[
        "Default order", "Due date", "Pinned first",
        "Recently added", "Note date", "Title",
    ] = Field(default="Default order", description="The last three are for notes.")  # fmt: skip
    layout: Literal["grid", "list"] = Field(default="grid", description="With notes.")
    sidebar: Literal["collapsed", "expanded"] = "expanded"


class ExportNote(Args):
    """Offer a button that downloads a note as PDF or copies its original text."""

    note: str = Field(description="Note id such as N2.")
    format: Literal["pdf", "copy"]


class SetDarkMode(Args):
    """Plan to turn dark mode on or off."""

    on: bool


class ManageWorkspace(Args):
    """Plan a profile, sync or whole-workspace action. It has to be the only step.
    clear_workspace removes every note, task and project and cannot be undone. add_examples
    adds the example projects. enable_sync saves the profile and its chats in Firebase, which
    is on unless they turned it off. delete_sync turns that off and deletes the saved copy.
    use_cloud_copy and keep_browser_copy settle a sync conflict. delete_chats deletes all past
    chats of this profile. The last two need a profile name."""

    action: Literal[
        "clear_workspace", "add_examples", "enable_sync", "delete_sync", "use_cloud_copy",
        "keep_browser_copy", "delete_chats", "switch_profile", "create_profile",
    ]  # fmt: skip
    name: str = ""


class StartOver(Args):
    """Discard everything you planned in this turn."""


class ConfirmPlan(Args):
    """Carry out the plan that is waiting on screen. Only when this message clearly says yes
    to it and asks for nothing else."""


class Finish(Args):
    """Answer the person and end your turn."""

    answer: str = Field(description="Plain text, in the person's language.")
    plan: Literal["ready", "none"] | None = Field(
        default=None,
        description="ready when the answer offers changes to confirm, otherwise none.",
    )
    items: list[str] = Field(
        default_factory=list,
        description="Ids of up to 8 tasks or notes the answer rests on, most useful first.",
    )
    choices: list[str] = Field(
        default_factory=list,
        description="When you ask something: up to 4 short replies they can tap.",
    )


def flat(schema: Any, definitions: dict | None = None):
    """Inline references and drop defaults, so an omitted field stays omitted."""
    if isinstance(schema, list):
        return [flat(item, definitions) for item in schema]
    if not isinstance(schema, dict):
        return schema
    definitions = schema.get("$defs", definitions) or {}
    if "anyOf" in schema:
        [chosen] = [s for s in schema["anyOf"] if s.get("type") != "null"]
        schema = {**schema, **chosen}
        del schema["anyOf"]
    if "$ref" in schema:
        return flat(definitions[schema["$ref"].rsplit("/", 1)[-1]], definitions)
    return {
        key: {name: flat(field, definitions) for name, field in value.items()}
        if key == "properties"
        else flat(value, definitions)
        for key, value in schema.items()
        if key not in {"$defs", "default", "title", "minItems", "additionalProperties"}
    }


def declare(name: str, arguments: type[Args]):
    schema = flat(arguments.model_json_schema())
    return {
        "type": "function",
        "name": name,
        "description": " ".join(schema.pop("description", "").split()),
        "parameters": {"properties": {}, **schema},
    }


TOOLS: dict[str, type[Args]] = {
    "find_tasks": FindTasks,
    "find_notes": FindNotes,
    "read_note": ReadNote,
    "add_tasks": AddTasks,
    "edit_tasks": EditTasks,
    "delete_tasks": DeleteTasks,
    "edit_notes": EditNotes,
    "delete_notes": DeleteNotes,
    "save_project": SaveProject,
    "delete_projects": DeleteProjects,
    "organise_note": OrganiseNote,
    "show": Show,
    "export_note": ExportNote,
    "set_dark_mode": SetDarkMode,
    "manage_workspace": ManageWorkspace,
    "start_over": StartOver,
}
LOOKUPS = {"find_tasks", "find_notes", "read_note"}
PLANNING = {
    "add_tasks", "edit_tasks", "delete_tasks", "edit_notes", "delete_notes",
    "save_project", "delete_projects", "set_dark_mode", "manage_workspace", "start_over",
}  # fmt: skip


def plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in folded if not unicodedata.combining(c))


def folder_key(name: str) -> str:
    """The same rule the app uses to tell two project names apart."""
    return re.sub(r"^project\s+", "", re.sub(r"\s+", " ", name.strip()).lower())


def day(value: str) -> str:
    if value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise Refused(f"{value!r} is not a date. Use YYYY-MM-DD.") from None
    return value


def clock(value: str) -> str:
    if value and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        raise Refused(f"{value!r} is not a time. Use 24-hour HH:MM.")
    return value


def fits(value: str, limit: int, label: str, needed: bool = False) -> str:
    if needed and not value:
        raise Refused(f"The {label} can't be empty.")
    if len(value) > limit:
        raise Refused(f"Keep the {label} under {limit} characters.")
    return value


def weekday(value: str) -> str:
    try:
        return date.fromisoformat(value).strftime("%a ") + value
    except ValueError:
        return value or "none"


def due(task: Task) -> str:
    return weekday(task.date) + (f" {task.time}" if task.time else "")


class Desk:
    def __init__(
        self, workspace: Workspace, view: View, now: str, message: str = "",
        profiles: list[str] | None = None, sync: str = "off", chats: bool = False,
    ):  # fmt: skip
        self.today, self.time = now.split(" ")
        self.view, self.message = view, message
        self.profiles, self.sync, self.chats = profiles or [], sync, chats
        self.starter = workspace.starter
        self.original: dict[Kind, dict[str, Any]] = {
            kind: {row.id: row for row in getattr(workspace, kind)}
            for kind in ("projects", "notes", "tasks")
        }
        self.was_dark = workspace.dark
        # The model copies short ids reliably, unlike the 36-character ones.
        self.ids: dict[str, tuple[Kind, str]] = {}
        self.labels: dict[tuple[Kind, str], str] = {}
        for kind, rows in self.original.items():
            for key in rows:
                self.label(kind, key)
        self.groups: dict[str, list[str]] = {}
        self.show: dict | None = None
        self.files: list[dict] = []
        self.organise: dict | None = None
        self.start_over()

    def label(self, kind: Kind, key: str) -> str:
        if (kind, key) not in self.labels:
            count = sum(1 for k, _ in self.labels if k == kind) + 1
            self.labels[kind, key] = kind[0].upper() + str(count)
            self.ids[self.labels[kind, key]] = (kind, key)
        return self.labels[kind, key]

    def start_over(self, args: Args | None = None):
        self.rows = {kind: dict(rows) for kind, rows in self.original.items()}
        self.dark = self.was_dark
        self.command: dict | None = None
        return {"plan": "empty"}

    # Reading

    @property
    def tasks(self) -> dict[str, Task]:
        return self.rows["tasks"]

    @property
    def notes(self) -> dict[str, Note]:
        return self.rows["notes"]

    @property
    def projects(self) -> dict[str, Project]:
        return self.rows["projects"]

    def late(self, task: Task) -> bool:
        return bool(task.date) and not task.completed and (
            task.date < self.today
            or (task.date == self.today and bool(task.time) and task.time < self.time)
        )  # fmt: skip

    def folder(self, key: str) -> str:
        project = self.projects.get(key)
        return f"{project.name} ({self.label('projects', key)})" if project else ""

    def task_row(self, task: Task, detail: bool = True) -> dict:
        note = self.notes.get(task.noteId or "")
        row = {
            "id": self.label("tasks", task.id),
            "title": task.title[:300],
            "status": f"done {task.completed}" if task.completed
            else "overdue" if self.late(task) else "open",
            "owner": task.owner or "none",
            "due": due(task),
            "project": self.folder(task.projectId),
            "note": f"{note.title} ({self.label('notes', note.id)})" if note else "",
            "pinned": task.pinned,
        }  # fmt: skip
        if detail:
            row["description"] = (task.description or "")[:500]
            row["source"] = ": ".join(
                filter(None, [task.speaker, (task.excerpt or "")[:400]])
            )
        return {key: value for key, value in row.items() if value}

    def note_row(self, note: Note, limit: int = 300) -> dict:
        row = {
            "id": self.label("notes", note.id),
            "title": note.title[:120],
            "date": " ".join(filter(None, [weekday(note.date), note.time])),
            "project": self.folder(note.projectId),
            "summary": note.summary[:limit],
            "points": [f"{i.kind}: {i.text}"[:240] for i in note.insights or []][:6],
            "tasks": sum(1 for t in self.tasks.values() if t.noteId == note.id),
        }
        return {key: value for key, value in row.items() if value}

    def one(self, kind: Kind, value: str):
        """Find a record by its short id, or by a title that only one record has."""
        found = self.ids.get(value.strip().strip("[]").upper())
        if found and found[0] == kind and found[1] in self.rows[kind]:
            return self.rows[kind][found[1]]
        name = folder_key if kind == "projects" else plain
        matches = [
            row
            for row in self.rows[kind].values()
            if name(row.name if kind == "projects" else row.title) == name(value)
        ]
        if value and len(matches) == 1:
            return matches[0]
        single = kind[:-1]
        if len(matches) > 1:
            raise Refused(f"More than one {single} is called {value!r}. Use its id.")
        raise Refused(f"There is no {single} {value!r}. Look it up first.")

    def many(self, kind: Kind, values: list[str]) -> list:
        found = {}
        for value in values:
            group = self.groups.get(value.strip().upper()) if kind == "tasks" else None
            rows = (
                [self.tasks[key] for key in group if key in self.tasks]
                if group is not None
                else [self.one(kind, value)]
            )
            found.update({row.id: row for row in rows})
        if not found:
            raise Refused(f"No {kind} match.")
        if len(found) > BULK:
            raise Refused(f"That is {len(found)} {kind}. Narrow it to {BULK} or fewer.")
        return list(found.values())

    def project_id(self, value: str) -> str:
        if not value or value.casefold() in {"none", "no project"}:
            return ""
        return self.one("projects", value).id

    def find_tasks(self, args: FindTasks):
        rows = list(self.tasks.values())
        if args.on_screen:
            shown = set(self.view.items)
            rows = [t for t in rows if t.id in shown]
        if args.status != "any":
            wanted = {
                "open": lambda t: not t.completed,
                "done": lambda t: bool(t.completed),
                "overdue": self.late,
            }[args.status]
            rows = [t for t in rows if wanted(t)]
        if args.owner:
            name = "" if args.owner.casefold() == "none" else plain(args.owner)
            rows = [
                t for t in rows
                if (name in plain(t.owner) if name else not t.owner)
            ]  # fmt: skip
        if args.project:
            folder = self.project_id(args.project)
            rows = [t for t in rows if t.projectId == folder]
        if args.note:
            note = self.one("notes", args.note)
            rows = [t for t in rows if t.noteId == note.id]
        if day(args.due_from):
            rows = [t for t in rows if t.date and t.date >= args.due_from]
        if day(args.due_to):
            rows = [t for t in rows if t.date and t.date <= args.due_to]
        if args.undated:
            rows = [t for t in rows if not t.date]
        if args.pinned:
            rows = [t for t in rows if t.pinned]
        rows, partial = self.matching(
            rows,
            args.query,
            lambda t: " ".join(
                [t.title, t.description or "", t.excerpt or "", t.owner,
                 self.folder(t.projectId), self.notes[t.noteId].title if t.noteId in self.notes else ""]
            ),
        )  # fmt: skip
        result = {"total": len(rows), "tasks": [self.task_row(t) for t in rows[:SHOWN]]}
        if partial:
            return {"note": "Nothing has all those words. These have some.", **result}
        if rows:
            group = f"G{len(self.groups) + 1}"
            self.groups[group] = [t.id for t in rows]
            result["group"] = f"{group} = all {len(rows)} matches"
        return result

    def matching(self, rows: list, query: str, text):
        words = re.findall(r"\w+", plain(query))
        if not words:
            return rows, False
        scores = {
            row.id: sum(word in content for word in words)
            for row in rows
            for content in [plain(text(row))]
        }
        full = [row for row in rows if scores[row.id] == len(words)]
        if full:
            return full, False
        some = [row for row in rows if scores[row.id]]
        return sorted(some, key=lambda row: -scores[row.id])[:12], bool(some)

    def find_notes(self, args: FindNotes):
        rows = list(self.notes.values())
        if args.project:
            folder = self.project_id(args.project)
            rows = [n for n in rows if n.projectId == folder]
        if day(args.date_from):
            rows = [n for n in rows if n.date >= args.date_from]
        if day(args.date_to):
            rows = [n for n in rows if n.date <= args.date_to]
        rows, partial = self.matching(
            rows,
            args.query,
            lambda n: " ".join(
                [n.title, n.summary, n.text, *(i.text for i in n.insights or [])]
            ),
        )
        result = {"total": len(rows), "notes": [self.note_row(n) for n in rows[:20]]}
        if partial:
            result["note"] = "Nothing has all those words. These have some."
        return result

    def read_note(self, args: ReadNote):
        note = self.one("notes", args.note)
        return {
            **self.note_row(note, 2000),
            "tasks": [self.task_row(t) for t in self.tasks.values() if t.noteId == note.id],
            "text": note.text[:50_000],
            **({"text is shortened": True} if note.cut else {}),
        }  # fmt: skip

    # Planning

    def alone(self):
        if self.command:
            raise Refused(
                "A workspace action has to be the only step. Call start_over to replace it."
            )

    def put(self, kind: Kind, before, **changes):
        after = before.model_copy(update=changes)
        self.rows[kind][before.id] = after
        return after

    def add_tasks(self, args: AddTasks):
        self.alone()
        added = {}
        for item in args.tasks:
            if clock(item.time) and not item.date:
                raise Refused("A time needs a date.")
            note = self.one("notes", item.note) if item.note else None
            task = Task(
                id=str(uuid4()),
                title=fits(item.title, 300, "title", True),
                description=fits(item.description, 500, "description") or None,
                owner=fits(item.owner, 80, "owner"),
                date=day(item.date),
                time=item.time or None,
                projectId=self.project_id(item.project)
                or (note.projectId if note else ""),
                noteId=note.id if note else None,
                pinned=item.pinned,
            )
            added[task.id] = task
        # New tasks go to the top of the list, as they do in the app.
        self.rows["tasks"] = added | self.tasks
        return {"planned": [{"new": self.task_row(t)} for t in added.values()]}

    def edit_tasks(self, args: EditTasks):
        self.alone()
        targets = self.many("tasks", args.tasks)
        fields = args.model_fields_set - {"tasks"}
        if not fields:
            raise Refused("Say what to change.")
        if args.given("title") and len(targets) > 1:
            raise Refused("Rename one task at a time.")
        shared: dict[str, Any] = {}
        if args.given("title"):
            shared["title"] = fits(args.title, 300, "title", True)
        if args.given("description"):
            shared["description"] = fits(args.description, 500, "description") or None
        if args.given("owner"):
            owner = "" if args.owner.casefold() == "none" else args.owner
            shared["owner"] = fits(owner, 80, "owner")
        if args.given("project"):
            shared["projectId"] = self.project_id(args.project)
        if args.given("pinned"):
            shared["pinned"] = args.pinned
        if args.given("date"):
            shared["date"] = day(args.date)
            if not args.date:
                shared["time"] = None
        if args.given("time"):
            shared["time"] = clock(args.time) or None
        planned = {}
        for task in targets:
            changes = dict(shared)
            if args.move_days and not args.date:
                if not task.date:
                    raise Refused(f"{task.title!r} has no due date to move.")
                moved = date.fromisoformat(task.date) + timedelta(days=args.move_days)
                changes["date"] = moved.isoformat()
            if args.given("done") and args.done != bool(task.completed):
                changes["completed"] = self.today if args.done else ""
                changes["completedTime"] = self.time if args.done else None
            after = task.model_copy(update=changes)
            if after.time and not after.date:
                raise Refused(f"A time needs a date. {task.title!r} has no due date.")
            planned[task.id] = after
        lines = [self.difference("tasks", self.tasks[k], t) for k, t in planned.items()]
        self.tasks.update(planned)
        return self.report(lines)

    def delete_tasks(self, args: DeleteTasks):
        self.alone()
        targets = self.many("tasks", args.tasks)
        for task in targets:
            del self.tasks[task.id]
        return self.report([f"delete {t.title!r}" for t in targets])

    def edit_notes(self, args: EditNotes):
        self.alone()
        targets = self.many("notes", args.notes)
        if len(args.model_fields_set) < 2:
            raise Refused("Say what to change.")
        if (args.given("title") or args.given("summary")) and len(targets) > 1:
            raise Refused("Change one note's title or summary at a time.")
        changes: dict[str, Any] = {}
        if args.given("title"):
            changes["title"] = fits(args.title, 120, "title", True)
        if args.given("summary"):
            changes["summary"] = fits(args.summary, 4000, "summary")
        if args.given("date"):
            if not args.date:
                raise Refused("A note needs a date.")
            changes["date"] = day(args.date)
        if args.given("time"):
            changes["time"] = clock(args.time) or None
        if args.given("project"):
            changes["projectId"] = self.project_id(args.project)
            if changes["projectId"]:
                changes["colour"] = self.projects[changes["projectId"]].colour
        lines = []
        for note in targets:
            after = self.put("notes", note, **changes)
            lines.append(self.difference("notes", note, after))
            if after.projectId == note.projectId:
                continue
            for task in list(self.tasks.values()):
                if task.noteId == note.id and task.projectId in ("", note.projectId):
                    self.put("tasks", task, projectId=after.projectId)
        return self.report(lines)

    def delete_notes(self, args: DeleteNotes):
        self.alone()
        targets = self.many("notes", args.notes)
        for note in targets:
            del self.notes[note.id]
            for task in list(self.tasks.values()):
                if task.noteId == note.id:
                    self.put("tasks", task, noteId=None, excerpt=None, speaker=None,
                             timestamp=None)  # fmt: skip
        return self.report([f"delete {n.title!r}, keep its tasks" for n in targets])

    def save_project(self, args: SaveProject):
        self.alone()
        project = self.one("projects", args.project) if args.project else None
        name = fits(args.name, 40, "project name", not project) or project.name
        taken = [
            p for p in self.projects.values()
            if folder_key(p.name) == folder_key(name) and p is not project
        ]  # fmt: skip
        if taken:
            raise Refused(
                f"There is already a project called {taken[0].name!r}. Use it."
            )
        if project:
            colour = args.colour if args.given("colour") else project.colour
            after = self.put("projects", project, name=name, colour=colour)
            return self.report([self.difference("projects", project, after)])
        colour = (
            args.colour
            if args.given("colour")
            else COLOURS[len(self.projects) % len(COLOURS)]
        )
        after = Project(id=str(uuid4()), name=name, colour=colour)
        self.projects[after.id] = after
        return {"planned": [{"new project": self.folder(after.id), "colour": colour}]}

    def delete_projects(self, args: DeleteProjects):
        self.alone()
        targets = self.many("projects", args.projects)
        for project in targets:
            del self.projects[project.id]
            for kind in ("notes", "tasks"):
                for row in list(self.rows[kind].values()):
                    if row.projectId == project.id:
                        self.put(kind, row, projectId="")
        return self.report(
            [f"remove project {p.name!r}, keep its notes and tasks" for p in targets]
        )

    def set_dark_mode(self, args: SetDarkMode):
        self.alone()
        self.dark = args.on
        return self.report(
            [f"dark mode {'on' if args.on else 'off'}" if args.on != self.was_dark else ""]
        )  # fmt: skip

    def manage_workspace(self, args: ManageWorkspace):
        if self.changes() or self.command:
            raise Refused(
                "This has to be the only step. Finish or start_over the other changes first."
            )
        action, command = args.action, {"action": args.action}
        blank = not any(self.rows.values())
        issue = self.sync in {"error", "conflict"}
        reason = ""
        if action in {"switch_profile", "create_profile"}:
            name = " ".join(args.name.split())
            match = [p for p in self.profiles if p.casefold() == name.casefold()]
            if not name or len(name) > 50:
                reason = "Ask for a name of up to 50 characters."
            elif action == "create_profile" and match:
                reason = "That profile name is already in use."
            elif action == "switch_profile" and not match:
                reason = f"No such profile. They have: {', '.join(self.profiles)}."
            command["name"] = match[0] if match else name
        elif action == "clear_workspace":
            if blank:
                reason = "The workspace is already empty."
            elif issue:
                reason = "They have to settle the saving issue in Settings first."
        elif action == "add_examples":
            if not blank and (
                self.starter == "added" or {"sync", "sprint", "week"} & set(self.notes)
            ):
                reason = "The examples are already here."
        elif action == "enable_sync":
            if self.sync not in {"off", "error"}:
                reason = f"Sync can't be turned on now. Its state is {self.sync}."
        elif action == "delete_sync":
            if self.sync != "saved":
                reason = f"There is no synced copy to delete. Sync is {self.sync}."
        elif action == "delete_chats":
            if not self.chats:
                reason = "No past chats are kept for this profile."
        elif self.sync != "conflict":
            reason = "There is no sync conflict to resolve."
        if self.sync == "busy" and not reason:
            reason = "Sync is still running. Ask them to try again in a moment."
        if reason:
            raise Refused(reason)
        self.command = command
        return {"planned": [command]}

    # Things that open at once or wait behind a button

    def show_view(self, args: Show):
        if args.open == "past chats" and not self.chats:
            raise Refused("Past chats are only kept while saving to Firebase is on.")
        view: dict[str, Any] = {"open": args.open}
        if args.open == "project":
            view["project"] = self.one("projects", args.project).id
        if args.open == "item":
            kind = "notes" if args.item.strip("[] ")[:1].upper() == "N" else "tasks"
            view |= {"kind": kind[:-1], "id": self.one(kind, args.item).id}
        if args.day:
            view["day"] = day(args.day)
        for name in ("filter", "sort", "layout", "sidebar", "edit"):
            if args.given(name):
                view[name] = getattr(args, name)
        self.show = view
        return {"will open": args.open}

    def export_note(self, args: ExportNote):
        note = self.one("notes", args.note)
        self.files.append({"note": note.id, "format": args.format})
        return {"button added": args.format, "note": note.title}

    def organise_note(self, args: OrganiseNote):
        # Take the person's own words, never a retyped copy of them.
        words = [re.escape(word) for word in args.begins_with.split()[:12]]
        found = re.search(r"\s+".join(words), self.message) if words else None
        text = self.message[found.start() :].strip() if found else ""
        if len(text) < 12:
            raise Refused(
                "That text isn't in this message. Ask them to paste the note, or open a new note."
            )
        self.organise = {
            "text": text,
            "date": day(args.date),
            "time": clock(args.time),
            "project": self.project_id(args.project),
        }
        return {"will open": "the reading screen, then a draft to review and save"}

    # The result

    def difference(self, kind: Kind, before, after) -> str:
        """Say what changes, with weekdays, so the model can check its own arithmetic."""
        name = before.name if kind == "projects" else before.title
        parts = []
        for field in type(before).model_fields:
            old, new = getattr(before, field), getattr(after, field)
            if old == new or field in {"completedTime", "time", "date"}:
                continue
            if field == "projectId":
                old, new = self.folder(old) or "none", self.folder(new) or "none"
                field = "project"
            if field == "completed":
                parts.append("done" if new else "reopened")
            elif field == "pinned":
                parts.append("pinned" if new else "unpinned")
            else:
                parts.append(f"{field} {old or 'none'} -> {new or 'none'}")
        if (before.__dict__.get("date"), before.__dict__.get("time")) != (
            after.__dict__.get("date"), after.__dict__.get("time")
        ):  # fmt: skip
            parts.append(f"date {due(before)} -> {due(after)}")
        return (
            f"{self.label(kind, before.id)} {name!r}: {'; '.join(parts)}"
            if parts
            else ""
        )

    def report(self, lines: list[str]):
        changed = [line for line in lines if line]
        result: dict[str, Any] = {"planned": changed[:SHOWN]}
        if len(changed) > SHOWN:
            result["more"] = len(changed) - SHOWN
        if len(changed) < len(lines):
            result["already so"] = len(lines) - len(changed)
        return result

    def changes(self) -> list[dict]:
        """Every record that would differ, with only the fields that would."""
        result = []
        for kind, old in self.original.items():
            new = self.rows[kind]
            for key, row in new.items():
                if key not in old:
                    fields = row.model_dump(exclude_none=True)
                    result.append(
                        {"list": kind, "id": key, "kind": "add", "fields": fields}
                    )
                    continue
                fields = {
                    name: getattr(row, name)
                    for name in type(row).model_fields
                    if getattr(row, name) != getattr(old[key], name)
                }
                if fields:
                    result.append(
                        {"list": kind, "id": key, "kind": "edit", "fields": fields}
                    )
            result += [
                {"list": kind, "id": key, "kind": "delete", "fields": {}}
                for key in old
                if key not in new
            ]
        if self.dark != self.was_dark:
            result.append(
                {"list": "settings", "id": "dark", "kind": "edit", "fields": {"dark": self.dark}}
            )  # fmt: skip
        return result

    def run(self, name: str, arguments: dict) -> dict:
        """Run one call. A mistake comes back as an explanation, never as an exception."""
        if name not in TOOLS:
            return {"error": f"There is no tool called {name}."}
        try:
            args = TOOLS[name].model_validate(arguments or {})
            return getattr(self, "show_view" if name == "show" else name)(args)
        except ValidationError as exc:
            problems = [
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
            ]
            return {"error": "; ".join(problems)[:600]}
        except (Refused, OverflowError) as exc:
            return {"error": str(exc)}

    def summary(self) -> list[str]:
        """The whole plan in one place, for the model's last look before it answers."""
        lines = [json.dumps(self.command)] if self.command else []
        for change in self.changes():
            kind, key, how = change["list"], change["id"], change["kind"]
            if kind == "settings":
                lines.append(f"dark mode {'on' if self.dark else 'off'}")
            elif how == "delete":
                row = self.original[kind][key]
                name = row.name if kind == "projects" else row.title
                lines.append(f"delete {kind[:-1]} {self.label(kind, key)} {name!r}")
            elif how == "edit":
                lines.append(
                    self.difference(
                        kind, self.original[kind][key], self.rows[kind][key]
                    )
                )
            elif kind == "tasks":
                lines.append("new task " + json.dumps(self.task_row(self.tasks[key]), ensure_ascii=False))  # fmt: skip
            else:
                lines.append(f"new project {self.folder(key)}")
        return lines
