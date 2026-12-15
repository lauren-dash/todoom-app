# TODOOM

All your doom in one place: a task inbox that finds everything you owe people
across email, Slack, Google Docs, Notion, texts and WhatsApp, and stacks it into
one list.

<p align="center">
  <a href="https://studio.imbue.com/open?kind=app&amp;git_url=https://github.com/lauren-dash/todoom-app"><img alt="Open in Imbue Studio" height="64" src="https://img.shields.io/badge/Open%20in%20Imbue%20Studio-D8D1C0?style=for-the-badge"></a>
</p>

Or paste this into a workspace's chat:

    /install-app https://github.com/lauren-dash/todoom-app

## Why you'd want it

Somewhere out there is a text where you said "yeah, I'll take a look!" and meant
it, briefly. There's a Google Doc comment with your name on it, aging like milk.
TODOOM reads the last month of your messages, has Claude pick out anything
anyone has asked of you (and anything you said you'd do), and gives you one
list to face, check off, and be done with.

## How to use it

1. **Open the TODOOM window.** **Today** shows what's due this week, split into
   Personal and Work. Each row is one thing you owe, written to you:
   *"Reply to Jordan about the field trip form"*, with its due date on the
   right. The sidebar has your full **Personal** and **Work** lists,
   **Overdue** and **Snoozed**.
2. **Work the list.** Hover a row for its options (on a phone, tap beside the
   task).
   - Check a task off: it stays crossed out for a moment, then fades away. It
     won't come back, even if someone sends a reminder about it.
   - **View** opens the message the task came from, with a link to open it in
     Gmail, Slack, Docs or Notion.
   - **Snooze** hides a task until a day you pick, or with no deadline until
     you pick it up again.
   - **Not a task** removes one; add a reason ("school newsletters are never
     tasks") and the next refresh learns from it.
   - **Do it for me** hands the task to a new agent chat, which checks it off
     when it's done.
   - Click a title to edit it, or type in **+ Add a task** to add your own.
3. **Find a task.** Press **Option-Space** (or click **Search**) and type a few
   word starts: "cas deck" finds *Send Casey the deck*.
4. **Look back.** **Weekly recap** lists the work you checked off, a week at a
   time, ready to paste into a status update.
5. **Refresh.** Press **Refresh** for a new list, or ask your agent for a
   schedule (hourly through the day works well). After the first run, each
   refresh reads only what's new.

The app adds one skill, **task-inbox-collect-outstanding-tasks**: ask your
agent to "refresh my task inbox" and it runs the same refresh step by step and
tells you what it found and which sources it couldn't read.

## What it needs

- **Your accounts, for the sources you want** (skip any you don't use): read
  access to Gmail (one work and one personal account), Slack, Google Drive
  comments, and Notion. Texts, WhatsApp and contacts are read from a Mac running
  Imbue Studio, Messages and WhatsApp Desktop. Your agent asks for each
  permission and writes a small settings file with your name and accounts.
- **Claude, through your workspace's Claude sign-in.** It reads each changed
  conversation and picks out the tasks. The first month on a busy set of
  accounts costs about $6 of Claude usage; after that a refresh usually costs
  cents.
- **An Imbue Studio workspace.** The app uses the workspace's account gateway
  and Claude sign-in, so it runs only inside one.

## Ideas for making it yours

- Teach it your own rules ("anything from the HOA is personal", "recruiter
  emails are never tasks") by editing the rules prompt in
  `src/task_inbox/task_finder/cot_judge.py`.
- Shorten the look-back from a month to two weeks (`--days 14`) for a tighter,
  cheaper list.
- Add a source: a second Slack workspace, a shared team inbox, or GitHub issues
  assigned to you, each as one more fetcher.
- Add a "Waiting on others" list for things you asked other people for.
- Send yourself a short morning summary of what's due today after the morning
  refresh.

## License

MIT. See [LICENSE](LICENSE).
