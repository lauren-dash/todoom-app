---
name: task-inbox-collect-outstanding-tasks
description: "Refresh the Task Inbox with what the user owes, from Gmail, Slack, Docs, Notion, texts and WhatsApp."
metadata:
  crystallized: true
---

# Collect outstanding tasks

Pulls the last month from every source the user set up, has Claude pick out
what they owe, and writes the task list the Task Inbox app
(`system/apps/task_inbox`, TODOOM) shows. The app owns everything else in its
data folder, `data/.apps/task-inbox/` (`checked.json`, `edits.json`,
`manual.json`, `dismissed.json`, `completed.json`); this skill writes only
`tasks.json` there (and reads `dismissed.json` and `completed.json`), and keeps
every task's `id` stable across refreshes so a checked task stays checked.

The code is the app's own: the `task_inbox.task_finder` package, run as the
app's `task-inbox-collect` command.

## Contents

- Set it up
- Run it
- What counts as a task
- Learning from "Not a task"
- Sources and access
- Output: `data/.apps/task-inbox/tasks.json`
- Stored state (`data/.apps/task-inbox/task-finder/`)
- Gotchas
- Tests

## Set it up

The task finder reads who the list is for and which accounts to read from
`data/.apps/task-inbox/task-finder/settings.json`. Every field is optional; a
source whose account is missing is skipped and shows on the list as a gap
("not set up"). Ask the user for these, then write the file:

```json
{
  "name": "Alex Rivera",
  "pronouns": ["she", "her", "hers", "herself"],
  "about": "Alex works at Acme (work email alex@acme.example, Slack user <@U0123ABCD>); her personal email is alex@home.example.",
  "work_email": "alex@acme.example",
  "personal_email": "alex@home.example",
  "notion_account": "alex@acme.example:Acme",
  "notion_tasks_data_source": "collection://<id of their to-do list's data source>",
  "mac_home": "/Users/alex"
}
```

- `name`: how their messages name them. The prompts call them by it.
- `pronouns`: subject, object, possessive and reflexive, in that order. Used
  to spot a task worded about them instead of to them, and in the Slack
  header the model reads. Leave it out for "them"/"theirs".
- `about`: one or two sentences telling the model who they are and which
  addresses are theirs. Left out, it is built from the two email fields.
- `work_email`, `personal_email`: the Gmail accounts connected in latchkey.
  The work one also reads Google Docs comments.
- `notion_account`, `notion_tasks_data_source`: the latchkey account Notion is
  reached through and the data source of the to-do list to read (a checkbox
  property named ` ` marks a row done, a `Write a task` property holds its
  text). Other Notion layouts need `cot_cloud.fetch_notion` adapted.
- `mac_home`: the home folder on their Mac. Texts, WhatsApp and contacts are
  read from it through the Imbue Studio file server, so the Mac must be awake
  with Imbue Studio running.

## Run it

```bash
uv run --no-sync --project system/apps/task_inbox task-inbox-collect all
```

The app's Refresh button runs the same thing through
`system/apps/task_inbox/refresh_tasks.sh` (which skips a run while another is
going); a routine that runs that script on a schedule keeps the list fresh.

In a chat, run the steps one at a time so the user sees progress:

**Refreshes are incremental.** The first run reads the whole 30-day window.
After that, email, Slack, texts and WhatsApp are read only since each source's
last successful fetch (plus a day of overlap; `--full` re-reads the window);
new records are added to the stored snapshot, and records that slide out of the
window leave it. Google Docs comments and Notion are read in full every time,
since they are current state (a resolved comment or checked row must drop off).
An open task whose conversation has aged out of the window is carried forward
from `open_tasks.json` until the user checks it off or removes it.

**Checked-off tasks never come back.** The app writes `completed.json` (task id ->
title, source, when) as the user checks tasks off. The skill reads it
read-only: Claude sees those tasks as DONE (in each conversation's previous
tasks and in an "already done" list) and the duplicate check folds any new
reminder about one into it, so the app shows it as done.

1. **[script] Fetch** -- `task-inbox-collect fetch [--days 30] [--source <key> ...]`.
   Reads every source at once into the raw store. A source that fails
   (the Mac asleep, a revoked account, one not set up) is recorded as failed and
   keeps its last good snapshot; the rest still refresh. Exit 1 only if every
   source failed.
2. **[ai-script] Pick the tasks** -- `task-inbox-collect judge [--model claude-sonnet-5]`.
   Sends only the conversations that changed since the last run to Claude, in
   small batches (8 conversations) run 8 at a time, under the rules below;
   chats (texts, WhatsApp, Slack) are read one calendar week at a time, so past
   weeks stay cached. Then one more call folds duplicates (a weekly reminder,
   the same ask by email and by text) into one task: it asks only about the
   tasks that are new or reworded since the last check, against the rest of
   the list, with the model's thinking capped. Same-looking titles are not
   folded on their own (two coffee receipts are two charges). A refresh with
   nothing new makes no call at all. Metered (Sonnet 5, measured October 2026):
   a cold month of a busy inbox is about $6 and ~10 minutes; a refresh with a
   handful of changed conversations $0.05-0.40. `judge --dry-run` prints what
   would be sent, with no calls. After that, one small call rewords any task
   that still names the owner or uses their pronouns so it speaks to them as
   "you" (cached in `voice.json` by the original wording; a task is only
   reworded once). Titles and "why" lines always address the reader as
   "you" / "your".
3. **[script] Write the list** -- `task-inbox-collect build`. Writes
   `data/.apps/task-inbox/tasks.json` atomically and prints the gaps.

Then tell the user how many tasks are on each tab and any gaps (a source that
failed or is not set up, WhatsApp out of date) in plain words.

Source keys for `--source`: `gmail-work`, `slack`, `google-docs`, `notion`,
`gmail-personal`, `imessage`, `whatsapp`.

## What counts as a task

- Include: requests to the owner they haven't answered or done, things they
  said they'd do, deadlines / sign-ups / RSVPs / forms / bills / payments,
  recruiter follow-ups addressed to them.
- Exclude: anything they already handled (replied, finished, Notion row
  checked, Docs thread resolved), sales and cold outreach, newsletters,
  receipts, verification codes, notifications with nothing to do, chit-chat.
- Tabs: work Gmail, Slack, Google Docs, Notion -> Work; personal Gmail, texts,
  WhatsApp -> Personal (`SOURCES` in `cot_common.py`).
- Look-back: 30 days. Notion rows count only if unchecked and edited in that
  window.

The rules live in the `SYSTEM` prompt in
`system/apps/task_inbox/src/task_inbox/task_finder/cot_judge.py`. Changing that
prompt in a way that should re-read what is already judged? Bump
`PROMPT_VERSION` so every conversation is read again under it -- a cold
re-read (~$6 for a busy month), so ask the user first.

## Learning from "Not a task"

The app writes `data/.apps/task-inbox/dismissed.json` (task id -> `{at, reason,
title, why, from, source, excerpt, merged_ids, ...}`) when the user marks a task
"Not a task". The skill only reads it:

- **Judge:** the removals ride in the system prompt as corrections. Removals with
  a reason come first (the user's reason is a rule that overrides the
  defaults), then bare ones; newest first; capped at `MAX_FEEDBACK_CHARS`. A
  dismissed task in a re-read conversation is flagged DISMISSED so the model
  never re-lists it.
- **Build:** any task whose id or `merged_ids` matches a dismissed id or its
  `merged_ids` is dropped; `dismissed_hidden` counts them.
- Dismissals are *not* in the judgement cache key: a new one steers every
  conversation read from then on (new or changed ones), and never forces a
  re-read of unchanged ones.

## Sources and access

All go through `latchkey` (no secrets in this skill):

| Source | Account / path | What is read |
|---|---|---|
| Work Gmail | `work_email` | inbox threads (not promotions/social/forums) + the owner's replies in them |
| Personal Gmail | `personal_email` | same; threads Gmail doesn't mark important/personal and the owner never wrote in are read from metadata (subject + preview) only |
| Slack | default latchkey Slack | search: mentions, `to:me`, `from:me`; user ids resolved to real names |
| Google Docs | `work_email` (Drive) | open comment threads on docs modified in the window that involve the owner |
| Notion | `notion_account` (hosted MCP) | unchecked rows of the `notion_tasks_data_source` to-do list |
| Texts | Mac file server, `~/Library/Messages/chat.db` (+ -wal) | messages, reactions dropped |
| WhatsApp | Mac file server, WhatsApp group container `ChatStorage.sqlite` (+ -wal) | text messages |
| Contacts | Mac file server, `AddressBook-v22.abcddb` in each `AddressBook/Sources/*/` folder under `~/Library` | phone/email -> name for texts and WhatsApp |

The Mac sources need the Mac awake with Imbue Studio running. `chat.db` can be
~1 GB and take ~100 s to download; it is re-downloaded only when its ETag
changes (new messages land in the -wal, fetched every run). Mac copies live in
`/var/tmp/collect-outstanding-tasks/` (rebuildable; never `/tmp`).
`system/apps/task_inbox/mac_catchup.sh`, run every few minutes, retries just
those two sources once a refresh missed them because the Mac was asleep.

## Output: `data/.apps/task-inbox/tasks.json`

Top level: `generated` (ISO), `window_days`, `tasks[]`, `skipped[]`, `gaps[]`
(plain-English strings), `sources{<key>: {label, tab, status: ok|failed|not-run,
reason, last_ok_at, attempted_at, records}}`, `judge` (last model-run stats).

Each task: `id`, `tab`, `source` (`email`/`slack`/`google-docs`/`notion`/`text`/
`whatsapp`), `source_key`, `title`, `why`, `url`, `source_url`, `due`, `date`,
`from`, `stale`, `merged_ids`, `also_from`, `raw` (the source record), and for
texts/WhatsApp `context` (`[{who, date, text, this}]`, 6 before / 2 after).

- A merged task keeps the id of its oldest duplicate; the others' ids are in
  `merged_ids` (the app should treat the task as checked if any of them is)
  and their summaries in `also_from`. Wording and date come from the newest.
- `url` is a web page from the message when acting on the task means opening
  it, else the source's own link. Never an `sms:`/`whatsapp:` link (the desktop
  app opens those as a blank window): texts get null unless the message has a
  web page; WhatsApp gets `https://wa.me/<phone>` for one-to-one chats.
- `from` is a person or brand name: contact names for texts/WhatsApp, the
  sender for email, the Slack real name, the last commenter for Docs, the
  to-do list for Notion; a short-code text sender is named by the brand Claude
  reads in the text. For the owner's own commitments it names the other side.
- `stale: true` marks tasks from a source that failed this run, or whose
  conversation Claude could not re-read.

## Stored state (`data/.apps/task-inbox/task-finder/`)

- `settings.json` -- the owner and their accounts (see "Set it up").
- `raw/<source>.json` -- every fetched record by id plus `latest_ids` (the last
  good snapshot). Records outside the snapshot are evicted 14 days past the
  window. Email messages are fetched once and reused.
- `judgements.json` -- Claude's verdict per conversation (per chat-week),
  keyed by a hash of what was sent; only current conversations are kept.
- `look_later.json` -- Slack messages the user reacted to with `:look-later:`
  (found with the search `hasmy::look-later:`; `reactions.list` refuses this
  token). Each is a Work task as marked, due the day after a refresh first saw
  the mark (Slack keeps no reaction time). `baseline` holds the marks that
  predated the first refresh; they stay off unless listed in `include`.
  Removing the mark removes the task.
- `merges.json` -- the duplicate groups, keyed by a hash of the task list, plus
  `seen` (a fingerprint of every task already checked). Without `seen` the next
  run checks the whole list again.
- `open_tasks.json`, `voice.json`, `fetch_status.json`, `judge_status.json`,
  `slack_users.json`.

`TASK_INBOX_DATA_DIR` moves all of it, as it moves the app's data;
`COT_DATA_DIR` and `COT_SETTINGS_PATH` move just the finder's.

## Gotchas

- Gmail meters requests per user per minute and answers an overrun with a 403
  ("Quota exceeded"); fetches are paced (`GMAIL_UNITS_PER_MINUTE`) and retried.
  A cold fetch of a big inbox (~1,200 messages) takes a few minutes.
- `claude -p` takes the prompt as one argument (128 KB cap), so batches stay
  under `MAX_BATCH_BYTES` of UTF-8.
- WhatsApp is only as fresh as WhatsApp Desktop's last sync; a gap says so when
  it is more than 2 days behind.
- Each chat-week is read on its own, so a task done in a later week can still
  show from the earlier one; the duplicate fold catches repeats, not "done".
- Slack context is only what search returns (no full-thread fetch); one unit's
  text is capped at `MAX_UNIT_CHARS` (newest kept).
- When the Mac is offline one ~20 s probe fails and both Mac sources are marked
  failed with that reason; their last snapshot and tasks stay (marked stale).

## Tests

```bash
(cd system/apps/task_inbox && uv run --no-sync pytest -q test_task_finder_parse.py test_task_finder_pipeline.py)
```
