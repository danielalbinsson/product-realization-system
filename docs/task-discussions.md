# Find the next task through conversation

Select a project and choose **Add task**. Describe a rough idea, use **Suggest next tasks**, or start with **What could we build next?** A starter fills the message box; **Send message** requests the reply. You can ask follow-up questions, compare options or change direction without already knowing what to build.

The product lead receives a bounded snapshot of this project's saved task descriptions, priorities, recorded outcomes, verification summaries, check-profile readiness and your current editable draft. It does not inspect source files. Recorded engineer/QA summaries are claims, not a source audit; each suggestion explains its evidence and assumptions. Context is refreshed on each send and may be truncated. Chat does not silently discover dependencies or validate that a suggested feature is absent from source.

Long conversations retain their full saved history, while each reply receives only recent whole messages within the prompt bound. The model is told when older messages were omitted and should ask rather than assume it remembers them.

Each send requests one read-only Codex CLI call using the existing local login. The page shows saved progress while it runs. There are at most **12 calls per conversation**, each with a **3-minute timeout**. Opening or polling a conversation makes no model call. Failed replies retain your message and consumed call; sending another message is an explicit new call. A saved running reply without a confirmed dashboard worker needs inspection and is never replayed. Start another conversation if its old worker cannot be recovered.

## Turn an idea into a task

1. Discuss the problem and desired result. Suggestions and proposed drafts are not saved tasks.
2. Choose **Use this idea** or **Use proposed draft** to replace the editable draft fields. Replies never overwrite your edits automatically.
3. Edit the title, problem, observable desired outcome and priority. Your next message includes this editable draft as an unsaved proposal.
4. Choose **Save task**. This creates one backlog task and opens it. Repeating the save after a lost response returns the same task.
5. Choose **Plan task** separately when ready. Planning still requires a reviewed check profile, and implementation still waits for exact scope approval.

**Write task myself** retains the original manual path. You can also fill the draft directly without asking for a reply.

## Return later

Transcripts and structured proposals are stored locally with their project in protected Git metadata. Use **Saved conversations** to reopen one; **New conversation** keeps the old one. The dashboard offers up to 64 conversations per project. A saved conversation produces at most one task; use a new conversation for further work.

Unsent messages and editable draft fields are cached in this browser tab's session, keyed to the project repository. They survive polling, navigation and reload when browser storage is available. They are not a cross-device or permanent draft store; use Save task when the draft matters. Closing the tab may discard unsent edits. Saved transcripts and sent proposals remain available.

Raw execution prompts, logs and tool protocol remain private and are not returned by the chat API. Only the structured conversational reply and proposals are shown. The same loopback session, Host/Origin checks, project registry, revision checks and one-active-dashboard-job rule apply. A conversation cannot approve scopes, run project checks, invoke QA, accept a candidate, commit or release.

See [scope](task-discussion-scope.md), [independent QA](task-discussion-qa.md) and [dashboard startup](local-dashboard.md).
