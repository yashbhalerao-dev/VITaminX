/* Citizen Tracking Page extension: dynamic schema follow-up questions (E1) and escalation/reminder status (E5/E7). */
import { $, h, api, toast } from "./core.js";

const app = $("#app");
const ref = app && app.dataset.ref;

async function mountTrackExt() {
  if (!ref) return;
  let t;
  try {
    t = await api(`track/${ref}/`);
  } catch {
    return;
  }

  let wrap = $("#ext-track-panel");
  if (!wrap) {
    wrap = h("div", { id: "ext-track-panel", style: "margin-top:1rem" });
    app.after(wrap);
  }
  const nodes = [];

  if (t.missing_fields && t.missing_fields.length || (t.invalid_fields && Object.keys(t.invalid_fields).length)) {
    const needed = [...new Set([...(t.missing_fields || []), ...Object.keys(t.invalid_fields || {})])];
    const inputs = {};
    const form = h("form", {
      class: "panel",
      onsubmit: async (ev) => {
        ev.preventDefault();
        const answers = {};
        for (const fid of needed) {
          const def = (t.field_prompts || {})[fid] || { type: "text" };
          const raw = inputs[fid].value;
          if (raw === "") continue;
          if (def.type === "integer") answers[fid] = Number.isInteger(Number(raw)) ? parseInt(raw, 10) : raw;
          else if (def.type === "boolean") answers[fid] = raw === "true" ? true : raw === "false" ? false : raw;
          else answers[fid] = raw;
        }
        try {
          await api(`track/${ref}/answers/`, { method: "POST", body: { answers } });
          toast("Details saved.");
          window.location.reload();
        } catch (e) {
          toast(e.message || "Please check your answers.", "error");
        }
      },
    },
      h("h2", {}, `Additional detail requested (Rules ${t.rules_version || "V1"})`),
      h("p", { class: "hint" }, "Your complaint stays open with the same reference number and filing date. Please provide only the missing or invalid detail(s) below."),
      needed.map((fid) => {
        const def = (t.field_prompts || {})[fid] || { prompt: fid, type: "text", constraint: "" };
        const err = (t.invalid_fields || {})[fid];
        let control;
        if (def.type === "boolean") {
          control = h("select", { id: `ext-f-${fid}` },
            h("option", { value: "" }, "Select…"),
            h("option", { value: "true" }, "Yes (true)"),
            h("option", { value: "false" }, "No (false)"),
          );
        } else if (def.type === "enum" && def.constraint) {
          control = h("select", { id: `ext-f-${fid}` },
            h("option", { value: "" }, "Select…"),
            def.constraint.split("|").map((c) => h("option", { value: c }, c)),
          );
        } else {
          control = h("input", { id: `ext-f-${fid}`, type: def.type === "integer" ? "number" : "text", placeholder: def.constraint || "" });
        }
        inputs[fid] = control;
        return h("div", { style: "margin-bottom:0.75rem" },
          h("label", { for: `ext-f-${fid}`, style: "display:block;font-weight:600" }, def.prompt || fid),
          control,
          err ? h("p", { class: "hint", style: "color:var(--chilli)" }, `Invalid: ${err}`) : null,
        );
      }),
      h("button", { class: "btn btn--small btn--gold", type: "submit" }, "Submit details"),
    );
    nodes.push(form);
  }

  if (t.needs_human_intervention) {
    nodes.push(h("div", { class: "panel panel--grape", role: "alert" },
      h("p", {}, h("b", {}, "Escalated for human intervention: "), "This case has exceeded senior officer review timelines and is flagged for immediate district attention under the same reference number."),
    ));
  }

  wrap.replaceChildren(...nodes);
}

mountTrackExt();
