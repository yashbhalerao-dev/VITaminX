import {api, upload, h, icon, csrfToken, T} from "./core.js";

const node = id => document.getElementById("nv-" + id);
const root = node("voice"), panel = node("panel"), launch = node("launch"), log = node("log");
const input = node("text"), mic = node("mic"), language = node("language"), sound = node("sound");
const sarvam = root.dataset.sarvam === "1", citizen = root.dataset.file === "1";
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let lang = language.value, translations = {}, history = [], topic = "", session = "", draft = null;
let browserFailed = false, busy = false, stopInput, speechId = 0, player, disabledCloud = false;
const t = key => translations["voice." + key] || T(`voice.${key}`);
const post = (path, body) => api(path + "?lang=" + lang, {method:"POST", body:{...body, language:lang}});
const scroll = () => { log.scrollTop = log.scrollHeight; };

function state(key, message = t(key)) {
  root.dataset.state = key;
  node("state").textContent = message;
  mic.replaceChildren(icon(key === "listen" ? "mic-off" : "mic"));
  mic.setAttribute("aria-pressed", String(key === "listen"));
}
function bubble(text, mine = false) {
  const row = h("div", {class:mine ? "nv-own" : "", lang}, text);
  log.append(row);
  scroll();
  return row;
}
function silence() {
  speechId++;
  if (player) {
    player.pause();
    URL.revokeObjectURL(player.src);
    player = null;
  }
  if (root.dataset.state === "speaking") {
    window.speechSynthesis?.cancel();
    state("ready");
  }
}
async function speak(text, privateData = false, token = null) {
  silence();
  if (!sound.checked || panel.hidden || !text) return;
  const id = speechId;
  state("speaking");
  const finish = ok => {
    if (id !== speechId) return;
    silence();
    if (!ok) state("error", t("audio"));
  };
  const voice = window.speechSynthesis?.getVoices().find(v => v.lang.startsWith(lang));
  if (!privateData && ((sarvam && !disabledCloud) || (token && !voice)) && text.length <= 1000) {
    try {
      const res = await fetch("/api/voice/speech/", {method:"POST",
        headers:{"Content-Type":"application/json","X-CSRFToken":csrfToken()},
        body:JSON.stringify(token ? {speech_token:token,language:lang} : {text,language:lang}), signal:AbortSignal.timeout(30000)});
      if (!res.ok) throw Error();
      const blob = await res.blob();
      if (id !== speechId) return;
      player = new Audio(URL.createObjectURL(blob));
      player.onended = () => finish(true);
      player.onerror = () => finish(false);
      await player.play();
      return;
    } catch {
      if (id !== speechId) return;
    }
  }
  if (!window.speechSynthesis) return finish(false);
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = lang + "-IN";
  if (voice) utterance.voice = voice;
  utterance.onend = () => finish(true);
  utterance.onerror = () => finish(false);
  speechSynthesis.speak(utterance);
}
function reply(text, privateData = false, token = null) {
  const row = bubble(text);
  speak(text, privateData, token);
  return row;
}
function cancelInput() {
  stopInput?.(true);
  stopInput = null;
}
function lock(value) {
  busy = value;
  for (const b of panel.querySelectorAll("button:not(#nv-close),select,#nv-text")) b.disabled = value;
}
async function run(task) {
  if (busy) return;
  silence();
  cancelInput();
  lock(true);
  state("busy");
  try {
    await task();
    if (root.dataset.state === "busy") state("ready");
  } catch (err) {
    state("error", err.message || t("error"));
  } finally {
    lock(false);
    scroll();
  }
}
function reset() {
  cancelInput();
  silence();
  history = [];
  session = topic = input.value = "";
  draft = null;
  log.replaceChildren();
  bubble(t("welcome")).append(h("small", {}, t("note")));
  state("ready");
}
function requireCitizen() {
  if (citizen) return true;
  const row = reply(t("login"));
  if (root.dataset.staff === "0") row.append(h("a", {href:root.dataset.login}, T("nav.sign_in")));
  return false;
}
function clearDraft() {
  draft?.remove();
  draft = null;
}
function showCase(data) {
  const status = [data.status_label, data.department, data.due_text].filter(Boolean).join(" · ");
  const row = bubble(status);
  row.append(h("a", {href:"/track/" + encodeURIComponent(data.reference_no) + "/"}, data.reference_no));
  for (const event of data.timeline.slice(-3)) row.append(h("small", {}, event.message));
  speak(status, true);
}
async function track(ref) {
  if (!requireCitizen()) return;
  const {results} = await api("me/grievances/?lang=" + lang);
  if (!results.length) return reply(t("none"));
  const selected = results.find(r => r.reference_no === ref);
  if (selected) return showCase(await api("track/" + encodeURIComponent(ref) + "/?lang=" + lang));
  const row = bubble(t("track"));
  for (const item of results) {
    const id = item.reference_no;
    row.append(h("button", {onclick:() => run(async () => showCase(await api("track/" + encodeURIComponent(id) + "/?lang=" + lang)))},
      id + " · " + item.status_label));
  }
  speak(results[0].status_label, true);
}
async function start() {
  if (!requireCitizen()) return;
  const res = await post("chat/session/", {});
  clearDraft();
  session = res.session_id;
  reply(t("describe"));
}
async function collect(text) {
  clearDraft();
  const res = await post("chat/message/", {session_id:session, text});
  reply(res.messages.join(" "), true);
  if (!res.draft) return;
  const d = res.draft;
  draft = bubble(t("review") + "\n" + [d.description,d.category_label,d.department,d.taluka,d.locality].filter(Boolean).join("\n"));
  const consent = h("input", {type:"checkbox"});
  const id = session;
  draft.append(h("label", {}, consent, translations["slip.consent"] || T("slip.consent")),
    h("button", {class:"nv-submit", onclick:() => run(async () => {
      if (id !== session) return;
      const result = await post("chat/confirm/", {session_id:id, consent:consent.checked, idempotency_key:"voice-" + id});
      clearDraft();
      session = "";
      bubble(result.messages.join(" "));
      showCase(result.tracking);
    })}, t("confirm")));
}
async function send(text) {
  const ref = text.match(/\b[A-Z]{2,5}-\d{4}-\d{6}-[A-Z0-9]{4}\b/i);
  bubble(text, true);
  input.value = "";
  if (ref || /^(track( my)?( complaint)?|my complaints|status|मेरी शिकायतें|मेरी शिकायत की स्थिति|माझ्या तक्रारी|माझ्या तक्रारीची स्थिती)[.?!। ]*$/i.test(text))
    return track(ref?.[0].toUpperCase());
  if (session) return collect(text);
  if (/^(?:(?:i want to |please )?(?:file|register|submit|start|new)(?: a)?(?: new)? (?:complaint|grievance)|नई शिकायत|शिकायत दर्ज (?:करें|करो|करनी है)|नवीन तक्रार|तक्रार नोंदवा)[.?!। ]*$/i.test(text))
    return start();
  const data = await post("voice/help/", {text, history, topic});
  topic = data.topic;
  history = [...history,text,data.answer].slice(-6);
  const row = reply(data.answer, false, data.speech_token);
  row.append(h("small", {}, data.source === "ai" ? "AI" : t("guide")));
}
function submit(value) {
  const text = value.trim().slice(0,1200);
  if (text && !busy) run(() => send(text));
}
function failure(reason) {
  state("error", t(["NotAllowedError","SecurityError","not-allowed","service-not-allowed"].includes(reason) ? "denied" : "error"));
}
function browserListen() {
  if (!Recognition) return failure();
  const rec = new Recognition();
  rec.lang = lang + "-IN";
  rec.maxAlternatives = 1;
  let active = true;
  stopInput = discard => {
    if (discard) { active = false; rec.abort(); }
    else rec.stop();
  };
  rec.onresult = e => {
    if (!active) return;
    active = false;
    stopInput = null;
    const text = e.results[0][0].transcript.trim();
    if (text) submit(text);
    else failure();
  };
  rec.onerror = e => {
    if (!active) return;
    if (["network","language-not-supported","service-not-allowed"].includes(e.error)) browserFailed = true;
    failure(e.error);
    active = false;
    stopInput = null;
  };
  rec.onend = () => {
    if (active) { stopInput = null; failure(); }
  };
  rec.onstart = () => { if (active) state("listen"); };
  const timeout = setTimeout(() => {
    if (active) { active = false; stopInput = null; browserFailed = true; rec.abort(); failure(); }
  }, 35000);
  rec.addEventListener("end", () => clearTimeout(timeout), {once:true});
  rec.start();
}
async function listen() {
  if (stopInput) return stopInput(false);
  silence();
  state("busy");
  let stream, active = true;
  const release = () => stream?.getTracks().forEach(track => track.stop());
  try {
    const useSarvam = sarvam && !disabledCloud;
    const useGemini = root.dataset.gemini === "1" && (!Recognition || browserFailed);
    if ((!useSarvam && !useGemini) || !navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) return browserListen();
    stopInput = () => { active = false; stopInput = null; state("ready"); };
    stream = await navigator.mediaDevices.getUserMedia({audio:true});
    if (!active) return release();
    const recorder = new MediaRecorder(stream), chunks = [];
    const timer = setTimeout(() => stopInput?.(false), 30000);
    stopInput = discard => {
      if (discard) active = false;
      clearTimeout(timer);
      if (recorder.state !== "inactive") recorder.stop();
      release();
      stopInput = null;
    };
    recorder.ondataavailable = e => chunks.push(e.data);
    recorder.onerror = () => { if (active) { cancelInput(); failure(); } };
    recorder.onstop = () => {
      clearTimeout(timer);
      release();
      if (!active) return;
      stopInput = null;
      run(async () => {
        const form = new FormData();
        form.set("language",lang);
        form.set("audio",new Blob(chunks, {type:recorder.mimeType}),"voice");
        let result;
        try { result = await upload(useSarvam ? "voice/speech/" : "chat/transcribe/",form); }
        catch { disabledCloud = true; return failure(); }
        if (!result.text?.trim()) return failure();
        if (!panel.hidden) await send(result.text.trim().slice(0,1200));
      });
    };
    recorder.start();
    state("listen");
  } catch (err) {
    if (!active) return;
    cancelInput();
    release();
    disabledCloud = true;
    failure(err.name);
  }
}

node("send").append(icon("send"));
node("file").onclick = () => run(start);
node("track").onclick = () => run(() => track());
node("clear").onclick = reset;
node("form").onsubmit = e => { e.preventDefault(); submit(input.value); };
mic.onclick = listen;
sound.onchange = () => { if (!sound.checked) silence(); };
language.onchange = () => run(async () => {
  const code = language.value;
  try {
    const res = await fetch(window.NIVARAN.i18nUrl.replace("/" + window.NIVARAN.lang + ".json","/" + code + ".json"));
    if (!res.ok) throw Error(t("error"));
    translations = await res.json();
    lang = code;
    panel.lang = code;
    for (const name of ["file","track"]) node(name).textContent = t(name);
    panel.querySelector("strong").textContent = t("title");
    sound.nextSibling.textContent = " " + t("sound");
    input.placeholder = t("type");
    input.setAttribute("aria-label", t("type"));
    for (const name of ["mic","send","close","clear"]) node(name).setAttribute("aria-label",t(name));
    if (!history.length && !session && log.children.length === 1) reset();
    else bubble(t("welcome"));
  } catch (err) { language.value = lang; throw err; }
});
launch.onclick = () => {
  launch.hidden = true;
  panel.hidden = false;
  launch.setAttribute("aria-expanded","true");
  node("close").focus();
  scroll();
};
node("close").onclick = () => {
  panel.hidden = true;
  launch.hidden = false;
  launch.setAttribute("aria-expanded","false");
  cancelInput();
  silence();
  if (!busy) state("ready");
  launch.focus();
};
panel.onkeydown = e => { if (e.key === "Escape") node("close").click(); };
window.addEventListener("pagehide", () => { cancelInput(); silence(); });
reset();
