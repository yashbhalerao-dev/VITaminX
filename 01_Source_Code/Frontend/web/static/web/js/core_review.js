/* Officer additions: immediate-danger alerts on the desk; recurrence, precedent strength and grouping checks on a case. */
import { $, h, api, toast, fmtDate } from "./core.js";

const WORDS = {
  en: { alerts: "Immediate danger mentioned", ack: "I have seen this", filed: "Filed as", unfiled: "Not filed yet", signals: "Checks for this case",
    recur: "Likely to recur: reports in {n} separate months of the last year", weak: "No strong past precedent. Do not rely on the similar cases.",
    place: "Grouped without a village or ward on every report. Please check that it is the same problem.", split: "Separate from incident", why: "Why is this a different problem?" },
  hi: { alerts: "तत्काल खतरे का ज़िक्र", ack: "मैंने देख लिया", filed: "दर्ज", unfiled: "अभी दर्ज नहीं", signals: "इस मामले की जाँच",
    recur: "दोबारा होने की संभावना: पिछले साल के {n} अलग महीनों में शिकायतें", weak: "कोई ठोस पुराना उदाहरण नहीं। मिलते-जुलते मामलों पर निर्भर न रहें।",
    place: "हर रिपोर्ट में गाँव या वार्ड नहीं है। जाँचें कि समस्या एक ही है।", split: "घटना से अलग करें", why: "यह अलग समस्या क्यों है?" },
  mr: { alerts: "तातडीच्या धोक्याचा उल्लेख", ack: "मी पाहिले", filed: "नोंद", unfiled: "अजून नोंदवलेली नाही", signals: "या प्रकरणाची तपासणी",
    recur: "पुन्हा घडण्याची शक्यता: मागील वर्षातील {n} वेगवेगळ्या महिन्यांत तक्रारी", weak: "ठोस जुना दाखला नाही. मिळत्याजुळत्या प्रकरणांवर अवलंबून राहू नका.",
    place: "प्रत्येक तक्रारीत गाव किंवा वॉर्ड नाही. समस्या एकच आहे का ते तपासा.", split: "घटनेतून वेगळे करा", why: "ही वेगळी समस्या का आहे?" },
};
const L = WORDS[(document.documentElement.lang || "en").slice(0, 2)] || WORDS.en;
const fail = (e) => toast(e.message, "error");

async function alerts() {
  const box = h("div");
  $("#stats").before(box);
  const load = async () => {
    let data;
    try { data = await api("safety/alerts/"); } catch (e) { if (e.status !== 403) fail(e); return; }
    box.replaceChildren();
    if (!data.alerts.length) return;
    box.append(h("div", { class: "panel panel--grape", role: "alert" }, h("h2", {}, L.alerts), data.alerts.map((a) => h("div", { class: "case" },
      h("b", {}, [a.locality, a.taluka].filter(Boolean).join(", ") || "?"), " · ", fmtDate(a.raised_at), h("p", {}, a.said),
      h("p", { class: "hint" }, a.reference_no ? `${L.filed} ${a.reference_no}` : L.unfiled),
      h("button", { class: "btn btn--small", type: "button", onclick: async () => {
        try { await api("safety/alerts/", { method: "POST", body: { session_id: a.session_id } }); await load(); } catch (e) { fail(e); }
      } }, L.ack)))));
  };
  await load();
  setInterval(load, 30000);
}

async function signals(ref) {
  let s;
  try { s = await api(`grievances/${ref}/signals/`); } catch { return; } // the case page reports its own errors
  const split = async () => {
    const reason = window.prompt(L.why);
    if (!reason) return;
    try { await api(`grievances/${ref}/unlink/`, { method: "POST", body: { reason } }); window.location.reload(); } catch (e) { fail(e); }
  };
  const lines = [
    s.likely_to_recur ? h("p", {}, L.recur.replace("{n}", s.recurrence_history_months)) : null,
    s.no_strong_precedent ? h("p", {}, L.weak) : null,
    s.place_confirmed === false ? h("p", {}, L.place) : null,
    s.incident ? h("button", { class: "btn btn--small", type: "button", onclick: split }, `${L.split} ${s.incident}`) : null,
  ].filter(Boolean);
  if (lines.length) $("#app").before(h("div", { class: "panel" }, h("h2", {}, L.signals), lines));
}

const app = $("#app");
if (app && app.dataset.ref) signals(app.dataset.ref);
else if ($("#stats")) alerts();
