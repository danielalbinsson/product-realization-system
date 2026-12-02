"use strict";
const closureDrafts = new Map();
function buildRunClosure() {
  const panel = section("Run outcome and follow-up"); panel.classList.add("run-closure"); panel.hidden = true;
  const status = node("p", "task-current"); status.setAttribute("role", "status");
  const help = node("p", "body-text"); const gaps = node("ul", "check-list");
  const closeForm = node("form", "handoff-confirm");
  const actorLabel = node("label", "field", "Your name for this decision"); const actor = node("input"); actor.required = true; actor.maxLength = 200; actorLabel.append(actor);
  const reasonLabel = node("label", "field", "Why is this run closing without acceptance?"); const reason = node("textarea"); reason.required = true; reason.maxLength = 4000; reason.rows = 3; reasonLabel.append(reason);
  const closeLabel = node("label", "setup-confirmation"); const closeCheck = node("input"); closeCheck.type = "checkbox"; closeCheck.required = true;
  closeLabel.append(closeCheck, node("span", "", "Close this saved candidate without accepting unverified work. Preserve its evidence and spent capacity."));
  const close = node("button", "button", "Close as not accepted"); close.type = "submit"; closeForm.append(actorLabel, reasonLabel, closeLabel, close);
  const decision = node("div");
  const followupForm = node("form", "handoff-confirm"); followupForm.append(node("h4", "", "Save a separate follow-up task"), node("p", "body-text", "This creates a draft linked to the saved historical candidate. It copies no source and starts no agent. Review the current project, check profile and new scope before future work."));
  const fields = {};
  for (const [name, label, multiline, max] of [["title", "Follow-up title", false, 120], ["problem", "What still needs attention?", true, 4000], ["outcome", "What should the follow-up achieve?", true, 4000]]) {
    const wrapper = node("label", "field", label); const input = node(multiline ? "textarea" : "input"); input.name = name; input.required = true; input.maxLength = max; if (multiline) input.rows = 3; wrapper.append(input); followupForm.append(wrapper); fields[name] = input;
  }
  const followActorLabel = node("label", "field", "Your name for saving this draft"); const followActor = node("input"); followActor.required = true; followActor.maxLength = 200; followActorLabel.append(followActor);
  const followLabel = node("label", "setup-confirmation"); const followCheck = node("input"); followCheck.type = "checkbox"; followCheck.required = true;
  followLabel.append(followCheck, node("span", "", "Save a draft only. Original decisions and budgets stay unchanged; planning and approvals are separate."));
  const save = node("button", "button", "Save follow-up task"); save.type = "submit"; followupForm.append(followActorLabel, followLabel, save);
  const saved = node("div"); const open = node("button", "button", "Open follow-up task"); open.type = "button"; saved.append(node("p", "body-text", "A separate follow-up draft is saved. The original run remains closed without acceptance."), open);
  panel.append(status, help, gaps, closeForm, decision, followupForm, saved);
  const refs = { panel, status, help, gaps, closeForm, actor, reason, closeCheck, close, decision, followupForm, fields, followActor, followCheck, save, saved, open, key: null, run: null, value: null, signature: null };
  panel.addEventListener("input", () => { if (refs.key) closureDrafts.set(refs.key, { actor: actor.value, reason: reason.value, followActor: followActor.value, fields: Object.fromEntries(Object.entries(fields).map(([name, input]) => [name, input.value])) }); updateClosureButtons(refs); });
  closeCheck.addEventListener("change", () => updateClosureButtons(refs)); followCheck.addEventListener("change", () => updateClosureButtons(refs));
  closeForm.addEventListener("submit", (event) => { event.preventDefault(); if (close.disabled || !closeForm.reportValidity()) return; closureAction(refs, { action: "close-unaccepted", candidate: refs.value.limits.candidate, actor: actor.value.trim(), reason: reason.value.trim() }); });
  followupForm.addEventListener("submit", (event) => { event.preventDefault(); if (save.disabled || !followupForm.reportValidity()) return; closureAction(refs, { action: "create-follow-up", closure_hash: refs.value.record.closure_hash, actor: followActor.value.trim(), fields: { ...Object.fromEntries(Object.entries(fields).map(([name, input]) => [name, input.value])), priority: "normal" } }); });
  open.addEventListener("click", async () => { if (open.disabled || !refs.value.followup) return; const project = state.project; const revision = state.viewRevision; const id = refs.value.followup.id; try { const response = await api(`/api/projects/${encodeURIComponent(project)}/tasks`); if (project !== state.project || revision !== state.viewRevision) return; state.tasks = response.tasks; openTask(id); } catch (error) { if (revision === state.viewRevision) setNotice("connection-notice", error.message, "error"); } });
  return refs;
}
function updateClosureButtons(refs) {
  if (!refs?.value) return;
  const busy = state.busy || state.job?.status === "running";
  refs.close.disabled = Boolean(busy || !refs.value.can_close || !refs.closeCheck.checked);
  refs.save.disabled = Boolean(busy || !refs.value.record || refs.value.followup || !refs.followCheck.checked);
  refs.open.disabled = Boolean(busy || !refs.value.followup);
}
function renderRunClosure(refs, run) {
  if (!refs) return;
  const value = run.run_closure; refs.panel.hidden = !value; if (!value) return;
  refs.run = run; refs.value = value;
  const key = `${state.project}/${run.id}`;
  if (refs.key !== key) {
    refs.key = key; refs.signature = null; const draft = closureDrafts.get(key);
    refs.actor.value = draft?.actor || ""; refs.reason.value = draft?.reason || ""; refs.followActor.value = draft?.followActor || "";
    for (const [name, input] of Object.entries(refs.fields)) input.value = draft?.fields?.[name] ?? value.defaults[name] ?? "";
    refs.closeCheck.checked = false; refs.followCheck.checked = false;
  }
  const closed = Boolean(value.record);
  setText(refs.status, closed ? "Closed without acceptance" : value.limits.absolute_ceiling ? "Absolute capacity ceiling reached" : "Approved capacity exhausted");
  setText(refs.help, closed ? "This result is not accepted. The original candidate, QA findings and spent capacity remain preserved. A separate task needs its own review." : `${value.limits.reason} Closing records an honest outcome for the saved candidate, including if current files have changed. It does not adopt those changes or approve the product.`);
  const signature = JSON.stringify([value.record?.closure_hash, value.unresolved, value.blockers]);
  if (signature !== refs.signature) {
    refs.signature = signature; refs.gaps.replaceChildren(...(value.unresolved || []).map((item) => node("li", "body-text", `${item.verdict}: ${item.criterion}`)), ...(value.blockers || []).map((text) => node("li", "body-text", text)));
    refs.decision.replaceChildren();
    if (closed) {
      const binding = value.record.binding;
      refs.decision.append(node("p", "body-text", `Closed by ${binding.actor}: ${binding.reason}`));
      const details = node("details", "handoff-identities"); details.append(node("summary", "", "Preserved candidate and decision"), node("code", "identifier", binding.snapshot.candidate), node("code", "identifier", value.record.closure_hash)); refs.decision.append(details);
    }
  }
  refs.closeForm.hidden = closed; refs.followupForm.hidden = !closed || Boolean(value.followup); refs.saved.hidden = !value.followup;
  if (closed && !refs.followActor.value && !closureDrafts.get(key)?.followActor) refs.followActor.value = value.record.binding.actor;
  updateClosureButtons(refs);
}
async function closureAction(refs, body) {
  if (state.busy || state.job?.status === "running") return;
  const project = state.project; const run = refs.run.id; const revision = state.viewRevision;
  state.busy = true; updateClosureButtons(refs); setNotice("connection-notice", "");
  try { const response = await api(runPath(run, project) + "/actions", body); state.job = response.job; renderJob(); }
  catch (error) { if (revision === state.viewRevision) setNotice("connection-notice", error.message, "error"); }
  finally { state.busy = false; if (revision === state.viewRevision) updateClosureButtons(refs); await poll(); }
}
