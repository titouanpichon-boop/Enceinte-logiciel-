// Télécommande de l'enceinte : aucune dépendance, aucune ressource externe.
"use strict";

const $ = (id) => document.getElementById(id);
const POLL_MS = 2000;
const SEND_EVERY_MS = 150;          // curseurs : au plus un envoi toutes les 150 ms

const LABELS = { clock: "Heure", music: "Musique", auto: "Auto" };
const SCENES = { clock: "Heure", music: "Musique", idle: "Aucune lecture" };
const PRESETS = [
  { name: "Rouge", bg: "#D8283A", tile: "#F3E7D3" },
  { name: "Bleu nuit", bg: "#14213D", tile: "#E2B85A" },
  { name: "Vert sapin", bg: "#1E5B4F", tile: "#F3E7D3" },
  { name: "Noir", bg: "#141416", tile: "#D9D9DE" },
  { name: "Orange", bg: "#E8772E", tile: "#FFF4E0" },
  { name: "Violet", bg: "#4B2A6B", tile: "#F2C6DE" },
];

let state = null;
let stateAt = 0;                    // performance.now() de la dernière réception
let busy = new Set();               // contrôles en cours de manipulation
let pollTimer = null;

// ---------------------------------------------------------------- réseau
async function api(method, path, body) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), 4000);
  try {
    const r = await fetch(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
      signal: ctrl.signal,
    });
    const data = await r.json().catch(() => null);
    return { status: r.status, data };
  } finally {
    clearTimeout(t);
  }
}

function setLink(kind, text) {
  const el = $("link");
  el.className = "link " + kind;
  el.querySelector("span").textContent = text;
  document.body.classList.toggle("offline", kind !== "ok");
}

async function poll() {
  clearTimeout(pollTimer);
  try {
    const { status, data } = await api("GET", "/api/state");
    if (data) receive(data);
    if (status === 200) setLink("ok", "Connectée");
    else setLink("ko", "Écran injoignable");
  } catch (e) {
    setLink("ko", "Enceinte injoignable");
  }
  if (!document.hidden) pollTimer = setTimeout(poll, POLL_MS);
}

const pendingSend = {};
let sendTimer = null;
let lastSend = 0;

function send(changes, immediate = false) {
  Object.assign(pendingSend, changes);
  receive({ ...state, ...changes }, true);     // affichage immédiat (optimiste)
  const wait = immediate ? 0 : Math.max(0, SEND_EVERY_MS - (performance.now() - lastSend));
  clearTimeout(sendTimer);
  sendTimer = setTimeout(flush, wait);
}

async function flush() {
  const body = { ...pendingSend };
  for (const k of Object.keys(pendingSend)) delete pendingSend[k];
  if (!Object.keys(body).length) return;
  lastSend = performance.now();
  try {
    const { status, data } = await api("POST", "/api/settings", body);
    if (data && !data.error) receive(data);
    if (status === 200) setLink("ok", "Connectée");
    else if (status === 202) setLink("ko", "Écran injoignable (réglage enregistré)");
  } catch (e) {
    setLink("ko", "Enceinte injoignable");
  }
}

// ---------------------------------------------------------------- affichage
function receive(s, local = false) {
  if (!s) return;
  state = s;
  if (!local) stateAt = performance.now();
  render();
}

function setRange(input, out, value, suffix) {
  if (!busy.has(input.id)) input.value = value;
  const v = Number(input.value);
  out.textContent = v + suffix;
  input.style.setProperty("--p", ((v - input.min) / (input.max - input.min)) * 100 + "%");
}

function render() {
  const s = state;
  for (const b of document.querySelectorAll(".modes button")) {
    b.setAttribute("aria-pressed", String(b.dataset.mode === s.mode));
  }
  $("mode-help").textContent = {
    clock: "L'écran affiche toujours l'heure.",
    music: "L'écran affiche le morceau en cours, ou « Aucune lecture ».",
    auto: `La musique dès qu'elle joue, l'heure ${s.auto_delay_s} s après l'arrêt.`,
  }[s.mode] || "";

  if (!busy.has("lyrics")) $("lyrics").checked = !!s.lyrics;
  setRange($("brightness"), $("brightness-val"), s.brightness, " %");
  setRange($("delay"), $("delay-val"), s.auto_delay_s, " s");
  if (!busy.has("tile")) $("tile").value = s.tile_color.toLowerCase();
  if (!busy.has("bg")) $("bg").value = s.bg_color.toLowerCase();
  for (const b of $("presets").children) {
    const p = PRESETS[b.dataset.i];
    const on = p.bg.toLowerCase() === s.bg_color.toLowerCase()
      && p.tile.toLowerCase() === s.tile_color.toLowerCase();
    b.setAttribute("aria-pressed", String(on));
  }
  renderNow();
}

function renderNow() {
  const s = state;
  const art = $("art");
  const img = $("cover");
  const p = s.player;
  const scene = s.scene;
  $("now-scene").textContent = scene ? "À l'écran : " + SCENES[scene] : "Écran éteint ou en démarrage";
  art.classList.toggle("clock", scene === "clock");
  if (scene === "clock" || !p) {
    $("now-title").textContent = scene === "idle" ? "Aucune lecture" : (s.time || "—");
    $("now-sub").textContent = p ? `${p.status === "playing" ? "En lecture" : "En pause"} : ${p.title}` : "Mode " + LABELS[s.mode];
    art.classList.remove("has-img");
    $("progress").hidden = true;
    return;
  }
  $("now-title").textContent = p.title;
  $("now-sub").textContent = p.artist + (p.status === "playing" ? "" : " · en pause");
  if (p.cover) {
    const src = "/api/cover?c=" + p.cover;
    if (img.getAttribute("src") !== src) img.src = src;
    art.classList.add("has-img");
  } else {
    art.classList.remove("has-img");
  }
  $("progress").hidden = !(p.duration_ms > 0);
}

function tick() {   // barre de progression extrapolée entre deux réceptions
  const p = state && state.player;
  if (p && p.duration_ms > 0) {
    let pos = p.position_ms;
    if (p.status === "playing") pos += performance.now() - stateAt;
    const pct = Math.min(100, (pos / p.duration_ms) * 100);
    $("progress").firstElementChild.style.width = pct + "%";
  }
  requestAnimationFrame(tick);
}

// ---------------------------------------------------------------- contrôles
function bind() {
  for (const b of document.querySelectorAll(".modes button")) {
    b.addEventListener("click", () => send({ mode: b.dataset.mode }, true));
  }
  $("lyrics").addEventListener("change", (e) => send({ lyrics: e.target.checked }, true));

  for (const [id, key] of [["brightness", "brightness"], ["delay", "auto_delay_s"]]) {
    const el = $(id);
    const start = () => busy.add(id);
    const end = () => { busy.delete(id); send({ [key]: Number(el.value) }, true); };
    el.addEventListener("pointerdown", start);
    el.addEventListener("touchstart", start, { passive: true });
    el.addEventListener("input", () => send({ [key]: Number(el.value) }));
    el.addEventListener("change", end);
  }

  for (const [id, key] of [["tile", "tile_color"], ["bg", "bg_color"]]) {
    const el = $(id);
    el.addEventListener("focus", () => busy.add(id));
    el.addEventListener("blur", () => busy.delete(id));
    el.addEventListener("input", () => send({ [key]: el.value.toUpperCase() }));
    el.addEventListener("change", () => { busy.delete(id); send({ [key]: el.value.toUpperCase() }, true); });
  }

  PRESETS.forEach((p, i) => {
    const b = document.createElement("button");
    b.dataset.i = i;
    b.title = p.name;
    b.setAttribute("aria-label", "Couleurs " + p.name);
    b.style.background = p.bg;
    b.style.setProperty("--tile", p.tile);
    b.addEventListener("click", () => send({ bg_color: p.bg, tile_color: p.tile }, true));
    $("presets").appendChild(b);
  });

  document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
}

function installHint() {
  const standalone = window.navigator.standalone
    || window.matchMedia("(display-mode: standalone)").matches;
  if (standalone) return;
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent);
  const el = $("install");
  el.textContent = ios
    ? "Pour l'installer comme une appli : touchez Partager, puis « Sur l'écran d'accueil »."
    : "Pour l'installer comme une appli : menu ⋮, puis « Ajouter à l'écran d'accueil ».";
  el.hidden = false;
}

// valeurs par défaut le temps de la première réponse
state = { mode: "auto", lyrics: true, brightness: 100, auto_delay_s: 10,
          tile_color: "#F3E7D3", bg_color: "#D8283A", scene: null, player: null, time: null };
bind();
render();
installHint();
poll();
requestAnimationFrame(tick);
if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
