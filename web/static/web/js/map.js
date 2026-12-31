/* Officer hotspot map. Taluka heat markers are approximate; case pins require citizen-shared device coordinates. */
import { $, h, api, asLoginRedirect, T } from "./core.js";

const rows = $("#rows");
const catSelect = $("#f-cat");
const mapElement = $("#map");
const mapStatus = $("#map-status");
const L = window.L;
let map = null;
let layer = null;
let tileLayer = null;
let currentData = null;
let defaultCentre = null;
let tileFailed = false;
let tilesReady = false;
let tilesLoaded = 0;
let tilesErrored = 0;
let dataError = false;
let dataLoading = false;
let requestId = 0;
const markers = new Map();
const locationMarkers = new Map();

function colour(heat) {
  if (heat >= 16) return "#C92A22";
  if (heat >= 8) return "#FF7A1A";
  if (heat >= 4) return "#FFB703";
  return "#1F7A3A";
}

function validPosition(lat, lng) {
  if (lat == null || lng == null || typeof lat === "boolean" || typeof lng === "boolean"
    || String(lat).trim() === "" || String(lng).trim() === "") return false;
  const latitude = Number(lat);
  const longitude = Number(lng);
  return Number.isFinite(latitude) && Number.isFinite(longitude)
    && latitude >= -90 && latitude <= 90 && longitude >= -180 && longitude <= 180;
}

function updateMapStatus(data = currentData) {
  let message = "";
  const mappedCount = data ? data.talukas.filter((t) => validPosition(t.lat, t.lng)).length + data.locations.length : 0;
  const rowCount = data ? data.talukas.length + data.unplaced.length : 0;
  if (dataLoading) message = T("map.loading");
  else if (dataError) message = T("map.failed");
  else if (data && rowCount === 0 && mappedCount === 0) message = T("map.empty");
  else if (data && mappedCount === 0) message = T("map.no_locations");
  else if (tileFailed) message = T("map.tiles_failed");
  else if (!tilesReady) message = T("map.loading");
  mapStatus.textContent = message;
  mapStatus.hidden = !message;
  mapElement.setAttribute("aria-busy", String(Boolean(message && message === T("map.loading"))));
}

function initMap(centre) {
  defaultCentre = [Number(centre[0]), Number(centre[1])];
  map = L.map(mapElement, { scrollWheelZoom: false, minZoom: 5, maxZoom: 19, attributionControl: true })
    .setView(defaultCentre, 8);
  tileLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    minZoom: 5,
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(map);
  layer = L.layerGroup().addTo(map);
  tileLayer.on("loading", () => {
    tileFailed = false;
    tilesReady = false;
    tilesLoaded = 0;
    tilesErrored = 0;
    updateMapStatus();
  });
  tileLayer.on("tileload", () => {
    tilesLoaded += 1;
    tileFailed = false;
  });
  tileLayer.on("tileerror", () => {
    tilesErrored += 1;
    if (tilesLoaded === 0) tileFailed = true;
    updateMapStatus();
  });
  tileLayer.on("load", () => {
    tilesReady = true;
    tileFailed = tilesErrored > 0 && tilesLoaded === 0;
    updateMapStatus();
  });

  const resize = () => requestAnimationFrame(() => map && map.invalidateSize({ pan: false }));
  window.addEventListener("resize", resize);
  if ("ResizeObserver" in window) new ResizeObserver(resize).observe(mapElement);
}

function formatLocalities(t) {
  const localities = Array.isArray(t.localities) ? t.localities.filter((item) => item && item.label) : [];
  return localities.map((item) => (item.count > 1 ? `${item.label} (${item.count})` : item.label)).join(", ");
}

function popup(t) {
  const categories = Array.isArray(t.top_categories) ? t.top_categories : [];
  const areas = formatLocalities(t);
  return h("div", {},
    h("b", {}, t.taluka_label || t.taluka),
    areas ? h("div", {}, T("map.localities", { areas })) : null,
    h("div", {}, T("map.popup", t)),
    categories.length ? h("div", { class: "hint" }, categories.map((c) => `${c.label} (${c.count})`).join("; ")) : null);
}

function incidentPopup(location) {
  const place = [location.locality, location.taluka].filter(Boolean).join(", ") || "-";
  const status = T(`status.${location.status}`);
  const sourceKey = location.location_source === "device_gps" ? "map.case_source_gps" : "map.case_source_pin";
  const accuracy = Number(location.accuracy_m);
  return h("div", {},
    h("b", {}, location.locality ? `${location.locality} · ${T("map.case", { reference: location.reference_no })}` : T("map.case", { reference: location.reference_no })),
    h("div", {}, T("map.case_category", { category: location.category || "-" })),
    h("div", {}, T("map.case_status", { status })),
    h("div", {}, T("map.case_place", { place })),
    h("div", { class: "hint" }, T(sourceKey)),
    Number.isFinite(accuracy) && accuracy > 0
      ? h("div", { class: "hint" }, T("map.gps_accuracy", { accuracy: Math.round(accuracy) }))
      : null,
    h("a", { href: `/officer/g/${encodeURIComponent(location.reference_no)}/` }, T("map.open_case")));
}

function render(data) {
  dataError = false;
  dataLoading = false;
  const talukas = Array.isArray(data.talukas) ? data.talukas : [];
  const unplaced = Array.isArray(data.unplaced) ? [...data.unplaced] : [];
  const locations = (Array.isArray(data.locations) ? data.locations : [])
    .filter((location) => validPosition(location.lat, location.lng));
  const placed = [];
  for (const t of talukas) {
    if (validPosition(t.lat, t.lng)) placed.push(t);
    else unplaced.push(t);
  }
  currentData = { ...data, talukas: placed, unplaced, locations };
  layer?.clearLayers();
  markers.clear();
  locationMarkers.clear();

  const all = [...placed, ...unplaced];
  rows.replaceChildren(...(all.length ? all.map((t) => {
    const hasPosition = validPosition(t.lat, t.lng) || locations.some((loc) => (loc.taluka_key || loc.taluka) === t.taluka);
    const areas = formatLocalities(t);
    const tr = h("tr", {
      class: "row",
      tabindex: 0,
      onclick: () => focusOn(t),
      onkeydown: (e) => { if (e.key === "Enter") focusOn(t); },
    },
    h("td", {},
      h("b", {}, t.taluka_label || t.taluka),
      areas ? h("div", { class: "sub" }, areas) : null,
      hasPosition ? null : h("div", { class: "sub" }, T("map.not_on_map"))),
    h("td", {}, t.open), h("td", {}, t.urgent), h("td", {}, t.overdue), h("td", {}, h("b", {}, t.heat)),
    h("td", {}, (Array.isArray(t.top_categories) ? t.top_categories : []).map((c) => `${c.label} (${c.count})`).join("; ") || "-"));
    return tr;
  }) : [h("tr", {}, h("td", { colspan: 6, class: "empty" }, T("map.empty")))]));

  if (Array.isArray(data.centre) && data.centre.length === 2 && validPosition(data.centre[0], data.centre[1])) {
    defaultCentre = [Number(data.centre[0]), Number(data.centre[1])];
  }
  const talukaBounds = [];
  const pinBounds = [];
  if (map) {
    for (const t of placed) {
      const position = [Number(t.lat), Number(t.lng)];
      const open = Number.isFinite(Number(t.open)) ? Math.max(0, Number(t.open)) : 0;
      const heat = Number.isFinite(Number(t.heat)) ? Number(t.heat) : 0;
      const areas = formatLocalities(t);
      const name = areas ? `${t.taluka_label || t.taluka} (${areas})` : (t.taluka_label || t.taluka);
      const marker = L.circleMarker(position, {
        radius: Math.min(28, 8 + Math.sqrt(open) * 4),
        color: "#20112B",
        weight: 2,
        fillColor: colour(heat),
        fillOpacity: 0.85,
      });
      marker.bindPopup(popup(t));
      marker.bindTooltip(T("map.tip", { name, open: t.open }));
      marker.addTo(layer);
      markers.set(t.taluka, marker);
      talukaBounds.push(position);
    }
    for (const location of locations) {
      const position = [Number(location.lat), Number(location.lng)];
      const isGps = location.location_source === "device_gps";
      const marker = L.circleMarker(position, {
        radius: 8,
        color: "#20112B",
        weight: 2,
        fillColor: isGps ? "#0E7490" : "#6B1F8E",
        fillOpacity: 0.95,
      });
      marker.bindPopup(incidentPopup(location));
      marker.bindTooltip(location.locality
        ? `${location.locality} — ${T("map.case", { reference: location.reference_no })}`
        : T("map.case", { reference: location.reference_no }));
      marker.addTo(layer);
      const key = location.taluka_key || location.taluka;
      if (key) {
        const list = locationMarkers.get(key) || [];
        list.push(marker);
        locationMarkers.set(key, list);
      }
      pinBounds.push(position);
    }
    map.invalidateSize({ pan: false });
    if (pinBounds.length && placed.length <= 1) {
      map.fitBounds(L.latLngBounds(pinBounds), { padding: [32, 32], maxZoom: 15 });
    } else {
      const bounds = [...talukaBounds, ...pinBounds];
      if (bounds.length) map.fitBounds(L.latLngBounds(bounds), { padding: [24, 24], maxZoom: pinBounds.length ? 14 : 12 });
      else if (defaultCentre) map.setView(defaultCentre, 8);
    }
  }
  $("#note").textContent = data.not_shown_confidential ? T("map.hidden", { n: data.not_shown_confidential }) : "";
  updateMapStatus(currentData);
}

function focusOn(t) {
  if (!map) return;
  const pins = locationMarkers.get(t.taluka) || [];
  if (pins.length === 1) {
    map.invalidateSize({ pan: false });
    map.setView(pins[0].getLatLng(), Math.max(map.getZoom(), 15));
    pins[0].openPopup();
    return;
  }
  if (pins.length > 1) {
    map.invalidateSize({ pan: false });
    map.fitBounds(L.latLngBounds(pins.map((m) => m.getLatLng())), { padding: [32, 32], maxZoom: 15 });
    pins[0].openPopup();
    return;
  }
  const marker = markers.get(t.taluka);
  if (marker) {
    map.invalidateSize({ pan: false });
    map.setView(marker.getLatLng(), Math.max(map.getZoom(), 9));
    marker.openPopup();
  }
}

function showError(error) {
  dataError = true;
  dataLoading = false;
  currentData = null;
  layer?.clearLayers();
  markers.clear();
  locationMarkers.clear();
  rows.replaceChildren(h("tr", {}, h("td", { colspan: 6, class: "empty" }, error.message)));
  mapElement.setAttribute("aria-busy", "false");
  mapStatus.textContent = T("map.failed");
  mapStatus.hidden = false;
}

async function load() {
  const id = ++requestId;
  dataError = false;
  dataLoading = true;
  mapStatus.textContent = T("map.loading");
  mapStatus.hidden = false;
  try {
    const cat = catSelect.value;
    const data = await api(`hotspots/${cat ? `?category=${encodeURIComponent(cat)}` : ""}`);
    if (id === requestId) render(data);
  } catch (error) {
    if (id === requestId && !asLoginRedirect(error)) showError(error);
  }
}

(async () => {
  try {
    const [first, cats] = await Promise.all([api("hotspots/"), api("categories/")]);
    if (!Array.isArray(first.centre) || first.centre.length !== 2 || !validPosition(first.centre[0], first.centre[1])) {
      throw new Error("The hotspot API returned an invalid map centre.");
    }
    if (L) initMap([Number(first.centre[0]), Number(first.centre[1])]);
    else {
      mapElement.replaceWith(h("p", { class: "hint" }, T("map.failed")));
      mapStatus.textContent = T("map.failed");
    }

    const groups = new Map();
    cats.forEach((c) => { if (!groups.has(c.category)) groups.set(c.category, c.category_id); });
    [...groups.entries()].sort((a, b) => a[0].localeCompare(b[0])).forEach(([name, id]) => catSelect.append(h("option", { value: id }, name)));
    render(first);
  } catch (error) {
    if (!asLoginRedirect(error)) showError(error);
  }
})();

catSelect.addEventListener("change", load);