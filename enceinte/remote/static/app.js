// Télécommande de l'enceinte : aucune dépendance, aucune ressource externe.
"use strict";

const $ = (id) => document.getElementById(id);
const POLL_MS = 2000;
const SEND_EVERY_MS = 150;          // curseurs : au plus un envoi toutes les 150 ms

const LABELS = { clock: "Heure", music: "Musique", auto: "Auto", video: "Vidéo" };
const SCENES = { clock: "Heure", music: "Musique", idle: "Aucune lecture", video: "Vidéo" };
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
let videos = [];                    // vidéos de l'enceinte (GET /api/videos)
let videosAt = 0;
let uploading = false;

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

const LOCAL = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);

function setLink(kind, text) {
  const el = $("link");
  el.className = "link " + kind;
  el.querySelector("span").textContent = text;
  document.body.classList.toggle("offline", kind !== "ok");
  // que faire ? (la page s'ouvre depuis le cache du navigateur même enceinte arrêtée)
  const unreachable = text === "Enceinte injoignable" && !updating;
  $("offline-help").hidden = !unreachable;
  if (unreachable) {
    $("offline-title").textContent = LOCAL ? "La simulation n'est pas lancée" : "L'enceinte ne répond pas";
    $("offline-text").textContent = LOCAL
      ? "Double-cliquez sur l'icône « Enceinte (simulation) » du Bureau et gardez sa fenêtre ouverte. "
        + "Cette page se reconnecte toute seule en quelques secondes."
      : "Vérifiez que l'enceinte est branchée et allumée, et que ce téléphone ou ce PC est sur le même Wi-Fi "
        + "qu'elle (pas en 4G/5G). Cette page se reconnecte toute seule.";
  }
}

async function poll() {
  clearTimeout(pollTimer);
  try {
    const { status, data } = await api("GET", "/api/state");
    if (data) receive(data);
    if (status === 200) setLink("ok", "Connectée");
    else setLink("ko", "Écran injoignable");
    // liste des vidéos : souvent pendant une conversion, sinon de temps en temps
    const converting = videos.some((v) => v.status === "queued" || v.status === "converting");
    if (converting || performance.now() - videosAt > 15000) await loadVideos();
    if (updating || performance.now() - versionAt > 60000) await checkVersion();
  } catch (e) {
    setLink("ko", "Enceinte injoignable");
  }
  if (!document.hidden) pollTimer = setTimeout(poll, POLL_MS);
  else pollTimer = null;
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

async function loadVideos() {
  try {
    const { status, data } = await api("GET", "/api/videos");
    if (status === 200 && data) {
      videos = data.videos;
      videosAt = performance.now();
      renderVideos();
    }
  } catch (e) { /* réessayé au prochain tour */ }
}

// envoi d'une ou plusieurs vidéos, l'une après l'autre
const uploadQueue = [];
function enqueueUploads(files) {
  for (const f of files) {
    if (f.type.startsWith("video/") || /\.(mov|mp4|m4v|webm|mkv|avi|gif)$/i.test(f.name)) uploadQueue.push(f);
  }
  if (!uploading && uploadQueue.length) upload(uploadQueue.shift());
}

function upload(file) {
  // XMLHttpRequest plutôt que fetch : donne la progression de l'envoi
  uploading = true;
  $("upload").hidden = false;
  $("upload-name").textContent = "Envoi de « " + file.name + " »";
  const bar = $("upload").querySelector(".progress span");
  const show = (pct) => { bar.style.width = pct + "%"; $("upload-val").textContent = pct + " %"; };
  show(0);
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/videos?name=" + encodeURIComponent(file.name));
  xhr.setRequestHeader("Content-Type", "application/octet-stream");
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) show(Math.floor((e.loaded / e.total) * 100)); };
  const done = (msg) => {
    uploading = false;
    $("video-file").value = "";
    if (msg) {
      $("upload-name").textContent = msg;
      $("upload-val").textContent = "";
      setTimeout(() => { if (!uploading) $("upload").hidden = true; }, 5000);
    } else {
      $("upload").hidden = true;
    }
    loadVideos();
    if (uploadQueue.length) upload(uploadQueue.shift());
  };
  xhr.onload = () => {
    let err = null;
    if (xhr.status !== 201) {
      try { err = JSON.parse(xhr.responseText).error; } catch (e) { /* */ }
      err = "Échec de l'envoi : " + (err || "erreur " + xhr.status);
    }
    done(err);
  };
  xhr.onerror = () => done("Échec de l'envoi : enceinte injoignable");
  xhr.send(file);
}

async function removeVideo(v) {
  if (!confirm("Supprimer la vidéo « " + v.name + " » ?")) return;
  await api("DELETE", "/api/videos/" + v.id).catch(() => null);
  await loadVideos();
  poll();
}

// ---------------------------------------------------------------- mise à jour
let version = null;          // version de la page affichée
let versionAt = 0;
let updating = false;
let updTimer = null;

function showUpdateProgress(pct, text, failed) {
  $("update-progress").hidden = false;
  $("update-progress").querySelector(".progress span").style.width = pct + "%";
  $("update-progress").querySelector(".progress").setAttribute("aria-valuenow", String(pct));
  $("update-pct").textContent = pct + " %";
  $("update-text").textContent = text;
  $("update-card").classList.toggle("failed", !!failed);
}

let startedAt = null;         // heure de lancement de la simulation (détecte un redémarrage)
let restarting = false;       // la simulation a été vue arrêtée pendant la mise à jour
let restartSince = 0;

function updateFailed(text) {
  updating = false;
  restarting = false;
  showUpdateProgress(0, text, true);
  $("update-btn").hidden = false;
  $("update-btn").disabled = false;
  $("update-btn").textContent = "Réessayer";
  $("update-card").hidden = false;
}

async function checkVersion() {
  versionAt = performance.now();
  try {
    const { status, data } = await api("GET", "/api/version");
    if (status !== 200 || !data) return;
    if (version === null) version = data.current;
    if (startedAt === null) startedAt = data.started;
    if (data.current) {   // numéro de version en bas de la page (pour vérifier la mise à jour)
      $("version").hidden = false;
      $("version").textContent = "Version " + data.current
        + (data.latest ? (data.available ? " · nouvelle version " + data.latest + " disponible" : " · à jour") : "");
    }
    if (data.current && data.current !== version) { location.reload(); return; }   // nouvelle version installée
    if (updating && data.started && data.started !== startedAt) restarting = true;   // relancée
    const p = data.progress;
    if (p) {
      if (p.error) { updateFailed(p.text + " Réessayez plus tard."); return; }
      updating = true;
      showUpdateProgress(p.pct || 0, p.text, false);
      $("update-btn").hidden = true;
    } else if (updating && restarting) {
      // revenue, mais toujours sur la même version : l'installation n'a pas abouti
      const why = data.last && !data.last.ok && data.last.error ? " (" + data.last.error + ")" : "";
      updateFailed("La nouvelle version n'a pas pu s'installer" + why + ". Réessayez.");
      return;
    }
    if (!updating && !$("update-card").classList.contains("failed")) {
      $("update-progress").hidden = true;
      $("update-btn").hidden = false;
      $("update-btn").textContent = "Mettre à jour maintenant";
      $("update-text").textContent = "L'écran se ferme et se rouvre tout seul, en une minute environ.";
    }
    $("update-card").hidden = !((data.available && data.supported) || updating
                                 || $("update-card").classList.contains("failed"));
  } catch (e) {
    if (!updating) return;
    if (!restarting) { restarting = true; restartSince = performance.now(); }
    if (performance.now() - restartSince > 120000) {   // 2 min sans réponse : on arrête d'attendre
      updateFailed("La simulation ne s'est pas rouverte. Relancez l'icône « Enceinte (simulation) ».");
      return;
    }
    showUpdateProgress(100, "Redémarrage… la page se recharge toute seule.", false);
  }
}

async function updateNow() {
  updating = true;
  restarting = false;
  $("update-card").classList.remove("failed");
  $("update-btn").hidden = true;
  showUpdateProgress(0, "Préparation…", false);
  try { await api("POST", "/api/update"); } catch (e) { /* la simulation redémarre */ }
  clearInterval(updTimer);   // suivi rapproché tant que dure la mise à jour
  updTimer = setInterval(() => { if (updating) checkVersion(); else clearInterval(updTimer); }, 500);
}

// ---------------------------------------------------------------- Spotify
let spotify = null;
async function loadSpotify() {
  try {
    const { status, data } = await api("GET", "/api/spotify");
    if (status === 200 && data) { spotify = data; renderSpotify(); }
  } catch (e) { /* réessayé plus tard */ }
}

function spMessage(text, kind) {
  const el = $("sp-msg");
  el.hidden = !text;
  el.textContent = text || "";
  el.className = "sp-msg " + (kind || "");
}

function renderSpotify() {
  const s = spotify;
  if (!s) return;
  $("sp-badge").hidden = !s.linked;
  $("sp-linked").hidden = !s.linked;
  $("sp-setup").hidden = s.linked || !s.local;
  $("sp-remote").hidden = s.linked || s.local;
  $("sp-user").textContent = s.user || "compte Spotify";
  $("sp-redirect").textContent = s.redirect_uri;
  if (!busy.has("sp-client") && s.client_id && !$("sp-client").value) $("sp-client").value = s.client_id;
}

async function linkSpotify() {
  const cid = $("sp-client").value.trim();
  if (!/^[0-9a-fA-F]{32}$/.test(cid)) {
    spMessage("Le Client ID fait 32 caractères (chiffres et lettres de a à f). Copiez-le depuis la page de l'appli Spotify.", "err");
    return;
  }
  $("sp-link").disabled = true;
  try {
    const { status, data } = await api("POST", "/api/spotify", { client_id: cid });
    if (status !== 200) { spMessage((data && data.error) || "Erreur " + status, "err"); return; }
    location.href = "/spotify/login";   // page de Spotify : « Accepter », puis retour ici
  } catch (e) {
    spMessage("Enceinte injoignable.", "err");
  } finally {
    $("sp-link").disabled = false;
  }
}

function spotifyReturn() {   // retour de la page Spotify : /?spotify=ok ou message d'erreur
  const q = new URLSearchParams(location.search);
  const r = q.get("spotify");
  if (r === null) return;
  if (r === "ok") spMessage("Compte Spotify lié" + (q.get("user") ? " : " + q.get("user") : "") + ". Lancez une musique sur Spotify.", "ok");
  else spMessage(r, "err");
  history.replaceState(null, "", "/");
  $("spotify-card").scrollIntoView({ block: "nearest" });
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
  const rest = s.auto_idle === "video" && readyVideo(s.video) ? "la vidéo" : "l'heure";
  $("delay-label").textContent = `Mode Auto : retour à ${rest} après`;
  $("mode-help").textContent = {
    clock: "L'écran affiche toujours l'heure.",
    music: "L'écran affiche le morceau en cours, ou « Aucune lecture ».",
    auto: `La musique dès qu'elle joue, ${rest} ${s.auto_delay_s} s après l'arrêt.`,
    video: readyVideo(s.video) ? "L'écran affiche la vidéo choisie, en boucle."
      : "Ajoutez d'abord une vidéo (plus bas) : en attendant, l'écran affiche l'heure.",
  }[s.mode] || "";

  if (!busy.has("lyrics")) $("lyrics").checked = !!s.lyrics;
  setRange($("brightness"), $("brightness-val"), s.brightness, " %");
  setRange($("delay"), $("delay-val"), s.auto_delay_s, " s");
  if (!busy.has("tile")) $("tile").value = s.tile_color.toLowerCase();
  if (!busy.has("bg")) $("bg").value = s.bg_color.toLowerCase();
  setRange($("video-pos"), $("pos-val"), s.video_pos, "");
  renderCrop();
  if (!busy.has("auto-idle")) $("auto-idle").checked = s.auto_idle === "video";
  $("video-clock").checked = s.video_clock !== false;
  $("clock-hhmm").checked = s.clock_style !== "hour";
  $("clock-24h").checked = !!s.clock_24h;
  renderVideos();
  renderPresets();
  renderNow();
}

// ---------------------------------------------------------------- couleurs gardées
const same = (a, b) => a.tile.toUpperCase() === b.tile.toUpperCase() && a.bg.toUpperCase() === b.bg.toUpperCase();
let presetsKey = "";

function presetButton(p, label) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "preset";
  b.title = label;
  b.setAttribute("aria-label", "Couleurs " + label);
  b.style.background = p.bg;
  b.style.setProperty("--tile", p.tile);
  b.dataset.tile = p.tile;
  b.dataset.bg = p.bg;
  b.addEventListener("click", () => send({ bg_color: p.bg, tile_color: p.tile }, true));
  return b;
}

function renderPresets() {
  const s = state;
  const saved = Array.isArray(s.saved_colors) ? s.saved_colors : [];
  const current = { tile: s.tile_color, bg: s.bg_color };
  const known = PRESETS.some((p) => same(p, current)) || saved.some((p) => same(p, current));
  const key = JSON.stringify([saved, known]);
  const box = $("presets");
  if (key !== presetsKey) {   // reconstruit seulement si la liste change
    presetsKey = key;
    box.textContent = "";
    for (const p of PRESETS) box.appendChild(presetButton(p, p.name));
    saved.forEach((p, i) => {
      const wrap = document.createElement("div");
      wrap.className = "preset-saved";
      wrap.appendChild(presetButton(p, "gardées " + (i + 1)));
      const del = document.createElement("button");
      del.type = "button";
      del.className = "pdel";
      del.title = "Oublier ces couleurs";
      del.setAttribute("aria-label", "Oublier ces couleurs");
      del.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7L7 17"/></svg>';
      del.addEventListener("click", () => send({ saved_colors: saved.filter((_, j) => j !== i) }, true));
      wrap.appendChild(del);
      box.appendChild(wrap);
    });
    if (!known) {   // couleurs personnalisées : bouton pour les garder
      const add = document.createElement("button");
      add.type = "button";
      add.className = "preset-add";
      add.title = "Garder ces couleurs pour la prochaine fois";
      add.setAttribute("aria-label", "Garder ces couleurs pour la prochaine fois");
      add.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg><span>Garder</span>';
      add.addEventListener("click", () => send({ saved_colors: [...saved, current] }, true));
      box.appendChild(add);
    }
  }
  for (const b of box.querySelectorAll(".preset")) {
    b.setAttribute("aria-pressed", String(same({ tile: b.dataset.tile, bg: b.dataset.bg }, current)));
  }
}

function renderNow() {
  const s = state;
  const art = $("art");
  const img = $("cover");
  const p = s.player;
  const scene = s.scene;
  const via = p && p.source === "spotify" && (scene === "music" || scene === "idle") ? " · Spotify" : "";
  $("now-scene").textContent = scene ? "À l'écran : " + SCENES[scene] + via : "Écran éteint ou en démarrage";
  art.classList.toggle("clock", scene === "clock");
  art.classList.toggle("video", scene === "video");
  if (scene === "video") {
    const v = readyVideo(s.video);
    $("now-title").textContent = v ? v.name : "Vidéo";
    $("now-sub").textContent = p ? `${p.status === "playing" ? "En lecture" : "En pause"} : ${p.title}` : "En boucle";
    if (v && v.thumb) {
      if (img.getAttribute("src") !== v.thumb) img.src = v.thumb;
      img.style.objectPosition = `${s.video_pos}% ${s.video_pos}%`;
      art.classList.add("has-img");
    } else {
      art.classList.remove("has-img");
    }
    $("progress").hidden = true;
    return;
  }
  img.style.objectPosition = "";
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

function readyVideo(id) {
  return videos.find((v) => v.id === id && v.status === "ready") || null;
}

// ---------------------------------------------------------------- cadrage
const SCREEN_ASPECT = 600 / 1024;   // écran en hauteur
let cropAxis = null;                // "x" (vidéo plus large que l'écran), "y" (plus haute) ou null

function posLabel(v, axis) {
  const [a, b] = axis === "x" ? ["gauche", "droite"] : ["haut", "bas"];
  if (!axis) return "plein écran";
  if (v <= 5) return a;
  if (v >= 95) return b;
  if (v >= 45 && v <= 55) return "centre";
  return v + " %";
}

function renderCrop() {
  const v = readyVideo(state.video);
  const img = $("crop-img");
  const box = $("crop");
  if (!v || !v.thumb) { box.hidden = true; cropAxis = null; }
  else {
    box.hidden = false;
    if (img.getAttribute("src") !== v.thumb) {
      img.onload = renderCrop;
      img.src = v.thumb;
    }
    const iw = img.naturalWidth, ih = img.naturalHeight;
    if (iw && ih) {
      const a = iw / ih;
      const pos = Number($("video-pos").value);
      const win = $("crop-win").style;
      if (a > SCREEN_ASPECT * 1.01) {          // trop large : le cadre glisse de gauche à droite
        cropAxis = "x";
        const w = SCREEN_ASPECT / a * 100;
        Object.assign(win, { width: w + "%", height: "100%", top: "0", left: (100 - w) * pos / 100 + "%" });
      } else if (a < SCREEN_ASPECT / 1.01) {   // trop haute : de haut en bas
        cropAxis = "y";
        const h = a / SCREEN_ASPECT * 100;
        Object.assign(win, { width: "100%", height: h + "%", left: "0", top: (100 - h) * pos / 100 + "%" });
      } else {                                 // déjà au format de l'écran
        cropAxis = null;
        Object.assign(win, { width: "100%", height: "100%", left: "0", top: "0" });
      }
    }
  }
  box.classList.toggle("fixed", !cropAxis);
  $("video-pos").disabled = !cropAxis;
  $("pos-val").textContent = posLabel(Number($("video-pos").value), cropAxis);
  $("crop-help").textContent = !v ? "" : cropAxis
    ? "Faites glisser le cadre clair (ou le curseur) : c'est la partie affichée par l'écran."
    : "Cette vidéo a déjà le format de l'écran : elle est affichée en entier.";
}

function bindCrop() {
  const frame = $("crop-frame");
  let dragging = false;
  const posFromPointer = (e) => {
    const r = frame.getBoundingClientRect();
    const win = $("crop-win").getBoundingClientRect();
    let f;
    if (cropAxis === "x") f = (e.clientX - r.left - win.width / 2) / Math.max(1, r.width - win.width);
    else f = (e.clientY - r.top - win.height / 2) / Math.max(1, r.height - win.height);
    return Math.round(Math.max(0, Math.min(1, f)) * 100);
  };
  const move = (e) => {
    const p = posFromPointer(e);
    $("video-pos").value = p;
    receive({ ...state, video_pos: p }, true);   // aperçu immédiat
  };
  frame.addEventListener("pointerdown", (e) => {
    if (!cropAxis) return;
    dragging = true;
    busy.add("video-pos");
    frame.classList.add("dragging");
    frame.setPointerCapture(e.pointerId);
    move(e);
  });
  frame.addEventListener("pointermove", (e) => { if (dragging) move(e); });
  const end = () => {
    if (!dragging) return;
    dragging = false;
    frame.classList.remove("dragging");
    busy.delete("video-pos");
    send({ video_pos: Number($("video-pos").value) }, true);   // l'écran change au lâcher
  };
  frame.addEventListener("pointerup", end);
  frame.addEventListener("pointercancel", end);
}

function renderVideos() {
  const list = $("video-list");
  const s = state;
  $("videos-empty").hidden = videos.length > 0 || uploading;
  $("video-settings").hidden = !videos.some((v) => v.status === "ready");
  const keep = new Set();
  for (const v of videos) {
    keep.add(v.id);
    let el = list.querySelector(`[data-id="${v.id}"]`);
    if (!el) {
      el = document.createElement("div");
      el.dataset.id = v.id;
      el.className = "vwrap";
      el.innerHTML = '<button class="vtile" aria-pressed="false"><img alt="" hidden>'
        + '<span class="vstate"></span><span class="vname"></span></button>'
        + '<button class="vdel" aria-label="Supprimer"><svg viewBox="0 0 24 24" aria-hidden="true">'
        + '<path d="M6 6l12 12M18 6L6 18"/></svg></button>';
      el.querySelector(".vtile").addEventListener("click", () => {
        const cur = videos.find((x) => x.id === v.id);
        if (cur && cur.status === "ready") send({ video: v.id, mode: "video" }, true);
      });
      el.querySelector(".vdel").addEventListener("click", () => {
        removeVideo(videos.find((x) => x.id === v.id) || v);
      });
      list.appendChild(el);
    }
    const tile = el.querySelector(".vtile");
    const img = tile.querySelector("img");
    const st = tile.querySelector(".vstate");
    tile.querySelector(".vname").textContent = v.name;
    tile.setAttribute("aria-label", v.name);
    tile.setAttribute("aria-pressed", String(v.id === s.video && v.status === "ready"));
    tile.classList.toggle("err", v.status === "error");
    if (v.thumb) {
      if (img.getAttribute("src") !== v.thumb) img.src = v.thumb;
      img.hidden = false;
      const vp = v.id === s.video ? s.video_pos : 50;   // même cadrage que l'écran
      img.style.objectPosition = `${vp}% ${vp}%`;
    } else {
      img.hidden = true;
    }
    if (v.status === "queued") st.innerHTML = "En attente…";
    else if (v.status === "converting") st.innerHTML = `<b>${v.progress || 0} %</b>Conversion`;
    else if (v.status === "error") st.textContent = "Échec : " + (v.error || "illisible");
    else st.textContent = "";
    st.hidden = v.status === "ready";
  }
  for (const el of [...list.children]) if (!keep.has(el.dataset.id)) el.remove();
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
  $("clock-hhmm").addEventListener("change", (e) => send({ clock_style: e.target.checked ? "hhmm" : "hour" }, true));
  $("clock-24h").addEventListener("change", (e) => send({ clock_24h: e.target.checked }, true));
  $("video-clock").addEventListener("change", (e) => send({ video_clock: e.target.checked }, true));
  $("auto-idle").addEventListener("change", (e) => send({ auto_idle: e.target.checked ? "video" : "clock" }, true));
  $("video-file").addEventListener("change", (e) => {
    enqueueUploads([...(e.target.files || [])]);
  });
  $("update-btn").addEventListener("click", updateNow);
  bindCrop();
  $("sp-link").addEventListener("click", linkSpotify);
  $("sp-client").addEventListener("keydown", (e) => { if (e.key === "Enter") linkSpotify(); });
  $("sp-client").addEventListener("focus", () => busy.add("sp-client"));
  $("sp-client").addEventListener("blur", () => busy.delete("sp-client"));
  $("sp-unlink").addEventListener("click", async () => {
    if (!confirm("Délier le compte Spotify ?")) return;
    const { data } = await api("POST", "/api/spotify/unlink").catch(() => ({}));
    if (data) { spotify = data; renderSpotify(); spMessage("Compte délié.", ""); }
  });
  $("sp-copy").addEventListener("click", async () => {
    const text = $("sp-redirect").textContent;
    try { await navigator.clipboard.writeText(text); }
    catch (e) {   // navigateur sans presse-papiers : sélection du texte
      const r = document.createRange(); r.selectNodeContents($("sp-redirect"));
      const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
      document.execCommand && document.execCommand("copy");
    }
    $("sp-copy").textContent = "Copié";
    setTimeout(() => { $("sp-copy").textContent = "Copier"; }, 1500);
  });

  // ordinateur : glisser-déposer des vidéos n'importe où sur la page
  let dragDepth = 0;
  const hasFiles = (e) => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
  document.addEventListener("dragenter", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    if (dragDepth++ === 0) {
      document.body.classList.add("dragging");
      $("videos-card").scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  });
  document.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
  document.addEventListener("dragleave", () => {
    if (dragDepth > 0 && --dragDepth === 0) document.body.classList.remove("dragging");
  });
  document.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    document.body.classList.remove("dragging");
    enqueueUploads([...e.dataTransfer.files]);
  });

  for (const [id, key] of [["brightness", "brightness"], ["delay", "auto_delay_s"]]) {
    const el = $(id);
    const start = () => busy.add(id);
    const end = () => { busy.delete(id); send({ [key]: Number(el.value) }, true); };
    el.addEventListener("pointerdown", start);
    el.addEventListener("touchstart", start, { passive: true });
    el.addEventListener("input", () => send({ [key]: Number(el.value) }));
    el.addEventListener("change", end);
  }

  // cadrage : aperçu immédiat sur la vignette, envoi au lâcher (l'écran relance
  // la lecture à chaque changement)
  const pos = $("video-pos");
  pos.addEventListener("pointerdown", () => busy.add("video-pos"));
  pos.addEventListener("touchstart", () => busy.add("video-pos"), { passive: true });
  pos.addEventListener("input", () => receive({ ...state, video_pos: Number(pos.value) }, true));
  pos.addEventListener("change", () => { busy.delete("video-pos"); send({ video_pos: Number(pos.value) }, true); });

  for (const [id, key] of [["tile", "tile_color"], ["bg", "bg_color"]]) {
    const el = $(id);
    el.addEventListener("focus", () => busy.add(id));
    el.addEventListener("blur", () => busy.delete(id));
    el.addEventListener("input", () => send({ [key]: el.value.toUpperCase() }));
    el.addEventListener("change", () => { busy.delete(id); send({ [key]: el.value.toUpperCase() }, true); });
  }


  document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
}

function installHint() {
  const standalone = window.navigator.standalone
    || window.matchMedia("(display-mode: standalone)").matches;
  if (standalone) return;
  const ua = navigator.userAgent;
  const el = $("install");
  if (/iPhone|iPad|iPod/.test(ua)) {
    el.textContent = "Pour l'installer comme une appli : touchez Partager, puis « Sur l'écran d'accueil ».";
  } else if (/Android/.test(ua)) {
    el.textContent = "Pour l'installer comme une appli : menu ⋮, puis « Ajouter à l'écran d'accueil ».";
  } else if (/Edg\//.test(ua)) {
    el.textContent = "Astuce : menu … › Applications › « Installer ce site en tant qu'application » "
      + "pour l'ouvrir dans sa propre fenêtre, et Ctrl+D pour l'ajouter aux favoris.";
  } else {
    el.textContent = "Astuce : Ctrl+D pour l'ajouter aux favoris.";
  }
  el.hidden = false;
}

// valeurs par défaut le temps de la première réponse
state = { mode: "auto", lyrics: true, brightness: 100, auto_delay_s: 10,
          tile_color: "#F3E7D3", bg_color: "#D8283A", video: null, video_pos: 50, auto_idle: "clock", video_clock: true, clock_style: "hhmm", clock_24h: false, saved_colors: [],
          scene: null, player: null, time: null };
bind();
render();
installHint();
loadVideos();
loadSpotify();
spotifyReturn();
checkVersion();
poll();
requestAnimationFrame(tick);
if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
