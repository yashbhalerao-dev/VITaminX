/* Officer Case Extensions panel (E1 policy history, E2 security blocks, E3 tasks & loops, E4 evidence review, E5 silence, E7 escalations). */
import { $, h, api, toast, fmtDate } from "./core.js";

const app = $("#app");
const ref = app && app.dataset.ref;

async function renderExtensions() {
  if (!ref) return;
  let g, taskData, escData;
  try {
    [g, taskData, escData] = await Promise.all([
      api(`grievances/${ref}/`),
      api(`grievances/${ref}/tasks/`),
      api(`grievances/${ref}/escalations/`),
    ]);
  } catch {
    return;
  }

  let wrap = $("#ext-case-panels");
  if (!wrap) {
    wrap = h("div", { id: "ext-case-panels", style: "margin-top:1rem" });
    app.after(wrap);
  }
  const panels = [];

  // E1: Policy version, dynamic answers & evidence mode
  panels.push(h("div", { class: "panel" },
    h("h2", {}, `Policy ${g.policy_version || "V1"} & Schema (E1)`),
    h("p", {},
      h("span", { class: "pill" }, `Evidence: ${g.evidence_mode || "original"}`), " ",
      h("span", { class: "pill" }, `Escalation windows: ${escData.supervisor_hours}h / ${escData.senior_hours}h`),
    ),
    g.answers && Object.keys(g.answers).length
      ? h("p", { class: "hint" }, "Citizen answers: " + JSON.stringify(g.answers))
      : h("p", { class: "hint" }, "No dynamic schema answers submitted yet."),
    g.missing_details && g.missing_details.length
      ? h("p", {}, h("b", {}, "Missing required fields: "), g.missing_details.join(", "))
      : null,
  ));

  // E2: Adversarial input warning
  if (g.adversarial_flags && g.adversarial_flags.length) {
    panels.push(h("div", { class: "panel panel--grape", role: "alert" },
      h("h2", {}, "Adversarial Directive Blocked (E2)"),
      h("p", {}, `Detected & ignored instruction-like text (${g.adversarial_flags.join(", ")}). Genuine complaint proceeds normally; permissions unchanged.`),
    ));
  }

  // E3: Linked tasks & hand-off loop control
  const makeBurst = async () => {
    try {
      await api(`grievances/${ref}/tasks/`, { method: "POST", body: { preset: "burst_pipe" } });
      toast("Burst-pipe task plan created.");
      await renderExtensions();
    } catch (e) { toast(e.message, "error"); }
  };
  const taskPanel = h("div", { class: "panel" },
    h("h2", {}, "Linked Department Tasks & Dependencies (E3)"),
    !taskData.tasks.length
      ? h("button", { class: "btn btn--small", type: "button", onclick: makeBurst }, "Create burst-pipe task plan (Water / Light / Road)")
      : h("div", {},
          h("p", { class: "hint" }, taskData.can_close ? "All required tasks complete." : `Parent stays open — waiting for: ${taskData.blocking_tasks.join(", ")}`),
          h("table", { class: "table" },
            h("thead", {}, h("tr", {},
              h("th", {}, "Task"), h("th", {}, "Dept"), h("th", {}, "Status"), h("th", {}, "Blocked By"), h("th", {}, "Actions"),
            )),
            h("tbody", {}, taskData.tasks.map((t) => h("tr", {},
              h("td", {}, h("b", {}, t.code), " — ", t.title),
              h("td", {}, t.department_id),
              h("td", {}, t.loop_frozen ? `FROZEN (${t.senior_owner})` : t.status),
              h("td", {}, t.blocked_by.length ? t.blocked_by.join(", ") : "-"),
              h("td", { style: "display:flex;gap:0.35rem;flex-wrap:wrap" },
                t.ready && t.status !== "COMPLETED"
                  ? h("button", { class: "btn btn--small", type: "button", onclick: async () => {
                      try { await api(`tasks/${t.id}/complete/`, { method: "POST", body: { note: "Completed" } }); toast(`${t.code} completed`); await renderExtensions(); } catch (e) { toast(e.message, "error"); }
                    } }, "Complete")
                  : null,
                t.status !== "COMPLETED" && !t.loop_frozen
                  ? h("button", { class: "btn btn--small", type: "button", onclick: async () => {
                      const dept = window.prompt("Target department ID (e.g. D001, D002, D021):", t.department_id === "D001" ? "D002" : "D001");
                      if (!dept) return;
                      try {
                        const r = await api(`tasks/${t.id}/transfer/`, { method: "POST", body: { department_id: dept.trim().toUpperCase(), reason: "Manual transfer" } });
                        toast(r.message);
                      } catch (e) { toast(e.message, "error"); }
                      await renderExtensions();
                    } }, "Transfer")
                  : null,
                t.loop_frozen
                  ? h("button", { class: "btn btn--small btn--gold", type: "button", onclick: async () => {
                      const reason = window.prompt("Senior officer reason to resume frozen task:");
                      if (!reason) return;
                      try { await api(`tasks/${t.id}/resume/`, { method: "POST", body: { reason } }); toast("Task resumed."); await renderExtensions(); } catch (e) { toast(e.message, "error"); }
                    } }, "Resume")
                  : null,
              ),
            ))),
          ),
        ),
  );
  panels.push(taskPanel);

  // E4: Independent photo verification signals summary
  if (g.photos && g.photos.length) {
    panels.push(h("div", { class: "panel" },
      h("h2", {}, "Field Verification & Anti-Spoofing Summary (E4)"),
      g.photos.map((p) => h("div", { style: "padding:0.5rem 0;border-bottom:1px solid #eee" },
        h("b", {}, `${p.kind} #${p.id}`), " · Verdict: ", h("span", { class: "pill" }, p.review ? p.review.verdict : "PENDING"),
        p.check && p.check.changes_summary ? h("p", { class: "hint" }, p.check.changes_summary) : null,
        p.provenance && p.provenance.suspicious && p.provenance.suspicious.length
          ? h("p", {}, h("b", {}, "Suspicious: "), p.provenance.suspicious.join(" "))
          : null,
        p.provenance && p.provenance.uncertain && p.provenance.uncertain.length
          ? h("p", {}, h("b", {}, "Uncertain: "), p.provenance.uncertain.join(" "))
          : null,
        h("div", { style: "display:flex;gap:0.4rem;margin-top:0.35rem" },
          ["APPROVED", "NEEDS_MORE_EVIDENCE", "REJECTED_PROOF"].map((dec) =>
            h("button", { class: "btn btn--small", type: "button", onclick: async () => {
              const note = window.prompt(`Reviewer note for marking ${dec}:`);
              if (!note) return;
              try {
                await api(`photos/${p.id}/review/`, { method: "POST", body: { decision: dec, note } });
                toast(`Marked ${dec}`);
                await renderExtensions();
              } catch (e) { toast(e.message, "error"); }
            } }, dec.replaceAll("_", " ")),
          ),
        ),
      )),
    ));
  }

  // E5 & E7: Continuity reminders & Escalation ladder
  panels.push(h("div", { class: "panel" },
    h("h2", {}, `Escalation Ladder (E7) · L${escData.escalation_level} ${escData.escalation_level_label}`),
    escData.needs_human_intervention
      ? h("p", { role: "alert" }, h("b", {}, "FLAGGED FOR HUMAN INTERVENTION: Senior officer deadline missed or top-level dispute."))
      : null,
    g.continuity && (g.continuity.reminder_count || g.continuity.silent_flagged)
      ? h("p", { class: "hint" }, `Silent-citizen reminders sent: ${g.continuity.reminder_count}. Flagged: ${g.continuity.silent_flagged ? "Yes" : "No"} (silence never closes a case).`)
      : null,
    h("p", { class: "hint" }, `Original age preserved from: ${fmtDate(escData.original_created_at)} · Original SLA due: ${escData.original_due_at ? fmtDate(escData.original_due_at) : "-"}`),
    escData.escalations.length
      ? h("ul", {}, escData.escalations.map((e) => h("li", {},
          h("b", {}, `${e.trigger_kind}: L${e.from_level} → L${e.to_level} (${e.to_owner})`),
          ` · next due: ${e.new_due_at ? fmtDate(e.new_due_at) : "intervention"} · ${e.reason}`,
        )))
      : h("p", { class: "hint" }, "No escalations yet."),
  ));

  wrap.replaceChildren(...panels);
}

renderExtensions();
