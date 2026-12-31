const cards = [...document.querySelectorAll(".dp-card")];
const search = document.querySelector("#dp-search");
function filter() {
  const query = search.value.toLowerCase().trim();
  for (const card of cards) card.hidden = !card.textContent.toLowerCase().includes(query);
  for (const section of document.querySelectorAll(".dp-columns section")) {
    const count = section.querySelectorAll(".dp-card:not([hidden])").length;
    section.hidden = !count;
    section.querySelector("small").textContent = count;
  }
  const n = cards.filter(card => !card.hidden).length;
  document.querySelector("#dp-count").textContent = n + (n === 1 ? " account" : " accounts");
  document.querySelector("#dp-empty").hidden = n > 0;
}
search.addEventListener("input", filter);
for (const link of document.querySelectorAll(".dp-links a")) {
  link.onclick = () => { search.value = ""; filter(); };
}
function unlock() {
  for (const c of cards) {
    c.querySelector("button").disabled = false;
    c.querySelector(".dp-open").textContent = "Log in →";
  }
}
window.addEventListener("pageshow", () => { unlock(); filter(); });
for (const card of cards) card.addEventListener("submit", async event => {
  event.preventDefault();
  const error = document.querySelector("#dp-error");
  error.hidden = true;
  for (const other of cards) other.querySelector("button").disabled = true;
  card.querySelector(".dp-open").textContent = "Opening…";
  try {
    const response = await fetch(card.action, {method:"POST", headers:{Accept:"application/json"}, body:new FormData(card), credentials:"same-origin"});
    const target = new URL((await response.json()).dashboard, location.origin);
    if (!response.ok || target.origin !== location.origin || !["/my/","/officer/"].includes(target.pathname)) throw Error();
    location.replace(target.href);
  } catch {
    unlock();
    error.hidden = false;
    error.scrollIntoView({block:"center"});
  }
});
