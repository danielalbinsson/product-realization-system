# Try and save an accepted version

After **Record acceptance**, the task offers **Try and save the accepted version**. Acceptance, a temporary preview, a local Git commit and publication are separate recorded steps. Opening this panel or refreshing the dashboard starts no app or model.

## Run the app

Choose **Start preview** for a supported factory Python web, React/Vite, Next.js or Node API project. The factory checks the accepted source and protected runtime, builds an isolated copy when necessary, then checks the owned server's actual loopback response. **Open preview** appears only after readiness is observed. An API project opens its actual JSON endpoint.

Preview data is temporary and is discarded when stopped. Original application data and credentials are not supplied. Use the generated project's README for normal persistent use or integrations requiring credentials. Rust CLI, native applications and projects without a provable supported runtime keep their manual run instructions; an unsupported project does not get a fabricated preview URL.

Expand **Preview activity** for bounded output, with optional **Follow new output**. Use **Stop preview** when finished. **Restart preview** first stops the owned invocation and starts a fresh accepted copy. At most one preview per project and three across the dashboard can run. Stop the project preview before planning other coordinator work or preparing a commit: the preview holds that project's existing coordinator lock for its lifetime.

Normal dashboard shutdown and loss of its live control pipe clean up the supervisor's owned children. A later dashboard never adopts or kills a process from saved PID/port data. An unconfirmed saved session is shown as interrupted with no live URL; a fresh explicit start creates a new copy. No session is replayed automatically.

## Review actual changes

Stop the preview, enter a commit message and author name/email, then choose **Review changes**. Existing Git identity can prefill the fields. Missing identity can be supplied for this commit without changing local or global Git configuration.

The review covers the **entire accepted source candidate against the displayed current HEAD**. It includes local work already present in that accepted version, so inspect it before committing. It is not a reconstruction of agent-only edits. File disclosures show additions, modifications, deletions, available textual diffs, sizes and hashes. Renames appear as removal/addition; binary content and truncated text are explicitly labelled. Inspect complete files locally if the preview is truncated.

Review binds the candidate, parent, branch, full source manifest, staging state, message and author. Editing the message/author needs a fresh review. Changed source, HEAD, staging or concurrent project work invalidates the proposal. The factory refuses pre-existing staged changes and conflicts; it never resets or stashes them for you. Known credential-bearing paths and unsupported source/Git layouts require manual handling rather than silent omission. This is a conservative path policy, not comprehensive secret scanning.

## Create a local commit

Read the exact review, enter your name for the decision, confirm the listed changes, and choose **Create local commit**. The resulting panel records the real local commit ID. No model is invoked and no push, merge, package signing or deployment happens.

The commit uses captured source bytes, an isolated index and guarded branch update. Repository hooks, filters, external diff drivers and signing tools are not executed. A successful operation synchronizes only the still-clean, exclusively owned index, leaving worktree bytes and ignored data untouched. Repeating the same successful action returns its existing receipt instead of creating another commit.

Original coordinator acceptance and QA evidence keep their historical candidate identity. A separate receipt maps that accepted candidate and its previous HEAD to the new commit/tree. Next tasks start from the new local Git version through their own normal planning/scope/QA decisions.

## Share the saved commit on GitHub

After local save, use **Share for review** for a separate, exact GitHub destination and draft-PR review. Existing upstream/fork remotes are supported; a missing app remote needs separate setup. Only **Publish branch and open draft PR** authorizes remote publication. The target branch is never updated. See [the GitHub handoff guide](github-handoff.md), including branch-only/interrupted outcomes and read-only reconciliation.

## CLI and interrupted work

The same local commit review is available from the terminal without selecting an AI connection. Keep the message file outside the project source so creating it does not change the accepted candidate:

```sh
.venv/bin/python bin/delivery work handoff-status --target /path/to/project --id feature-1

.venv/bin/python bin/delivery work review-commit --target /path/to/project --id feature-1 \
  --message-file /path/to/commit-message.txt \
  --author-name 'Your Name' --author-email 'you@example.com'

# Read the exact returned review before using its hashes:
.venv/bin/python bin/delivery work create-commit --target /path/to/project --id feature-1 \
  --candidate '<accepted-candidate>' --review-hash '<review-hash>' --actor 'Your Name'
```

Preview controls belong to the owning dashboard session; manual run commands remain in the project README.

A stopped or uncertain commit is never automatically repeated. Inspect `git status` and the last commit with the coordinating operator, together with the private intent/receipt under `.git/delivery-work/<run-id>/local-handoff/`. A preserved index lock may belong to that unfinished operation or another Git process. Do not remove locks or reset staging merely to change the displayed status. Automatic interruption repair and remote publication are separate work.

See [scope](accepted-handoff-scope.md), [verification](accepted-handoff-qa.md), [project profiles](project-profiles.md) and [tester walkthrough](tester-quickstart.md). Independent-machine onboarding remains a later observation; this flow can be exercised on disposable local projects without waiting for a colleague.
