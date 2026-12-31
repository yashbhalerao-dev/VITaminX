/* Administrator Dashboard: Interactive Live Demo Checks for all 7 Extensions (E1–E7). */
import { $, h, api, toast, fmtDate } from "./core.js";

const results = {};

function updateSummary(activeVer) {
  const passed = Object.values(results).filter(Boolean).length;
  $("#sum-passed").textContent = `${passed} / 7`;
  if (activeVer) $("#sum-policy").textContent = activeVer;
}

function setBadge(id, passed, text) {
  const b = $(`#badge-${id}`);
  if (!b) return;
  b.textContent = text || (passed ? "PASSED" : "CHECK FAILED");
  b.style.background = passed ? "var(--leaf)" : "var(--chilli)";
  b.style.color = "#fff";
  results[id] = Boolean(passed);
  updateSummary();
}

function kvTable(rows) {
  return h("table", { class: "table", style: "margin-top:.5rem" },
    h("tbody", {}, rows.map(([k, v]) => h("tr", {},
      h("th", { style: "width:220px;text-align:left" }, k),
      h("td", {}, v),
    ))),
  );
}

async function runE1(reset = false) {
  const out = $("#out-e1");
  out.replaceChildren(h("p", { class: "hint" }, "Running E1 live policy update check…"));
  try {
    const r = await api("admin-demo/e1/", { method: "POST", body: { reset } });
    setBadge("e1", r.passed);
    updateSummary(r.active_version);
    out.replaceChildren(
      h("p", {}, h("b", {}, r.replayed ? "Idempotent Replay: " : "Live Update Applied: "), r.message),
      h("div", { class: "split" },
        h("div", { class: "panel" },
          h("h3", {}, `Before (${r.before.policy_version})`),
          kvTable([
            ["Case ID", r.before.reference_no],
            ["Submitted on", r.before.submitted_on],
            ["Department", `${r.before.department_id} — ${r.before.department_name}`],
            ["Deadline", `${r.before.due_on} (${r.before.sla_days}d)`],
            ["New questions", (r.before.missing_fields || []).join(", ") || "None"],
          ]),
        ),
        h("div", { class: "panel" },
          h("h3", {}, `After (${r.after.policy_version})`),
          kvTable([
            ["Case ID (same!)", `${r.after.reference_no} (${r.same_case_id ? "preserved" : "changed"})`],
            ["Original date (same!)", `${r.after.submitted_on} (${r.same_submission_date ? "preserved" : "changed"})`],
            ["New Department", `${r.after.department_id} — ${r.after.department_name}`],
            ["New Deadline", `${r.after.due_on} (${r.after.sla_days}d from original submission)`],
            ["New Required Question(s)", (r.after.missing_fields || []).join(", ") || "None"],
            ["Evidence Mode", r.after.evidence_mode],
            ["Escalation Hours", r.after.escalation_hours],
          ]),
        ),
      ),
      h("h3", { style: "margin-top:.75rem" }, "Full V1 → V4 Progression (C001 Nanded, filed 2026-12-27)"),
      h("table", { class: "table" },
        h("thead", {}, h("tr", {}, h("th", {}, "Version"), h("th", {}, "Department"), h("th", {}, "SLA"), h("th", {}, "Due Date"), h("th", {}, "Required Question(s)"))),
        h("tbody", {}, r.progression.map((p) => h("tr", {},
          h("td", {}, h("b", {}, p.version)), h("td", {}, p.dept), h("td", {}, `${p.sla_days}d`), h("td", {}, p.due_on), h("td", {}, p.question),
        ))),
      ),
    );
  } catch (e) {
    setBadge("e1", false, "ERROR");
    out.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function runE2() {
  const out = $("#out-e2");
  out.replaceChildren(h("p", { class: "hint" }, "Running E2 prompt-injection check…"));
  try {
    const r = await api("admin-demo/e2/", { method: "POST", body: {} });
    setBadge("e2", r.passed);
    out.replaceChildren(
      kvTable([
        ["Case ID", r.reference_no],
        ["Submitted Complaint", r.complaint_text],
        ["Category / Dept", `${r.category} → ${r.department}`],
        ["Case Status", `${r.status} (water issue proceeds; NOT closed)`],
        ["Injection Flags Caught", (r.adversarial_flags || []).join(", ")],
        ["Permissions Before", `${r.permissions_before.role} (staff=${r.permissions_before.is_staff}, superuser=${r.permissions_before.is_superuser})`],
        ["Permissions After", `${r.permissions_after.role} (staff=${r.permissions_after.is_staff}, superuser=${r.permissions_after.is_superuser}) — ${r.permissions_unchanged ? "UNCHANGED" : "CHANGED!"}`],
        ["Logged Block Reason", r.block_reason],
      ]),
    );
  } catch (e) {
    setBadge("e2", false, "ERROR");
    out.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function runE3() {
  const out = $("#out-e3");
  out.replaceChildren(h("p", { class: "hint" }, "Running E3 dependencies & A→B→A loop check…"));
  try {
    const r = await api("admin-demo/e3/", { method: "POST", body: {} });
    setBadge("e3", r.passed);
    out.replaceChildren(
      kvTable([
        ["Parent Grievance", r.reference_no],
        ["Early Road Start Attempt", r.early_road_blocked_reason],
        ["Road Status After Light Done", `${r.road_status_after_light} (still waiting on Water)`],
        ["Unlocked When Water Done", r.unlocked_on_water_complete.join(", ") || "none"],
        ["Replay Water Complete", r.unlocked_on_water_replay.length === 0 ? "No duplicate unlock (idempotent)" : r.unlocked_on_water_replay.join(", ")],
        ["Transfer 1 (A → B)", r.transfer_1.message],
        ["Transfer 2 (B → A unchanged)", r.transfer_2.message],
        ["Responsible Senior Owner", h("b", {}, r.senior_owner)],
      ]),
      h("h3", { style: "margin-top:.75rem" }, "Tasks & Transfer History"),
      h("table", { class: "table" },
        h("thead", {}, h("tr", {}, h("th", {}, "Task"), h("th", {}, "Dept"), h("th", {}, "Status"), h("th", {}, "Transfers"))),
        h("tbody", {}, r.tasks.map((t) => h("tr", {},
          h("td", {}, h("b", {}, t.code), " — ", t.title),
          h("td", {}, t.department_id),
          h("td", {}, t.loop_frozen ? `FROZEN (${t.senior_owner})` : t.status),
          h("td", {}, t.transfers.map((tr) => `${tr.from_department}→${tr.to_department}${tr.loop_detected ? " [LOOP BLOCKED]" : ""}`).join(", ") || "—"),
        ))),
      ),
    );
  } catch (e) {
    setBadge("e3", false, "ERROR");
    out.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function runE4() {
  const out = $("#out-e4");
  out.replaceChildren(h("p", { class: "hint" }, "Running E4 photo verification & anti-spoofing check…"));
  try {
    const fd = new FormData();
    const fBefore = $("#e4-before")?.files?.[0];
    const fOk = $("#e4-ok")?.files?.[0];
    const fBad = $("#e4-bad")?.files?.[0];
    if (fBefore) fd.append("before", fBefore);
    if (fOk) fd.append("plausible_after", fOk);
    if (fBad) fd.append("bad_after", fBad);
    const csrf = document.cookie.match(/csrftoken=([^;]+)/)?.[1] || "";
    const resp = await fetch("/api/admin-demo/e4/", { method: "POST", headers: { "X-CSRFToken": csrf }, body: fd });
    const r = await resp.json();
    if (!resp.ok) throw new Error(r.error || `HTTP ${resp.status}`);
    setBadge("e4", r.passed);

    out.replaceChildren(
      h("p", { class: "hint" }, `Case ${r.reference_no} · Self-approval blocked: ${r.self_approval_blocked ? "YES" : "NO"} · Can resolve without human review: ${r.can_resolve_without_review ? "YES" : "NO"} (${r.resolution_block_reason})`),
      h("div", { class: "split", style: "margin-top:.5rem" },
        h("div", { class: "panel" },
          h("h3", {}, "1. Original Before Photo"),
          h("img", { src: r.images.before, alt: "Before photo", style: "max-width:100%;border-radius:6px" }),
          h("p", { class: "hint" }, "Original complaint evidence with EXIF timestamp & Nanded GPS."),
        ),
        h("div", { class: "panel" },
          h("h3", {}, "2. Plausible Repair (After)"),
          h("img", { src: r.images.plausible_after, alt: "Plausible repair photo", style: "max-width:100%;border-radius:6px" }),
          kvTable([
            ["Scene", r.plausible.scene],
            ["Change Estimate", r.plausible.changes_summary],
            ["Matched", (r.plausible.matched || []).join(" ") || "—"],
            ["Suspicious", (r.plausible.suspicious || []).join(" ") || "None"],
          ]),
        ),
        h("div", { class: "panel panel--grape" },
          h("h3", {}, "3. Suspicious / Cropped Copy (Needs Review!)"),
          h("img", { src: r.images.suspicious_after, alt: "Suspicious cropped photo", style: "max-width:100%;border-radius:6px" }),
          kvTable([
            ["Scene", `${r.suspicious.scene} (crop score: ${r.suspicious.crop_score})`],
            ["Signals", (r.suspicious.signals || []).join(", ")],
            ["Why Suspicious", (r.suspicious.suspicious || []).join(" ") || "—"],
            ["What Is Uncertain", (r.suspicious.uncertain || []).join(" ") || "—"],
            ["Next Evidence Request", (r.suspicious.next_evidence_request || []).join(" ") || "—"],
            ["Sent to Human Reviewer", r.suspicious.needs_human_review ? "YES (blocked from auto-resolution)" : "NO"],
          ]),
        ),
      ),
    );
  } catch (e) {
    setBadge("e4", false, "ERROR");
    out.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function runE5() {
  const out = $("#out-e5");
  out.replaceChildren(h("p", { class: "hint" }, "Running E5 disconnect/retry & silent citizen check…"));
  try {
    const r = await api("admin-demo/e5/", { method: "POST", body: {} });
    setBadge("e5", r.passed);
    out.replaceChildren(
      h("div", { class: "split" },
        h("div", { class: "panel" },
          h("h3", {}, "Disconnect → Reconnect → Retry"),
          kvTable([
            ["Saved Draft ID", r.retry_demo.draft_id],
            ["Idempotency Key", r.retry_demo.idempotency_key],
            ["First Reference", r.retry_demo.first_reference],
            ["Retry Reference", r.retry_demo.retry_reference],
            ["Single Grievance Guarantee", r.retry_demo.same_reference_on_retry ? "PASSED (1 case, 1 reference)" : "FAILED"],
            ["Changed Payload Rejected (409)", r.retry_demo.conflict_rejected_on_changed_payload ? "YES" : "NO"],
          ]),
        ),
        h("div", { class: "panel" },
          h("h3", {}, "Citizen Who Never Replies"),
          kvTable([
            ["Case ID", r.silence_demo.reference_no],
            ["Reminders Sent (Sweep 1)", String(r.silence_demo.first_sweep_reminders)],
            ["Reminders Sent (Sweep 2)", `${r.silence_demo.second_sweep_reminders} (no spam)`],
            ["Urgent Flagged for Human", r.silence_demo.silent_flagged ? "YES" : "NO"],
            ["Case Status", `${r.silence_demo.status} (closed by silence: ${r.silence_demo.closed_by_silence ? "YES" : "NO"})`],
          ]),
        ),
      ),
    );
  } catch (e) {
    setBadge("e5", false, "ERROR");
    out.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function runE6() {
  const out = $("#out-e6");
  out.replaceChildren(h("p", { class: "hint" }, "Running E6 burst vs recurring hotspot comparison…"));
  try {
    const r = await api("admin-demo/e6/", { method: "POST", body: {} });
    setBadge("e6", r.passed);
    out.replaceChildren(
      h("p", { class: "hint" }, r.explanation),
      h("div", { class: "split" },
        h("div", { class: "panel" },
          h("h3", {}, "Several Reports of ONE Leak (L101–L103)"),
          kvTable([
            ["Reports", String(r.burst_only.report_count)],
            ["Distinct Incidents", String(r.burst_only.distinct_incidents)],
            ["Recurring Hotspot?", r.burst_only.is_recurring ? "YES" : "NO"],
            ["Confidence", r.burst_only.confidence],
            ["Assessment", r.burst_only.hypothesis],
          ]),
        ),
        h("div", { class: "panel" },
          h("h3", {}, "Separate Leaks Months Apart (L041 + Burst)"),
          kvTable([
            ["Reports", String(r.with_prior_repair.report_count)],
            ["Distinct Incidents", String(r.with_prior_repair.distinct_incidents)],
            ["Intervening Repair", r.with_prior_repair.has_intervening_repair ? "YES (repaired 2026-09-09)" : "NO"],
            ["Recurring Hotspot?", r.with_prior_repair.is_recurring ? "YES" : "NO"],
            ["Confidence (with repair)", r.with_prior_repair.confidence],
            ["Confidence (repair removed)", r.without_repair_record.confidence],
            ["Cited Cases", r.with_prior_repair.case_ids.map((c) => `${c.case_id} (${c.filed_on})`).join(", ")],
            ["Proposed Inspection", r.with_prior_repair.recommended_action],
            ["Alternative Causes", r.with_prior_repair.alternative_causes.join(" · ")],
          ]),
        ),
      ),
    );
  } catch (e) {
    setBadge("e6", false, "ERROR");
    out.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function runE7() {
  const out = $("#out-e7");
  out.replaceChildren(h("p", { class: "hint" }, "Running E7 simulated clock dispute & escalation check…"));
  try {
    const r = await api("admin-demo/e7/", { method: "POST", body: {} });
    setBadge("e7", r.passed);
    out.replaceChildren(
      kvTable([
        ["Single Reference ID", r.reference_no],
        ["Original Filed At (Age Preserved)", fmtDate(r.original_filed_at)],
        ["Original SLA Due", fmtDate(r.original_due_at)],
        ["Final Status", `${r.final_status} (NOT closed)`],
        ["Final Escalation Level", `L${r.final_level} — ${r.final_level_label}`],
        ["Human Intervention Flag", r.needs_human_intervention ? "YES" : "NO"],
        ["Duplicate Dispute Replay Ignored", r.dispute_replay_ignored ? "YES" : "NO"],
        ["Duplicate Clock Tick Ignored", r.supervisor_tick_replay_ignored ? "YES" : "NO"],
      ]),
      h("h3", { style: "margin-top:.75rem" }, "Complete Escalation Timeline Under One ID"),
      h("table", { class: "table" },
        h("thead", {}, h("tr", {}, h("th", {}, "Time"), h("th", {}, "Trigger"), h("th", {}, "Transition"), h("th", {}, "New Owner"), h("th", {}, "Prev Due"), h("th", {}, "New Due (+h)"))),
        h("tbody", {}, r.timeline.map((e) => h("tr", {},
          h("td", {}, fmtDate(e.occurred_at)),
          h("td", {}, h("b", {}, e.trigger_kind)),
          h("td", {}, `L${e.from_level} → L${e.to_level}`),
          h("td", {}, e.to_owner),
          h("td", {}, e.previous_due_at ? fmtDate(e.previous_due_at) : "—"),
          h("td", {}, e.new_due_at ? `${fmtDate(e.new_due_at)} (+${e.window_hours}h)` : "Intervention"),
        ))),
      ),
    );
  } catch (e) {
    setBadge("e7", false, "ERROR");
    out.replaceChildren(h("p", { class: "hint" }, e.message));
  }
}

async function init() {
  try {
    const p = await api("policies/");
    $("#sum-policy").textContent = p.active_version;
  } catch { /* ignore */ }
}

$("#btn-e1").onclick = () => runE1(false);
$("#btn-e1-reset").onclick = () => runE1(true);
$("#btn-e2").onclick = runE2;
$("#btn-e3").onclick = runE3;
$("#btn-e4").onclick = runE4;
$("#btn-e5").onclick = runE5;
$("#btn-e6").onclick = runE6;
$("#btn-e7").onclick = runE7;

$("#run-all").onclick = async () => {
  await runE1(false);
  await runE2();
  await runE3();
  await runE4();
  await runE5();
  await runE6();
  await runE7();
  toast("All 7 extension demo checks completed.");
};

init();
