# Mira · Innoverse AI Organiser

Mira brings meeting notes, transcripts and personal reminders into one workspace. Paste a note, check each suggested action against its original sentence, then save the actions to your task list.

**Current stage** — The responsive Next.js interface works locally. **Organise** uses simple text rules to preview the review flow. Live AI extraction is still pending. The preview requires no API key.

![Mira showing a note composer, today's tasks and recent notes](docs/mira-production-desktop.png)

[Mobile preview](docs/mira-production-mobile.png) · [Requirements and acceptance checks](docs/REQUIREMENTS.md) · [Build plan](docs/BUILD_PLAN.md)

## Run locally

Use Node.js 22.14 or later in the 22.x series and npm. From the repository root, run each command in order.

```sh
npm ci
npm run dev
```

Open [localhost:3000](http://localhost:3000). The first visit creates a sample workspace. **Settings** lets you change the display name, switch themes and remove the example notes and tasks.

For a production preview, run `npm run build` followed by `npm start`. To run the checks, use `npm run lint`, `npm run typecheck` and `npm test`.

## Try a note

1. Choose **Try an example → Design review**, or paste text into the composer. The paperclip imports a small plain text or Markdown file.
2. Use the calendar beside the paperclip if the note was written on a different day. This anchors relative dates such as “tomorrow”.
3. Select **Organise**. Check the summary, compare the suggestions with their source sentences, correct owners and dates, and remove any irrelevant actions.
4. Choose a project and save. Open **My tasks** to see everything, including actions with no deadline. Open a task to see its source note.
5. Flag an action to keep it in **Today’s tasks**. The list also shows overdue work, today's deadlines and tasks completed today. The ring tracks progress. Switching a checkbox back reopens the task.

Search with **Ctrl / Cmd K**. Outside text fields, **N** creates a note, **T** creates a task and **?** opens the shortcuts. On a phone, use the bottom navigation and **More** to access projects and preferences.

## Design decisions

- **Check before saving.** Every suggested task carries its original sentence. This makes an incorrect name or date easier to spot before it reaches the task list.
- **Keep priorities personal.** Flags bring even undated work into Today. The user decides which items deserve attention.
- **Adapt to the screen.** Desktop uses a collapsible sidebar. Home fits the viewport, with the greeting in the content and only the date toolbar fixed above it. Long task lists scroll within their panel. On phones, recent notes swipe horizontally and primary navigation moves within thumb reach. Other pages scroll below their fixed headers. Modal titles and form actions stay visible while fields scroll.
- **Keep the preview self-contained.** Next.js and TypeScript handle the interface. Radix UI provides dialogs and menus, Lucide provides icons, Motion animates task movement and Sonner provides undo feedback. Figtree and the landscape artwork ship with the app.
- **Save locally.** Browser storage keeps notes, projects, tasks and settings on this device for this site. Clearing site data removes them. Data does not sync between devices. The calendar follows the device's local date.

## Testing and samples

The [three built-in samples](lib/organiser.ts) are available in the composer. The [automated checks](tests/organiser.test.mjs) cover the local rules and Today view. These outcomes were verified with the local preview.

| Input | Observed result |
| --- | --- |
| Design review | Three actions retain their source sentences. Amina's deadline crosses into 1 January when the note date is 31 December. |
| Voice-note transcript | Two tasks appear. The mention of Leo as a recipient does not assign him a task. |
| Project catch-up | Two actions remain unassigned and undated. A tentative colour change is excluded. |

Chromium checks covered desktop and mobile layouts, saving and reloading, editing tasks within a note, project creation, calendar navigation, search, and light and dark themes. Scrolling was checked on the production build at six viewport sizes from 320 pixels wide through desktop, including landscape. WebKit checks also confirmed fixed page and modal controls on phone layouts.

## How AI helped during development

Codex helped interpret the brief, study interface patterns in earlier projects, implement the Next.js screens and check them in Chromium. The current draft generator selects short excerpts and recognises a limited set of phrases. It can miss actions, and its summaries are extracts from the input.

One bug in the AI-assisted implementation surfaced when a task was checked inside a note. The checkbox button submitted the parent form, closing the note. Explicit button types fixed it. A follow-up browser check confirmed that the note remained open after the task changed.

## Remaining work

The [Innoverse brief](https://drive.google.com/file/d/19c9WmmrszBCQUftDWaZ2lfkShlERLypU/view) requires a working AI organiser. The next step is to connect a model through a server boundary, validate its output, and run all three samples again. Record a real model error, its correction and the observed outcomes. Keep credentials outside the repository. A separate Python service is still optional.

With more time, the next improvements would be undo for draft edits, stronger handling of ambiguous dates and export for local backups.
