/* Supervisor Live Policy Lab (E1), Security Blocks (E2) & Simulated Clock (E5/E7). */
import { $, h, api, toast, fmtDate } from "./core.js";

async function loadPolicies() {
  const box = $("#active-info");
  const packBox = $("#pack-buttons");
  const invBox = $("#invalid-buttons");
  let data;
  try {
    data = await api("policies/");
  } catch (e) {
    box.replaceChildren(h("p", { class: "hint" }, e.message));
    return;
  }

  box.replaceChildren(
    h("p", {}, "Active version: ", h("b", {}, data.active_version)),
    h("table", { class: "table" },
      h("thead", {}, h("tr", {},
        h("th", {}, "Version"), h("th", {}, "Status"), h("th", {}, "Categories"),
        h("th", {}, "Departments"), h("th", {}, "Local rules"), h("th", {}, "Fields"), h("th", {}, "Activated"),
      )),
      h("tbody", {}, data.snapshots.map((s) => h("tr", {},
        h("td", {}, h("b", {}, s.version)),
        h("td", {}, s.is_active ? "ACTIVE" : s.status),
        h("td", {}, String(s.summary.categories ?? 0)),
        h("td", {}, String(s.summary.departments ?? 0)),
        h("td", {}, String(s.summary.local_rules ?? 0)),
        h("td", {}, String(s.summary.fields ?? 0)),
        h("td", {}, s.activated_at ? fmtDate(s.activated_at) : "-"),
      ))),
    ),
    data.active_fields.length
      ? h("div", { style: "margin-top:0.75rem" },
          h("b", {}, "Active schema fields: "),
          data.active_fields.map((f) => h("span", { class: "pill", style: "margin-right:0.35rem" }, `${f.field_id} (${f.type}${f.constraint ? `: ${f.constraint}` : ""})`)))
      : h("p", { class: "hint" }, "No dynamic schema fields in V1."),
  );

  packBox.replaceChildren();
  for (const name of data.available_folders.filter((n) => /^V\d+$/i.test(n))) {
    packBox.append(
      h("button", { class: "btn btn--small", type: "button", onclick: () => activateFolder(name) }, `Activate ${name}`),
      h("button", { class: "btn btn--small", type: "button", onclick: () => evalFolder(name) }, `Eval ${name} cases`),
    );
  }

  invBox.replaceChildren();
  for (const inv of data.invalid_samples || []) {
    const label = inv.split("/").pop();
    invBox.append(h("button", { class: "btn btn--small", type: "button", onclick: () => testInvalid(inv) }, label));
  }
}

async function activateFolder(name) {
  const out = $("#policy-result");
  out.replaceChildren(h("p", { class: "hint" }, `Applying ${name}…`));
  try {
    const res = await api("policies/activate/", { method: "POST", body: { folder: name, version: name } });
    toast(res.message);
    out.replaceChildren(
      h("p", {}, h("b", {}, res.replayed ? "Idempotent Replay: " : "Activated: "), res.message),
      res.impacted_cases && res.impacted_cases.length
        ? h("table", { class: "table" },
            h("thead", {}, h("tr", {},
              h("th", {}, "Case"), h("th", {}, "Department"), h("th", {}, "New Due"),
              h("th", {}, "Missing Fields"), h("th", {}, "Review"), h("th", {}, "Evidence"), h("th", {}, "Esc (h)"),
            )),
            h("tbody", {}, res.impacted_cases.slice(0, 20).map((c) => h("tr", {},
              h("td", {}, c.reference_no),
              h("td", {}, `${c.from_department || "-"} → ${c.to_department}`),
              h("td", {}, c.due_on),
              h("td", {}, (c.missing_fields || []).join(", ") || "-"),
              h("td", {}, c.requires_human_review ? "Yes" : "No"),
              h("td", {}, c.evidence_mode || "orig"),
              h("td", {}, c.escalation_hours),
            ))))
        : null,
    );
    await loadPolicies();
  } catch (e) {
    out.replaceChildren(h("p", { class: "hint" }, e.message));
    toast(e.message, "error");
  }
}

async function evalFolder(name) {
  const out = $("#policy-result");
  out.replaceChildren(h("p", { class: "hint" }, `Evaluating ${name}/policy_cases.csv (read-only)…`));
  try {
    const res = await api(`policies/${name}/evaluate/?limit=200`);
    out.replaceChildren(
      h("p", {}, h("b", {}, `${res.version} read-only sample (${res.evaluated} rows): `),
        `NEW=${res.by_state.NEW || 0}, OPEN=${res.by_state.OPEN || 0}, review=${res.review_required}, missing=${res.missing_answers}, invalid=${res.invalid_answers}.`),
    );
  } catch (e) {
    out.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function testInvalid(overridePath) {
  const out = $("#invalid-result");
  out.replaceChildren(h("p", { class: "hint" }, `Validating V3 with ${overridePath}…`));
  try {
    await api("policies/validate/", { method: "POST", body: { folder: "V3", version: "V3", master_override: overridePath } });
    out.replaceChildren(h("p", {}, "Unexpectedly valid!"));
  } catch (e) {
    const errs = (e.data && e.data.errors) || [];
    out.replaceChildren(
      h("p", {}, h("b", {}, "Rejected (previous version kept active): "), `${errs.length} error(s)`),
      h("ul", {}, errs.map((er) => h("li", {}, `${er.file} line ${er.line} [${er.key}]: ${er.cause}`))),
    );
  }
}

async function loadSecurityBlocks() {
  const box = $("#sec-blocks");
  try {
    const data = await api("security/blocks/");
    if (!data.blocks.length) {
      box.replaceChildren(h("p", { class: "empty" }, "No blocked prompt-injection attempts yet."));
      return;
    }
    box.replaceChildren(h("ul", {}, data.blocks.slice(0, 15).map((b) => h("li", {},
      h("b", {}, b.target || "-"), " · ", b.action, " — ", b.reasoning, " ",
      h("small", { class: "hint" }, fmtDate(b.timestamp)),
    ))));
  } catch (e) {
    box.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function advanceClock(extraBody) {
  const out = $("#clock-result");
  const ref = ($("#clock-ref").value || "").trim();
  const iso = ($("#clock-iso").value || "").trim();
  const body = { ...extraBody };
  if (ref) body.reference_no = ref;
  if (iso && !extraBody.hours) body.now = iso;
  try {
    const res = await api("demo/advance/", { method: "POST", body });
    out.replaceChildren(
      h("p", {}, h("b", {}, `Clock: ${fmtDate(res.clock)}`),
        ` — escalated: ${res.escalation.escalated_count}, interventions: ${res.escalation.interventions}, reminders: ${res.reminders.reminders_sent}, urgent flagged: ${res.reminders.urgent_flagged}.`),
    );
  } catch (e) {
    out.replaceChildren(h("p", { class: "hint" }, e.message));
    toast(e.message, "error");
  }
}

$("#adv-12h").onclick = () => advanceClock({ hours: 12 });
$("#adv-24h").onclick = () => advanceClock({ hours: 24 });
$("#adv-go").onclick = () => advanceClock({});

loadPolicies();
loadSecurityBlocks();
