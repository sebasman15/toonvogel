// Schermen, invoer en de spellus.
import { Art } from "./art.js";
import { MAX_HZ, MIN_HZ, Microphone, noteName, pitchToHeight } from "./pitch.js";
import { Calibration, GAME_DEFAULTS, LIMITS, VoiceHold, World, cleanSettings, gateDb, levelKey } from "./world.js";

const STORE = "toonvogel";
const SLIDERS = [
  ["spacing", "Afstand tussen balken", " px", 10],
  ["gap", "Opening in de balk", " px", 10],
  ["variation", "Hoogteverschil openingen", "%", 5],
  ["speed", "Snelheid", " px/s", 10],
  ["response", "Reactie van de vogel", "%", 5],
  ["sensitivity", "Microfoongevoeligheid", "%", 5],
];
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const setText = (element, text) => { if (element.textContent !== text) element.textContent = text; };

function load() {
  try { return cleanSettings(JSON.parse(localStorage.getItem(STORE))); } catch { return cleanSettings(null); }
}
function save() {
  try { localStorage.setItem(STORE, JSON.stringify(settings)); } catch { /* privémodus: niet bewaren */ }
}

const settings = load();
const mic = new Microphone();
const art = new Art($("#game"));
let state, stateTime, hold, world, calibration, newBest = false, clock = 0, mouth = 0, last = 0, wakeLock = null;

// --- schermen wisselen ---
function go(next) {
  state = next;
  stateTime = 0;
  hold = new VoiceHold();
  document.activeElement?.blur();
  document.body.dataset.state = next;
  art.resize(next === "settings");
  if (["intro", "menu", "settings"].includes(next)) world = new World(settings, art.width, { firstX: art.width * 0.45 });
  if (next === "menu") setText($(".best"), String(settings.best[levelKey(settings)] ?? 0));
  if (next === "settings") showSettings();
  keepAwake(next === "play");
}

function start() {
  if (!settings.calibrated) return calibrate(true);
  world = new World(settings, art.width);
  newBest = false;
  go("play");
}

function calibrate(thenPlay) {
  calibration = new Calibration(thenPlay);
  go("calibrate");
}

function afterCalibration() {
  settings.calibrated = true;
  save();
  calibration.thenPlay ? start() : go("settings");
}

function finish() {
  const key = levelKey(settings), best = settings.best[key] ?? 0;
  newBest = world.score > best;
  if (newBest) {
    settings.best[key] = world.score;
    save();
  }
  setText($("#score"), String(world.score));
  setText($("#record"), newBest ? "Nieuw record!" : `Record: ${best}`);
  go("over");
}

const actions = {
  start, calibrate: () => calibrate(false), skip: afterCalibration,
  menu: () => go("menu"), settings: () => go("settings"), resume: () => go("play"),
  reset() {
    Object.assign(settings, GAME_DEFAULTS);
    save();
    showSettings();
  },
};

// Zonder aanraking dimt een telefoon anders midden in het spel.
async function keepAwake(on) {
  try {
    if (on && !wakeLock) wakeLock = await navigator.wakeLock?.request("screen");
    if (!on && wakeLock) {
      const lock = wakeLock;
      wakeLock = null;
      await lock.release();
    }
  } catch { wakeLock = null; }
}

// --- instellingen ---
for (const [name, label, unit, step] of SLIDERS) {
  const row = document.createElement("label");
  const input = Object.assign(document.createElement("input"), {
    type: "range", id: name, min: LIMITS[name][0], max: LIMITS[name][1], step,
  });
  const value = document.createElement("output");
  row.className = "slider";
  row.append(label, value, input);
  $("#sliders").append(row);
  input.addEventListener("input", () => {
    settings[name] = Number(input.value);
    setText(value, input.value + unit);
  });
  input.addEventListener("change", save);
}

function showSettings() {
  for (const [name, , unit] of SLIDERS) {
    const input = document.getElementById(name);
    input.value = settings[name];
    setText(input.previousElementSibling, settings[name] + unit);
  }
  $("#sink").checked = settings.sink;
  setText($("#range"), `${noteName(settings.low)} tot ${noteName(settings.high)}`);
  listDevices();
}

async function listDevices() {
  const devices = await mic.devices();
  if (!devices.length) devices.push({ label: "Standaardmicrofoon", deviceId: "" });
  $("#device").replaceChildren(...devices.map((d, i) =>
    new Option(d.label || `Microfoon ${i + 1}`, d.deviceId, false, d.deviceId === mic.deviceId)));
}

$("#sink").addEventListener("change", (e) => { settings.sink = e.target.checked; save(); });
$("#device").addEventListener("change", async (e) => {
  settings.microphone = e.target.value;
  save();
  await mic.open(settings.microphone);
  listDevices();
});

// --- invoer ---
async function enableMic() {
  const button = $("#enable");
  button.disabled = true;
  const opened = await mic.open(settings.microphone);
  button.disabled = false;
  if (opened && state === "intro") go("menu");
}
$("#enable").addEventListener("click", enableMic);
$("#problem button").addEventListener("click", enableMic);
$("#pause").addEventListener("click", () => go("paused"));
for (const button of $$("[data-do]")) button.addEventListener("click", () => actions[button.dataset.do]());

addEventListener("pointerdown", () => mic.resume());
addEventListener("resize", () => { art.resize(state === "settings"); world.width = art.width; });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { if (state === "play") go("paused"); } else mic.resume();
});
addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    if (state === "play") go("paused");
    else if (state !== "intro") go("menu");
  } else if (event.key === " " && !event.repeat && !event.target.closest("button, input, select")) {
    if (state === "paused") go("play");
    else if (state === "menu" || state === "over") start();
  }
});

// --- spellus ---
function update(dt) {
  clock += dt;
  stateTime += dt;
  const { hz } = mic.read(gateDb(settings));
  mouth += ((hz ? 1 : 0) - mouth) * Math.min(1, dt * 18);
  const height = hz ? pitchToHeight(hz, settings.low, settings.high) : null;

  if (state === "play") {
    world.update(dt, height);
    if (world.dead) finish();
  } else if (state === "over") {
    world.update(dt, null);
    if (stateTime > 0.8 && hold.update(dt, !!hz)) start();
  } else if (state === "paused") {
    if (hold.update(dt, !!hz)) go("play");
  } else if (state === "calibrate") {
    const result = calibration.update(dt, hz);
    if (result) {
      settings.low = Math.max(MIN_HZ, result[0]);
      settings.high = Math.min(MAX_HZ, result[1]);
      afterCalibration();
    }
  } else {
    // Voorbeeldvlucht: zing je, dan bestuur je; anders vliegt hij zelf.
    world.update(dt, height ?? world.demoHeight(), false);
    if (state === "menu" && hold.update(dt, !!hz)) start();
  }
}

function drawInterface() {
  const { hz, level } = mic.reading;
  for (const button of $$(".hold")) button.style.setProperty("--hold", Math.min(1, hold.progress).toFixed(3));
  const problem = $("#problem");
  problem.hidden = !mic.problem;
  setText(problem.firstElementChild, mic.problem);

  if (state === "settings" || state === "calibrate") {
    const gate = gateDb(settings), place = (db) => `${Math.min(100, Math.max(0, ((db + 80) / 75) * 100))}%`;
    for (const meter of $$(".meter")) {
      meter.children[0].style.width = place(level);
      meter.children[1].style.left = place(gate);
    }
    const heard = hz ? "Toon herkend" : level >= gate ? "Geluid, maar geen duidelijke toon" : "Stil (onder de rode drempel)";
    for (const element of $$(".heard")) setText(element, heard);
  }
  if (state === "calibrate") {
    setText($("#cal-step"), `Stem kalibreren, stap ${calibration.step + 1} van 2`);
    setText($("#cal-title"), `Zing je ${calibration.step ? "hoogste" : "laagste"} prettige toon`);
    setText($("#cal-note"), hz ? `${noteName(hz)}  ${Math.round(hz)} Hz` : "...");
    $("#cal-bar").style.width = `${calibration.progress * 100}%`;
    setText($("#cal-hint"), calibration.message || (calibration.armed ? "Houd de toon aan tot de balk vol is." : "Wees even stil..."));
  }
}

function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  if (dt > 0) update(dt);
  art.draw(world, {
    clock, mouth, reading: mic.reading, low: settings.low, high: settings.high,
    ruler: state !== "calibrate" && state !== "intro", score: state === "play" || state === "paused",
  });
  drawInterface();
  requestAnimationFrame(frame);
}

go("intro");
requestAnimationFrame((now) => { last = now; frame(now); });
