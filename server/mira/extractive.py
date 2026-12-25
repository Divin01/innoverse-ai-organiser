"""Independent extractive draft when the cloud model isn't available."""

import re

from .extraction import Action, Audit, Extraction, NoteInput, apply_audit
from .intent import VERBS
from .meeting import ASSIGNMENTS, COLLECTIVE, SPEECH, actor_in, candidates, get_turns
from .timing import TIMING


def fallback(note: NoteInput) -> dict:
    turns = get_turns(note.text)
    actions = []
    seen = set()
    for source, line in candidates(note.text, turns):
        owner = actor_in(line)
        body = re.sub(
            r"(?i)^(?:[-*•]|todo:|action:|task:|please|remind me to)\s*", "", line
        )
        lead = SPEECH.search(body) or COLLECTIVE.search(body)
        if lead:
            lead_text = lead[0].lower()
            body = body[lead.end() :].strip()
            # Spoken confirmations often use a noun phrase or "get X done".
            if lead_text.endswith("on track for") and re.search(
                r"(?i)\b(?:report|proposal|draft|invoice|presentation|deck|documentation|brief)\b",
                body,
            ):
                body = "Deliver " + body
            body = re.sub(r"(?i)^get (.{2,100}?) done\b", r"Complete \1", body)
            body = re.sub(r"(?i)\s+as (?:discussed|agreed)[.!]?$", "", body)
            for ending, start in (
                ("sending", "Send"),
                ("doing", "Do"),
                ("taking", "Take"),
            ):
                if lead_text.endswith(ending):
                    body = start + " " + body
        elif owner:
            for pattern in ASSIGNMENTS:
                match = pattern.search(body)
                if match:
                    if " is " in match[0] and match[0].endswith("ing"):
                        body = (
                            body[match.start() + len(match["actor"]) :]
                            .strip()
                            .removeprefix("is ")
                        )
                    else:
                        body = body[match.end() :].strip()
                    break
        body = re.sub(
            r"(?i)^(?:(?:try to|just|please|to|really|can you|could you|would you)\s+)+",
            "",
            body,
        )
        if not re.match(
            rf"(?i)^(?:{VERBS}|doing|do|sending|updating|writing|booking|sharing|preparing|designing)\b",
            body,
        ):
            continue
        body = re.split(
            r"(?i)\s+(?:because|so that|and then|if you)\b", body, maxsplit=1
        )[0].strip()
        if turns and (
            len(body.split()) > 14
            or re.search(
                r"(?i)(?:^\w+ (?:for|a lot of|also$)|\b(?:those|these|what['’]s|a group call|the link$|any update)\b)",
                body,
            )
            or re.search(
                r"(?i)\b(?:something|everything|all of this|it|them|thing|these things|think|whatever|also$|have to check)\b",
                body,
            )
        ):
            continue
        due = TIMING.search(body)
        title = body.strip(" .,!?")
        if due and not body[due.end() :].strip(" .,!?"):
            title = body[: due.start()].strip(" .,!?")
        elif due and body[due.end() :].startswith(" to "):
            title = (body[: due.start()].rstrip() + body[due.end() :]).strip(" .,!?")
        if (
            len(title) < 4
            or len(title.split()) < 2
            or len(title) > 180
            or re.fullmatch(
                r"(?i)\w+ (?:the )?(?:\d+|also|that|this|it|them|now)", title
            )
            or re.search(
                r"(?i)^(?:send|share|do|make|update) (?:it|them|that|this)(?: now)?$",
                title,
            )
        ):
            continue
        key = (title.casefold(), owner.casefold(), due[0].casefold() if due else "")
        if key in seen and not turns:
            continue
        seen.add(key)
        actions.append(
            Action(
                title=(title[0].upper() + title[1:]).replace(" also the ", " the "),
                excerpt=source,
                owner=owner or None,
                due=due[0] if due else None,
            )
        )
        if len(actions) >= 60:
            break

    project = re.search(
        r"(?mi)^\s*project\s*[:=-]\s*([^.,;!?\n]{1,40})(?=[.,;!?\n]|$)|"
        r"(?m:^|\.\s)([A-Z][\w'-]+(?: [A-Z][\w'-]+){0,3}) is the project name",
        note.text,
    )
    name = (
        next((part.strip() for part in project.groups() if part), None)
        if project
        else None
    )
    source_text = "\n".join(note.text[t.body : t.end] for t in turns) or note.text
    lines = [
        line.strip()
        for line in re.split(r"\n+|(?<=[.!?])\s+", source_text)
        if 15 <= len(line.strip()) <= 250
    ]
    key_points = [
        line
        for line in lines
        if len(line) <= 220
        and re.search(
            r"(?i)\b(?:agreed|decided|blocked|priority|on hold|important|goal|risk|decision|deadline)\b",
            line,
        )
    ][:3]
    summary = " ".join(
        (
            key_points
            or [a.excerpt for a in actions]
            or lines
            or [source_text.strip()[:350]]
        )[:2]
    )
    title = name or (actions[0].title if actions else summary.split("\n")[0])
    draft = Extraction(
        title=title[:90].strip() or "Meeting notes",
        summary=summary.strip() or "Meeting notes",
        tasks=actions,
    )
    result = apply_audit(
        draft,
        Audit(revisions=[], missed=[], highlights=key_points, project=name),
        note,
        recover=False,
    )
    # If another speaker offered the same work, avoid silently picking one of them.
    unique = {}
    for item in result["tasks"]:
        key = (
            re.sub(r"(?i)\b(?:the|also|really|a)\b|\W+", " ", item["title"])
            .casefold()
            .split()
        )
        group = (" ".join(key), item["date"], item.get("time"))
        if group in unique:
            previous = unique[group]
            if item["owner"] != previous["owner"]:
                previous.update(
                    owner="",
                    check="Several speakers offered this work. Confirm ownership.",
                )
            continue
        unique[group] = item
    result["tasks"] = list(unique.values())
    result["mode"] = "extractive"
    return result
