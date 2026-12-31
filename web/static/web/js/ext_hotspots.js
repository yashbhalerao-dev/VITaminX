/* Officer Insights Extension: Recurring Hotspots & Preventive Inspection Proposals (E6). */
import { $, h, api, toast } from "./core.js";

async function mountHotspots() {
  const host = $("#depts");
  if (!host) return;
  const panel = h("div", { class: "panel", id: "e6-hotspots", style: "margin-top:1.5rem" });
  host.closest(".panel").after(panel);

  const compOut = h("div", { style: "margin-top:0.75rem" });
  const listOut = h("div", { style: "margin-top:1rem" });

  const runCompare = async () => {
    try {
      const c = await api("hotspots/compare/", { method: "POST", body: {} });
      compOut.replaceChildren(
        h("p", { class: "hint" }, c.explanation),
        h("div", { class: "split" },
          h("div", { class: "panel" },
            h("h3", {}, "Burst (L101–L103, same incident)"),
            h("p", {}, `Reports: ${c.burst_only.report_count} · Distinct incidents: ${c.burst_only.distinct_incidents} · Recurring: ${c.burst_only.is_recurring ? "Yes" : "No"} · Confidence: ${c.burst_only.confidence}`),
            h("p", { class: "hint" }, c.burst_only.hypothesis),
          ),
          h("div", { class: "panel" },
            h("h3", {}, "With Earlier Repaired Incident (L041 + burst)"),
            h("p", {}, `Reports: ${c.with_prior_repair.report_count} · Distinct incidents: ${c.with_prior_repair.distinct_incidents} · Recurring: ${c.with_prior_repair.is_recurring ? "Yes" : "No"} · Confidence: ${c.with_prior_repair.confidence}`),
            h("p", { class: "hint" }, c.with_prior_repair.hypothesis),
          ),
        ),
      );
    } catch (e) { toast(e.message, "error"); }
  };

  const loadList = async () => {
    try {
      const data = await api("hotspots/recurrence/");
      if (!data.hotspots.length) {
        listOut.replaceChildren(h("p", { class: "empty" }, "No recurring multi-incident hotspots detected yet."));
        return;
      }
      listOut.replaceChildren(data.hotspots.slice(0, 10).map((r) => h("div", { style: "padding:0.65rem 0;border-bottom:1px solid #eee" },
        h("b", {}, `${r.taluka} — ${r.locality || "broad"} (${r.category_id})`),
        " · ", h("span", { class: "pill" }, `${r.confidence} confidence`),
        " · ", h("span", { class: "pill" }, r.proposal_status || "PROPOSED"),
        h("p", {}, r.hypothesis),
        h("p", { class: "hint" }, `Action: ${r.recommended_action} | Uncertainty: ${r.uncertainty_note}`),
        r.proposal_id ? h("div", { style: "display:flex;gap:0.4rem" },
          ["ACCEPTED", "DISMISSED"].map((dec) => h("button", { class: "btn btn--small", type: "button", onclick: async () => {
            const reason = window.prompt(`Reason to mark inspection proposal ${dec}:`);
            if (!reason) return;
            try {
              await api(`hotspots/proposals/${r.proposal_id}/review/`, { method: "POST", body: { decision: dec, reason } });
              toast(`Proposal ${dec}`);
              await loadList();
            } catch (e) { toast(e.message, "error"); }
          } }, dec)),
        ) : null,
      )));
    } catch (e) {
      listOut.replaceChildren(h("p", { class: "hint" }, e.message));
    }
  };

  panel.append(
    h("h2", {}, "Recurring Hotspots & Root-Cause Proposals (E6)"),
    h("p", { class: "hint" }, "Separates repeated incidents over time (with intervening repairs) from multiple reports of one active incident. All root causes are labelled estimates for officer review."),
    h("button", { class: "btn btn--small", type: "button", onclick: runCompare }, "Compare single leak burst vs recurring leaks"),
    compOut,
    listOut,
  );
  await loadList();
}

mountHotspots();
