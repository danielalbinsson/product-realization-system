"use strict";
const dependencyDrafts = new Map();
function buildDependencyReview() {
  const panel = section("Packages needed for this task"); panel.classList.add("dependency-review"); panel.hidden = true;
  const intro = node("p", "body-text", "The product lead has requested these additions. Choose exact versions, inspect the resolved packages, then approve installation before engineering starts.");
  const status = node("p", "handoff-state"); status.setAttribute("role", "status");
  const problem = node("p", "handoff-reason"); problem.setAttribute("role", "alert");
  const form = node("form", "dependency-versions"); const versions = node("div");
  const prepare = node("button", "button", "Prepare dependency review"); prepare.type = "submit";
  form.append(versions, node("p", "small muted", "Preparation contacts the public npm registry to resolve and pin the package graph in isolation. It installs nothing into your project and uses no AI role calls."), prepare);
  const review = node("div", "dependency-graph"); const result = node("div", "dependency-result");
  panel.append(intro, status, problem, form, review, result);
  const refs = { panel, status, problem, form, versions, prepare, review, result, inputs: [], key: null, signature: null, value: null, run: null, decision: null, confirmation: null, resume: null };
  form.addEventListener("input", () => { dependencyDrafts.set(refs.key, refs.inputs.map((input) => input.value)); updateDependencyButtons(refs); });
  form.addEventListener("submit", (event) => { event.preventDefault(); if (!form.reportValidity() || prepare.disabled) return; dependencyAction(refs, { action: "dependencies-prepare", requests: refs.value.declared.map((item, index) => ({ ...item, version: refs.inputs[index].value.trim() })) }); });
  return refs;
}
function dependencyDirty(refs) {
  const requests = refs.value?.state?.review?.requests;
  return Boolean(requests && refs.value.declared.some((item, index) => refs.inputs[index].value.trim() !== requests.find((entry) => entry.name === item.name)?.version));
}
function updateDependencyButtons(refs) {
  if (!refs?.value) return;
  const busy = state.busy || state.job?.status === "running";
  refs.prepare.disabled = Boolean(busy || !refs.value.can_prepare);
  for (const input of refs.inputs) input.disabled = Boolean(busy || !refs.value.can_prepare);
  const dirty = dependencyDirty(refs);
  if (refs.decision) refs.decision.disabled = Boolean(busy || (dirty && refs.decision.dataset.capability === "can_install") || !refs.value[refs.decision.dataset.capability] || (refs.confirmation && !refs.confirmation.checked));
  if (refs.resume) refs.resume.disabled = Boolean(busy || !refs.value.can_resume);
  const warning = refs.review.querySelector(".dependency-dirty"); if (warning) warning.hidden = !dirty || !refs.value.can_prepare;
}
function dependencyFacts(parent, entries) {
  const facts = node("dl", "setup-facts");
  for (const [label, value] of entries) facts.append(node("dt", "", label), node("dd", "wrap-anywhere", typeof value === "string" ? value : JSON.stringify(value)));
  parent.append(facts);
}
function renderDependencyGraph(refs) {
  const value = refs.value; const saved = value.state; const review = saved?.review; const hash = saved?.review_hash;
  const transaction = saved?.transaction; const signature = JSON.stringify([hash, transaction?.status, Boolean(saved?.receipt), value.recorded, value.can_install, value.can_record, value.can_recover, value.can_resume]);
  if (signature === refs.signature) return;
  refs.signature = signature; refs.review.replaceChildren(); refs.result.replaceChildren(); refs.decision = null; refs.confirmation = null; refs.resume = null;
  if (review) {
    refs.review.append(node("h4", "", "Resolved dependency review"));
    const list = node("ul", "check-list");
    for (const item of review.requests || []) {
      const declared = value.declared.find((entry) => entry.name === item.name);
      list.append(node("li", "wrap-anywhere", `${item.name}@${item.version} · ${item.kind}${declared?.version && declared.version !== item.version ? ` · lead suggested ${declared.version}` : ""}`));
    }
    refs.review.append(list, node("p", "small muted", "Existing locked packages are preserved. Installation uses the reviewed public-registry graph with lifecycle scripts disabled."));
    const graph = node("details", "handoff-file"); graph.append(node("summary", "", `Inspect ${review.added_packages?.length || 0} added package entries`));
    for (const entry of review.added_packages || []) { const record = node("div", "dependency-package"); record.append(node("p", "wrap-anywhere", `${entry.path} · ${entry.version}${entry.has_install_script ? " · lifecycle script present (disabled)" : ""}`)); dependencyFacts(record, [["Registry archive", entry.resolved], ["Integrity", entry.integrity]]); graph.append(record); }
    refs.review.append(graph);
    for (const [key, title] of [["package", "Package manifest diff"], ["lock", "Dependency lock diff"]]) {
      const details = node("details", "handoff-file"); details.append(node("summary", "", title)); const diff = node("pre", "handoff-diff", review.changes?.[`${key}_diff`] || "No diff available."); diff.tabIndex = 0; details.append(diff);
      if (review.changes?.[`${key}_diff_truncated`]) details.append(node("p", "handoff-reason", "This diff is truncated. Inspect the complete saved review locally before approval."));
      refs.review.append(details);
    }
    const identity = node("details", "handoff-identities"); identity.append(node("summary", "", "Source, scope and installation effects"));
    dependencyFacts(identity, [["Source", review.source_before], ["Git HEAD", review.head], ["Scope", review.scope_hash], ["Review", hash], ["Effects", review.effects]]); refs.review.append(identity);
    const warning = node("p", "handoff-reason dependency-dirty", "Your selected versions have changed. Prepare a fresh review before installing."); warning.hidden = true; refs.review.append(warning);
  }
  if (value.recorded) refs.result.append(node("p", "handoff-state", "Dependencies installed and recorded"), node("p", "small muted", value.can_resume ? "The original scope and role-call limits are preserved. Engineering starts only when you resume." : "This installation is recorded against the task's original scope."));
  else if (saved?.receipt) refs.result.append(node("p", "handoff-state", "Installation receipt saved"));
  if (saved?.receipt) { const details = node("details", "handoff-identities"); details.append(node("summary", "", "Installation receipt")); dependencyFacts(details, [["Review", saved.receipt.review_hash], ["Installed by", saved.receipt.actor], ["Recorded at", saved.receipt.at], ["Source after install", saved.receipt.source_after]]); refs.result.append(details); }
  const decision = value.can_recover ? ["dependencies-recover", "can_recover", "Recover dependency transaction", "Explicitly inspect this transaction and finish its verified receipt or restore its known owned before-state. This does not reinstall packages."] : value.can_record ? ["dependencies-record", "can_record", "Verify and record installed result", "Verify the existing approved receipt and record its source transition. This does not reinstall packages or start engineering."] : value.can_install ? ["dependencies-install", "can_install", "Approve and install dependencies", "Install this exact reviewed graph with scripts disabled, then record the verified source transition. Engineering remains paused."] : null;
  if (decision && hash) {
    const [action, capability, title, help] = decision; const form = node("form", "handoff-confirm"); form.append(node("p", "action-help", help));
    let actor;
    if (action !== "dependencies-record") { const label = node("label", "field", "Your name for this decision"); actor = node("input"); actor.required = true; actor.maxLength = 200; actor.autocomplete = "name"; label.append(actor); form.append(label); }
    const label = node("label", "setup-confirmation"); const checkbox = node("input"); checkbox.type = "checkbox"; checkbox.required = true; refs.confirmation = checkbox; label.append(checkbox, node("span", "", action === "dependencies-install" ? "I reviewed the package graph, diffs and installation effects above." : "I reviewed this saved transaction and authorize this action."));
    const button = node("button", "button", title); button.type = "submit"; button.dataset.capability = capability; refs.decision = button;
    checkbox.addEventListener("change", () => updateDependencyButtons(refs));
    form.append(label, button); form.addEventListener("submit", (event) => { event.preventDefault(); if (button.disabled || !form.reportValidity()) return; dependencyAction(refs, { action, review_hash: hash, ...(actor ? { actor: actor.value.trim() } : {}) }); }); refs.result.append(form);
  } else if (review && !value.scope_approved) refs.result.append(node("p", "small muted", "Review and approve the task scope below before installing these packages."));
  if (value.can_resume) { const button = node("button", "button", "Resume engineering"); button.type = "button"; button.addEventListener("click", () => dependencyAction(refs, { action: "resume" })); refs.resume = button; refs.result.append(button); }
}
function renderDependencyReview(refs, run) {
  if (!refs) return;
  const value = run.dependency_update; refs.panel.hidden = !value;
  if (!value) return;
  refs.run = run; refs.value = value;
  const key = `${state.project}/${run.id}`;
  if (key !== refs.key) {
    refs.key = key; refs.signature = null; refs.versions.replaceChildren(); refs.inputs = [];
    const drafts = dependencyDrafts.get(key);
    value.declared.forEach((item, index) => {
      const group = node("div", "dependency-selection"); group.append(node("h4", "wrap-anywhere", `${item.name} · ${item.kind}`), node("p", "body-text", item.reason));
      const label = node("label", "field", `Exact version for ${item.name}`); const input = node("input"); input.type = "text"; input.required = true; input.maxLength = 100; input.autocomplete = "off"; input.spellcheck = false;
      input.value = drafts?.[index] ?? value.state?.review?.requests?.find((entry) => entry.name === item.name)?.version ?? item.version ?? ""; label.append(input); group.append(label);
      group.append(node("p", "small muted", item.version ? `Product lead suggestion: ${item.version}. You can select another exact version.` : "Choose an exact public npm version; ranges and tags are not supported.")); refs.inputs.push(input); refs.versions.append(group);
    });
  }
  const saved = value.state;
  setText(refs.status, value.recorded ? (value.can_resume ? "Ready for engineering" : "Installation recorded") : saved?.transaction?.status ? `Dependency transaction: ${saved.transaction.status}` : saved?.review_hash ? "Review prepared" : "Choose package versions to prepare a review");
  const error = value.error || saved?.error || saved?.transaction?.error; setText(refs.problem, error || ""); refs.problem.hidden = !error;
  refs.form.hidden = value.recorded;
  renderDependencyGraph(refs); updateDependencyButtons(refs);
}
async function dependencyAction(refs, body) {
  if (state.busy || state.job?.status === "running") return;
  const project = state.project; const run = refs.run.id; const revision = state.viewRevision;
  state.busy = true; updateDependencyButtons(refs); setNotice("connection-notice", "");
  try { const response = await api(runPath(run, project) + "/actions", body); state.job = response.job; renderJob(); }
  catch (error) { if (revision === state.viewRevision) setNotice("connection-notice", error.message, "error"); }
  finally { state.busy = false; if (revision === state.viewRevision) updateDependencyButtons(refs); await poll(); }
}
