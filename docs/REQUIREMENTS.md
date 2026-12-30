# Mira requirements

[Open the live organiser](https://innoverse-ai.divindaniel.com) · [Test notes](#test-notes) · [Build plan](BUILD_PLAN.md)

The source is The Innoverse’s [Junior Developer job specification](https://drive.google.com/file/d/19c9WmmrszBCQUftDWaZ2lfkShlERLypU/view), section 6 on page 3 and the assessment criteria on page 4.

## Brief and delivery

| Requirement | Where to check it |
| --- | --- |
| Accept messy notes, meeting minutes and voice-note transcripts | Paste text in Home, attach a PDF, DOCX or text file or choose any example. |
| Generate a short AI summary and actions with owners and deadlines when provided | Review the draft alongside source excerpts. Compare the owner of the login fix with the recipient of the recap in the examples. |
| Keep tasks from multiple notes together and show due dates, completion and priority | Save two notes and open My tasks. Pin one task and complete another. Check Today, Due, Open and Done after reload. |
| Provide working software and an accessible project link | [Hosted app](https://innoverse-ai.divindaniel.com), [public repository](https://github.com/Divin01/innoverse-ai-organiser) and [local instructions](../README.md#quick-start-full-setup). |
| Include and test at least three sets of notes | [Five example meetings](../lib/samples.ts) in the app, two transcripts to paste ([project call](../tests/khanya.txt), [client rollout](../tests/rollout.txt)) and the [expected results](#test-notes). |
| Keep secrets out of source control | Server environment variables, an [unfilled template](../.env.example) and ignored local credential files. |
| Document setup, decisions, AI assistance, a specific mistake and future improvements | See the [README](../README.md), including [the extraction corrections](../README.md#one-place-the-ai-got-it-wrong). |

The brief leaves the framework, model and storage choice open. It suggests six to eight hours of work and allows an optional demo video of up to three minutes.

## Test notes

The first five are available in the app under **Try an example**, in the same order. The other two are transcripts to paste. The wording and grouping of a draft can vary between runs.

| Meeting | What to check |
| --- | --- |
| [Meeting transcript](../tests/oryx.txt) | Six open tasks and no meeting date. Mira works out Tuesday, 5 January 2027 without asking, moves the runbook to Friday and leaves the CyberShield request without an owner. |
| Launch handover | The login fix is due on Friday, although Thabo first hoped to finish today. The venue task has no exact date. |
| Team transcript | The poster has no confirmed deadline, and the unidentified volunteer stays unnamed. Lwazi prints the reading packs instead of Tumi. Asking the author for permission is a task without an owner. |
| Voice-note transcript | The recipient of the recap is not its owner. The budget sheet is due on Friday instead of today. |
| Design review | Amina's deadline has a time, and Zoë's invitations move from Friday to Monday. Two tasks have no owner. The dark theme and the finished address form are not tasks. |
| [Project call](../tests/khanya.txt) | Two possible meeting days. Mira asks whether it was Tuesday 5 or Wednesday 6 January, and which part of “Tuesday, 14 January” is correct. |
| [Client rollout](../tests/rollout.txt) | Five open tasks and a changed deadline. The completed migration, the rejected colour change and the paused room booking are not tasks. |

## Product acceptance checks

| Scenario | Expected behaviour |
| --- | --- |
| Fresh visit | Each guest receives a separate copy of the example workspace. Clearing it persists across reloads. No sign-in is required. |
| Composer | Choose two examples in a row. The second replaces the first. Undo restores replaced text of your own. The composer is empty once the draft is ready. |
| Team transcript | Match first-person promises to named speakers, keep unknown owners blank, keep open work that nobody took on, check for later timing changes, leave out work that was dropped again and offer a project to confirm. |
| Project filing | Review a named project, save two notes about it and check that their tasks share the same folder. Conflicting labels require manual selection. |
| Ask Mira | On My tasks, Notes, Calendar and projects, open the assistant and check the current filter or date. Review a citation. Verify that Home has no launcher and that an open chat stays when the page changes. |
| Assistant actions | Ask for a new project with two tasks. Nothing is saved until Confirm. Undo restores the workspace. Dismiss a plan, then ask again. Editing a target invalidates an earlier plan. A deletion needs its red button and typing “yes” does not confirm it. |
| Saved note or task | Reading mode opens first. Save changes or cancel to return to reading. |
| Profile switcher | Create a profile, confirm its initials and save a task. Switch back and verify that the first dashboard is unchanged. |
| Group chat | Keep two deliverables from the same reply separate. An accepted handoff replaces an earlier request. |
| Attachments and PDF | Inspect a long paste or file in the note editor. Export a printable draft or saved note with task status and original text. |
| Undated transcript | Choose the example **Meeting transcript** without selecting a date. Mira works out the day of the meeting, explains it, keeps all six actions and asks nothing. |
| Unclear meeting day | Paste the [project call](../tests/khanya.txt) without choosing a date. Two days fit, so Mira asks which one it was before it reads any task, and names the deadline that depends on it. All remaining steps follow after the answer. Change the note date in review and choose Update deadlines to correct it later. |
| Conflicting date | Say “Tuesday, 14 January” in a note from January 2027. Mira asks which day was meant, then updates every task that depends on it. |
| Launch handover | Preserve Thabo, Sarah, Mandla and Joost as owners, flag the vague venue deadline and highlight the launch hold. |
| Design review | Capture the three named actions and both ownerless commands. Resolve “today”, “tomorrow” and “by Monday” from the selected date. |
| Voice-note transcript | Preserve the first-person commitments without guessing the speaker’s name. Keep Leo as a recipient. |
| Missing information | Show Unassigned and No due date when appropriate. Allow saving a summary with zero actions. |
| Cancellation or model failure | Keep the input available. Save only once the user confirms the reviewed draft. A discarded draft comes back with Undo. |
| Navigation and layout | Keep the sidebar visible during analysis on desktop. Keep toolbars and dialog actions accessible while the content scrolls. Let Home scroll naturally. |
| Theme | With **Automatic** in Settings, the page is dark from 18:00 to 08:00 and whenever the device prefers dark. Light and Dark stay all day. The page opens in the right theme from the first moment. |
| Persistence | A task links back to its original note. Completion, edits and pins survive reload. Every profile is saved in Firebase as readable records, also one that isn’t open. A guest gets the workspace back with its cookie intact. |
| Past chats | Ask Mira something, confirm a plan and reload. **Past chats** shows the conversation with its outcome. Continue it, then delete it. Each profile has its own list. |
| Conflicting saves | Change different tasks in two tabs and both changes stay. If the same task changed in both, the user chooses which version to keep. |
| Lost connection | The app keeps working without the database. Changes are saved when the connection returns. |

Each guest browser has its own set of profiles. The device’s local day determines Today. Accounts, team collaboration, audio transcription, external calendar integrations and automatic reminders are outside the current scope. See [storage limits](../README.md#privacy-and-data).
