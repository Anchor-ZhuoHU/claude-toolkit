---
name: my-compact
description: Before the context is compacted, find everything that exists only in this conversation and write it to disk. Use whenever the user types /my-compact, says it is time to compact (可以 compact 了吧, 该压缩了, compact 应该不会漏什么吧), asks whether compacting is safe, or lists what is already saved and asks if anything would be lost. Also run it without being asked when the context hook reports 90% or more, once per crossing. It audits what has been saved, fills the gaps, reports them, and gives the user a /compact instruction to paste. The app does the compacting, Claude cannot. Not for a plain /compact, which is a built-in command.
---

# my-compact: save first, then compact

**Compaction doesn't lose files. It loses what was said and never written down.** This skill finds those things and writes them to disk while there is still room.

"It should be safe to compact now, right?" is a question, not an instruction. The user wants it checked. Never skip the audit and answer "go ahead".

Write the report, the log entries and the `/compact` instruction in the user's language.

## Why it is needed

People list what they believe is saved: the code is in git, the rules are in memory, the decisions are in the log. That list is usually right. The gaps are in what nobody thinks to list:

- The log stops a few rounds ago, and the latest lessons are not in it
- A change is deliberately left uncommitted, and nothing says why or whose decision it is waiting for
- A question for the user was asked only in the conversation
- "I couldn't verify this, please look yourself" was said once and written nowhere

All of this disappears on compaction, and nobody notices that it is gone.

## 1. Audit: run commands, don't rely on memory

Check every row that applies. What cannot be confirmed counts as a gap.

| Check | How | What a gap looks like |
| --- | --- | --- |
| Logs and notes | Find the running log, decision list or notes for this work and read the latest entry | **The most common gap**: the last round or two of decisions and lessons are missing |
| Files made in this session | List them with full paths and confirm that they exist | A file sits in a temporary folder, or its content was only shown in the chat |
| Code and history | In each repository: `git status -sb`, `git log --oneline`, then the tests and the build | Uncommitted changes that nobody explained, or a branch out of step with its remote |
| Changes left uncommitted on purpose | `git status --short` in every repository involved | **The easiest to miss**: the change is there, but what it is waiting for isn't written down |
| Specs and documents | Compare them with what was actually built or decided | The work is done, the document still describes the old plan |
| Rules and preferences | CLAUDE.md, and the project's memory folder under `~/.claude/projects/` | Feedback the user gave in this session isn't recorded anywhere |
| Open questions | Go through what was asked and never answered | They exist only in the conversation |
| Sources and people | The links, documents, tickets and contacts this work depends on | The next session cannot find them again |
| Running services | Which ports and processes were started | Nothing says what is running or how to restart it |

## 2. Fill the gaps

Write each one where the next session will read it:

- **Log entries**: add them to the existing log, with the user's own words for what they asked and decided, not a paraphrase. Add what went wrong and how to recognize it next time.
- **Rules**: in CLAUDE.md or memory, in the form the user already uses there.
- **Uncommitted changes**: in the log, with what they are waiting for, and a note that nobody should commit them on the user's behalf.
- **No log yet**: create one short file in the working folder and say where it is.

Write down only what should have been written already. Don't refactor, tidy up or commit along the way. Put code problems in the report and let the user decide.

## 3. Report

Show the result before saying that compaction is safe:

1. **Everything the user listed, confirmed item by item** with real numbers: how many commits, tests, sections, entries
2. **The gaps, and where each one was written.** This is what they really want to know
3. **What still exists only in their head**, for example something they said they would look at

## 4. Write the /compact instruction for this session

Saving is not enough. After compaction a session holds a **summary**, and a summary feels like knowledge, so the session answers from it and stops reading files. A new session has nothing and looks things up. The trouble is not what the summary leaves out, it is that the session believes nothing is missing.

`/compact` accepts instructions: `/compact [instructions]`. Keep them short, and say what must survive, not what style to use. After every audit, give the user one that is ready to paste, in three parts:

| Part | Content |
| --- | --- |
| **Keep** | The user's own words and line-by-line edits, decisions that aren't on disk yet, the text being worked on right now, blanks only the user can fill |
| **Drop** | Comparisons of options, debugging steps, dead ends. **Name the file that holds each conclusion** |
| **How to behave afterwards** | This part prevents the problem above. **Never leave it out** |

The third part always says this, with the files of the current work:

> Treat every fact in this summary as second-hand and possibly outdated. Before doing anything, read `<3 to 5 source files>` and go by what they say. Don't answer from the summary alone, and don't skip a check because the summary already mentions it.

Then add a first message for the user to send after compaction: `Continue <project>, read <entry file>`.

Write the instruction for the work at hand, not from a template. The test: every file it names exists and really contains that conclusion.

## 5. Hand over

Claude cannot compact. `/compact` is a command of the app, and no tool or hook can start it. So:

1. Give the report and the `/compact` instruction, then say clearly that the audit is done and that compacting won't lose anything now.
2. The user pastes the instruction, or the app compacts by itself when the window is full.
3. Never write "compacting now" or "compacted". That would report something that didn't happen.

The split: the hook reminds, **Claude saves and writes the instruction**, the user pastes it, the app compacts.

## Two traps

**The log is almost always behind.** Nobody updates it while busy with the work. On every run, compare its latest entry with what happened in this session.

**Ignored files can vanish without a trace.** Git leaves untracked, ignored files alone. But if a folder was ever committed by mistake, switching branches can delete it from the working tree, and `git status` shows nothing because it is ignored. List local folders to confirm that they are still there.

## Limits

- A plain `/compact` is not a reason to run this. The user wants to compact right away.
- Never commit or push as part of the audit unless the user asked for it in that message.
