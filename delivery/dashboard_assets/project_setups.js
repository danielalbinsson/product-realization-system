"use strict";

function projectChoiceFieldsEqual(left, right) {
  return ["name", "slug", "problem", "users", "feature", "starter_id"].every((key) => {
    const value = (fields) => String(fields?.[key] ?? (key === "starter_id" ? "local-web-v1" : "")).trim();
    return value(left) === value(right);
  });
}
function buildProjectSetupChoice(form, intake, values) {
  const profiles = state.factory?.starters;
  if (!profiles?.length) return null;
  const field = node("div", "intake-field setup-choice");
  const label = node("label", "", "Setup for this idea"); label.htmlFor = "idea-starter_id";
  const help = node("p", "field-description", "Let the factory suggest a supported setup from your saved idea, or choose one yourself. You can change it before approval."); help.id = "idea-starter-help";
  const select = node("select"); select.name = "starter_id"; select.id = "idea-starter_id"; select.setAttribute("aria-describedby", help.id);
  const auto = node("option", "", "Recommend from my idea"); auto.value = ""; select.append(auto);
  for (const profile of profiles) { const option = node("option", "", profile.name); option.value = profile.id; select.append(option); }
  select.value = Object.hasOwn(values || {}, "starter_id") ? values.starter_id : "local-web-v1";
  const reason = node("p", "setup-choice-reason"); reason.setAttribute("role", "status");
  select.addEventListener("change", () => { rememberIntakeFields(); setText(state.intakeRefs?.saveNote, "Unsaved changes"); updateProjectSetupChoice(state.intakeRefs?.setupChoice, state.intake); });
  form.addEventListener("input", () => updateProjectSetupChoice(state.intakeRefs?.setupChoice, state.intake));
  field.append(label, help, select, reason); form.append(field);
  return { select, reason, form, intake, requirements: null };
}
function buildProjectRequirements(intake, container, choice = null) {
  const panel = node("section", "project-requirements");
  const heading = node("h3", "", "Required tools");
  const status = node("p", "requirements-status"); status.setAttribute("role", "status");
  const description = node("p", "small muted", "Checks read local tool versions. Installing or updating system tools remains your choice.");
  const list = node("ul", "requirement-list"); const check = node("button", "button button-quiet intake-requirements requirements-check", "Check requirements"); check.type = "button";
  const refs = { panel, status, description, list, check, intake, choice };
  check.addEventListener("click", () => checkProjectRequirements(refs));
  panel.append(heading, status, description, list, check); container.append(panel); return refs;
}
function updateProjectSetupChoice(refs, intake) {
  if (!refs) return;
  refs.intake = intake;
  const fields = Object.fromEntries(new FormData(refs.form));
  const dirty = !projectChoiceFieldsEqual(fields, intake.fields);
  const selected = fields.starter_id;
  const profile = selected ? state.factory?.starters?.find((item) => item.id === selected) : intake.chosen_starter;
  if (selected) setText(refs.reason, `${profile?.name || "Selected setup"}. ${profile?.description || ""} Your choice takes priority over the suggestion.`);
  else if (dirty || !intake.recommendation) setText(refs.reason, "Save your idea to refresh the suggested setup. Suggestions use transparent rules and start no AI work.");
  else setText(refs.reason, `Suggested: ${intake.chosen_starter?.name || "local setup"}. ${intake.recommendation.reason} You can choose a different setup. This suggestion uses rules, not an AI call.`);
  if (refs.requirements) updateProjectRequirements(refs.requirements, intake, dirty);
}
function updateProjectRequirements(refs, intake, dirty = false) {
  if (!refs) return;
  refs.intake = intake;
  const result = intake.prerequisites;
  const selected = intake.chosen_starter;
  const checked = Boolean(result && selected && result.starter_id === selected.id);
  const busy = state.intakeRequest || state.busy || state.job?.status === "running";
  refs.check.dataset.unavailable = String(Boolean(dirty || !intake.id || !["draft", "review", "blocked", "approved"].includes(intake.status)));
  refs.check.disabled = Boolean(busy || refs.check.dataset.unavailable === "true");
  const active = state.job?.status === "running" && state.job.intake_id === intake.id && state.job.action === "check-prerequisites";
  setText(refs.check, active ? "Checking requirements…" : checked ? "Check again" : "Check requirements");
  const specs = checked ? result.requirements : selected?.prerequisites;
  const signature = JSON.stringify([dirty, result?.checked_at, specs]);
  setText(refs.status, dirty || !intake.id ? "Save the idea and setup choice before checking tools." : active ? "Reading installed tool versions…" : checked ? result.message : "Check this setup to see what is installed or missing.");
  if (refs.list.dataset.signature === signature) return;
  refs.list.replaceChildren(); refs.list.dataset.signature = signature; refs.list.hidden = dirty || !intake.id;
  for (const spec of specs || []) {
    const row = node("li", "requirement-row"); const title = node("div", "requirement-heading");
    title.append(node("strong", "", spec.name)); const labels = { installed: "Installed", missing: "Missing", incompatible: "Needs update" };
    title.append(node("span", `requirement-state requirement-${spec.status || "unchecked"}`, labels[spec.status] || "Not checked"));
    row.append(title);
    const version = [spec.minimum_version ? `Needs ${spec.minimum_version} or newer` : "Required component", spec.found_version ? `Found ${spec.found_version}` : ""].filter(Boolean).join(" · "); row.append(node("p", "small muted", version));
    if (spec.status !== "installed") {
      const details = node("details", "requirement-help"); details.append(node("summary", "", "Installation guidance"));
      details.append(node("p", "small", Array.isArray(spec.instructions) ? spec.instructions.join(" ") : spec.instructions || "Follow the official tool instructions, then choose Check again."));
      if (spec.installation_url?.startsWith("https://")) { const link = node("a", "small", "Official installation instructions"); link.href = spec.installation_url; link.target = "_blank"; link.rel = "noopener noreferrer"; details.append(link); }
      row.append(details);
    }
    refs.list.append(row);
  }
  if (!specs?.length && intake.id && !dirty) refs.list.append(node("li", "small muted", "No additional tools beyond the factory's Python runtime are required."));
}
async function checkProjectRequirements(refs) {
  const intake = refs.intake; const revision = state.viewRevision;
  if (!intake?.id || refs.check.disabled || state.intakeRequest || state.busy || state.job?.status === "running") return;
  state.intakeRequest = true; refs.check.disabled = true; updateIntakeButtons(); setNotice("intake-notice", "");
  try {
    const response = await api(intakePath(intake.id) + "/actions", { action: "check-prerequisites" });
    state.job = response.job; renderJob();
  } catch (failure) { if (revision === state.viewRevision) setNotice("intake-notice", failure.message, "error"); }
  finally {
    state.intakeRequest = false; updateIntakeButtons();
    if (revision === state.viewRevision && state.intakeId === intake.id) updateProjectRequirements(refs, refs.intake);
    await poll();
  }
}
function renderReviewedProjectSetup(intake, container) {
  if (!intake.chosen_starter) return;
  const setup = intakeSection("Selected setup");
  setup.append(node("p", "setup-choice-title", intake.chosen_starter.name), node("p", "", intake.chosen_starter.description));
  if (intake.recommendation) setup.append(node("p", "small muted", `Suggestion from the saved idea: ${intake.recommendation.reason} ${intake.chosen_starter.selection === "explicit" ? "This review uses your explicit choice." : "This review uses the displayed setup."}`));
  const requirements = buildProjectRequirements(intake, setup); state.intakeRefs.reviewRequirements = requirements; updateProjectRequirements(requirements, intake);
  const effects = intake.plan?.dependency_effects || [];
  if (effects.length) { const details = node("details", "setup-dependencies"); details.open = true; details.append(node("summary", "", "Project dependency installation")); const list = node("ul", "check-list"); for (const effect of effects) list.append(node("li", "", typeof effect === "string" ? effect : effect.description || effect.summary || "Install the reviewed project dependencies.")); details.append(list); setup.append(details); }
  container.append(setup);
}
