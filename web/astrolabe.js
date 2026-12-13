"use strict";
/* Astrolabe Protocol — in-browser miniature.
   Exact alt/az trig vs a precomputed latitude plate (bilinear grid of unit
   vectors, 5-degree step), mirroring CONTRACT.md rules in miniature.
   Cost constants are invented; repository bench numbers are authoritative. */

const DEG = Math.PI / 180;
const COST = { digital: 10, lookup: 1, swap: 40 };
const LAZY_THRESHOLD_DEG = 15;
const PLATE_STEP = 5;

/* --- exact spherical astronomy -------------------------------------------
   Unit vector in (east, north, up) for hour angle H, declination d,
   latitude phi. Azimuth from north, eastward, [0,360). */
function exactVector(latDeg, hourAngleDeg, decDeg) {
  const phi = latDeg * DEG, H = hourAngleDeg * DEG, d = decDeg * DEG;
  return {
    east: -Math.cos(d) * Math.sin(H),
    north: Math.sin(d) * Math.cos(phi) - Math.cos(d) * Math.sin(phi) * Math.cos(H),
    up: Math.sin(d) * Math.sin(phi) + Math.cos(d) * Math.cos(phi) * Math.cos(H),
  };
}
function vectorToAltAz(v) {
  const alt = Math.asin(Math.max(-1, Math.min(1, v.up))) / DEG;
  let az = Math.atan2(v.east, v.north) / DEG;
  if (az < 0) az += 360;
  return { alt, az };
}
function exactAltAz(lat, ha, dec) { return vectorToAltAz(exactVector(lat, ha, dec)); }

/* --- the plate: precomputed grid, bilinear lookup ------------------------ */
function buildPlate(latDeg) {
  const nodes = [];
  for (let ha = -180; ha <= 180; ha += PLATE_STEP) {
    const row = [];
    for (let dec = -75; dec <= 75; dec += PLATE_STEP) row.push(exactVector(latDeg, ha, dec));
    nodes.push(row);
  }
  return { latDeg, nodes, nodeCount: nodes.length * nodes[0].length };
}
function plateLookup(plate, haDeg, decDeg) {
  const ha = Math.max(-180, Math.min(180, haDeg));
  const dec = Math.max(-75, Math.min(75, decDeg));
  const fx = (ha + 180) / PLATE_STEP, fy = (dec + 75) / PLATE_STEP;
  const x0 = Math.min(Math.floor(fx), plate.nodes.length - 2);
  const y0 = Math.min(Math.floor(fy), plate.nodes[0].length - 2);
  const tx = fx - x0, ty = fy - y0;
  const mix = (a, b, t) => a + (b - a) * t;
  const v = {};
  for (const k of ["east", "north", "up"]) {
    v[k] = mix(
      mix(plate.nodes[x0][y0][k], plate.nodes[x0 + 1][y0][k], tx),
      mix(plate.nodes[x0][y0 + 1][k], plate.nodes[x0 + 1][y0 + 1][k], tx), ty);
  }
  const n = Math.hypot(v.east, v.north, v.up) || 1;
  return vectorToAltAz({ east: v.east / n, north: v.north / n, up: v.up / n });
}

/* --- state --------------------------------------------------------------- */
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const state = {
  policy: "astrolabe",
  trueLat: 40,
  plate: null,            // plate currently in the instrument
  builtPlates: new Map(), // lat -> plate (build charged once per latitude)
  hourAngle: -30,
  declination: 20,
  queries: 0, totalTicks: 0, swaps: 0, builds: 0,
  errSum: 0, errMax: 0,
  swapAnim: 1,            // 0..1 plate-swap animation progress
  rotating: false,
};
const $ = (id) => document.getElementById(id);
const canvas = $("astrolabe"), ctx = canvas.getContext("2d");

function ensurePlate(latDeg) {
  if (!state.builtPlates.has(latDeg)) {
    const plate = buildPlate(latDeg);
    state.builtPlates.set(latDeg, plate);
    state.builds += 1;
    state.totalTicks += plate.nodeCount / 100; // build cost, once per plate
  }
  return state.builtPlates.get(latDeg);
}

/* Decide which plate (if any) serves a query under the current policy.
   Returns ticks charged for swapping/building on this query. */
function servePlate() {
  if (state.policy === "digital") return 0;
  const want = state.trueLat;
  if (!state.plate) { state.plate = ensurePlate(want); return 0; }
  if (state.plate.latDeg === want) return 0;
  if (state.policy === "lazy" && Math.abs(want - state.plate.latDeg) < LAZY_THRESHOLD_DEG) {
    return 0; // read the wrong plate, pay in accuracy
  }
  state.plate = ensurePlate(want);
  state.swaps += 1;
  state.swapAnim = reducedMotion ? 1 : 0;
  return COST.swap;
}

function takeReading(ha, dec) {
  const swapTicks = servePlate();
  let ticks, result;
  if (state.policy === "digital") {
    ticks = COST.digital;
    result = exactAltAz(state.trueLat, ha, dec);
  } else {
    ticks = COST.lookup + swapTicks;
    result = plateLookup(state.plate, ha, dec);
  }
  const truth = exactAltAz(state.trueLat, ha, dec);
  const err = Math.abs(result.alt - truth.alt);
  state.queries += 1;
  state.totalTicks += ticks;
  state.errSum += err;
  state.errMax = Math.max(state.errMax, err);
  return { result, truth, err, ticks };
}

/* Deterministic pseudo-random trace so 100-reading runs are comparable. */
let seed = 42;
function rand() { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; }

/* --- drawing ------------------------------------------------------------- */
const STARS = [ // [name, hour-angle offset deg, declination deg]
  ["Vega", 0, 39], ["Altair", 35, 9], ["Deneb", -25, 45], ["Arcturus", 120, 19],
  ["Capella", -140, 46], ["Aldebaran", -95, 17], ["Regulus", 95, 12],
  ["Spica", 80, -11], ["Antares", 55, -26], ["Fomalhaut", -60, -30],
  ["Polaris", 10, 75], ["Sirius", -110, -17],
];
function draw() {
  const W = canvas.width, cx = W / 2, cy = W / 2, R = W / 2 - 14;
  ctx.clearRect(0, 0, W, W);
  // mater (outer rim) + degree ticks
  ctx.beginPath(); ctx.arc(cx, cy, R, 0, 2 * Math.PI);
  ctx.fillStyle = "#241a0f"; ctx.fill();
  ctx.lineWidth = 3; ctx.strokeStyle = "#c9a24b"; ctx.stroke();
  ctx.lineWidth = 1; ctx.strokeStyle = "#8a6f30";
  for (let a = 0; a < 360; a += 5) {
    const r1 = R - (a % 30 === 0 ? 14 : 7), t = a * DEG;
    ctx.beginPath();
    ctx.moveTo(cx + r1 * Math.sin(t), cy - r1 * Math.cos(t));
    ctx.lineTo(cx + R * Math.sin(t), cy - R * Math.cos(t));
    ctx.stroke();
  }
  ctx.fillStyle = "#c4b28a"; ctx.font = "13px Georgia, serif"; ctx.textAlign = "center";
  ctx.fillText("N", cx, cy - R + 26); ctx.fillText("S", cx, cy + R - 16);
  ctx.fillText("E", cx + R - 20, cy + 4); ctx.fillText("W", cx - R + 20, cy + 4);

  // plate layer (almucantars), scaled/faded during a swap
  const plateLat = state.plate ? state.plate.latDeg : state.trueLat;
  const s = 0.82 + 0.18 * state.swapAnim;
  ctx.save();
  ctx.globalAlpha = 0.25 + 0.75 * state.swapAnim;
  ctx.translate(cx, cy); ctx.scale(s, s); ctx.translate(-cx, -cy);
  ctx.beginPath(); ctx.arc(cx, cy, R - 18, 0, 2 * Math.PI);
  ctx.fillStyle = "#2e2212"; ctx.fill();
  ctx.strokeStyle = "#8a6f30"; ctx.lineWidth = 1.5; ctx.stroke();
  // almucantar-like circles: constant-altitude circles, centre displaced
  // toward the zenith projection for the plate latitude (visual miniature).
  const zenithOff = Math.tan(((90 - Math.abs(plateLat)) / 2) * DEG) * (R - 18) * 0.55;
  const dir = plateLat >= 0 ? 1 : -1;
  for (let alt = 0; alt <= 80; alt += 10) {
    const r = Math.tan(((90 - alt) / 2) * DEG) * (R - 18) * 0.92;
    ctx.beginPath();
    ctx.arc(cx, cy + dir * zenithOff * (alt / 90), Math.min(r, R - 18), 0, 2 * Math.PI);
    ctx.strokeStyle = alt === 0 ? "#c9a24b" : "rgba(201,162,75,0.45)";
    ctx.lineWidth = alt === 0 ? 2 : 1;
    ctx.stroke();
  }
  ctx.fillStyle = "#c9a24b"; ctx.font = "italic 13px Georgia, serif";
  ctx.fillText("plate " + Math.abs(plateLat) + "° " + (plateLat >= 0 ? "N" : "S"), cx, cy + R - 34);
  ctx.restore();

  // rete: rotating ring + star pointers (radius from declination)
  const reteR = R - 30;
  ctx.beginPath(); ctx.arc(cx, cy, reteR, 0, 2 * Math.PI);
  ctx.strokeStyle = "#7fd4c1"; ctx.lineWidth = 2; ctx.stroke();
  ctx.beginPath(); ctx.arc(cx, cy, reteR * 0.55, 0, 2 * Math.PI);
  ctx.strokeStyle = "rgba(127,212,193,0.5)"; ctx.lineWidth = 1; ctx.stroke();
  for (const [name, off, dec] of STARS) {
    const t = (state.hourAngle + off) * DEG;
    const r = Math.tan(((90 - dec) / 2) * DEG) / Math.tan(45 * DEG) * reteR * 0.92;
    const x = cx + Math.min(r, reteR) * Math.sin(t), y = cy - Math.min(r, reteR) * Math.cos(t);
    ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(x, y);
    ctx.strokeStyle = "rgba(127,212,193,0.35)"; ctx.stroke();
    ctx.beginPath(); ctx.arc(x, y, 3.5, 0, 2 * Math.PI);
    ctx.fillStyle = "#e8fff8"; ctx.fill();
    ctx.fillStyle = "rgba(232,255,248,0.75)"; ctx.font = "10px Georgia, serif";
    ctx.fillText(name, x, y - 7);
  }
  // the queried body
  const t = state.hourAngle * DEG;
  const rb = Math.tan(((90 - state.declination) / 2) * DEG) * reteR * 0.92;
  const bx = cx + Math.min(rb, reteR) * Math.sin(t), by = cy - Math.min(rb, reteR) * Math.cos(t);
  ctx.beginPath(); ctx.arc(bx, by, 7, 0, 2 * Math.PI);
  ctx.fillStyle = "#ffb84d"; ctx.fill();
  ctx.lineWidth = 2; ctx.strokeStyle = "#14100b"; ctx.stroke();
  ctx.beginPath(); ctx.arc(cx, cy, 5, 0, 2 * Math.PI);
  ctx.fillStyle = "#c9a24b"; ctx.fill();
}

/* --- counters / reading line --------------------------------------------- */
function fmt(n, d) { return n.toFixed(d); }
function refresh() {
  const meanErr = state.queries ? state.errSum / state.queries : 0;
  const meanLat = state.queries ? state.totalTicks / state.queries : 0;
  $("c-queries").textContent = String(state.queries);
  $("c-mean-err").textContent = fmt(meanErr, 3) + " degrees";
  $("c-max-err").textContent = fmt(state.errMax, 3) + " degrees";
  $("c-latency").textContent = fmt(meanLat, 1) + " ticks per query";
  $("c-total").textContent = fmt(state.totalTicks, 0) + " ticks";
  $("c-swaps").textContent = state.swaps + (state.swaps === 1 ? " swap" : " swaps");
  $("c-builds").textContent = state.builds + (state.builds === 1 ? " plate" : " plates");
  const plateTxt = state.plate
    ? Math.abs(state.plate.latDeg) + "° " + (state.plate.latDeg >= 0 ? "N" : "S")
    : "none yet";
  $("plate-note").textContent = state.policy === "digital"
    ? "Digital policy: no plate is read. Plate in the instrument: " + plateTxt + "."
    : "Plate in the instrument: " + plateTxt + ".";
  $("ha-val").textContent = state.hourAngle + "°";
  $("dec-val").textContent = state.declination + "°";
}
function showReading(r) {
  $("reading").textContent =
    "Reading: altitude " + fmt(r.result.alt, 2) + "°, azimuth " + fmt(r.result.az, 2) +
    "° · exact altitude " + fmt(r.truth.alt, 2) + "° · error " + fmt(r.err, 3) +
    " degrees · cost " + r.ticks + " ticks (" + state.policy + " policy, true latitude " +
    Math.abs(state.trueLat) + "° " + (state.trueLat >= 0 ? "N" : "S") + ").";
}
function queryOnce() { const r = takeReading(state.hourAngle, state.declination); showReading(r); refresh(); draw(); }

/* --- animation ----------------------------------------------------------- */
let rafId = null;
function animate() {
  let dirty = false;
  if (state.swapAnim < 1) { state.swapAnim = Math.min(1, state.swapAnim + 0.06); dirty = true; }
  if (state.rotating && !reducedMotion) {
    state.hourAngle = ((state.hourAngle + 1 + 180) % 360) - 180;
    $("hour-angle").value = String(state.hourAngle);
    dirty = true; refresh();
  }
  if (dirty) draw();
  if (state.rotating || state.swapAnim < 1) rafId = requestAnimationFrame(animate);
  else rafId = null;
}
function kick() { if (rafId === null && !reducedMotion) rafId = requestAnimationFrame(animate); }

/* --- wiring -------------------------------------------------------------- */
document.querySelectorAll('input[name="policy"]').forEach((el) => {
  el.addEventListener("change", () => { state.policy = el.value; refresh(); draw(); });
});
$("latitude").addEventListener("change", (e) => {
  state.trueLat = Number(e.target.value);
  // Travelling: the next reading decides (per policy) whether to swap.
  // Preview the swap immediately for astrolabe so the animation is visible.
  if (state.policy === "astrolabe" && state.plate && state.plate.latDeg !== state.trueLat) {
    takeReading(state.hourAngle, state.declination);
  } else if (state.policy === "lazy" && state.plate &&
             Math.abs(state.trueLat - state.plate.latDeg) >= LAZY_THRESHOLD_DEG) {
    takeReading(state.hourAngle, state.declination);
  }
  refresh(); draw(); kick();
});
$("hour-angle").addEventListener("input", (e) => { state.hourAngle = Number(e.target.value); refresh(); draw(); });
$("declination").addEventListener("input", (e) => { state.declination = Number(e.target.value); refresh(); draw(); });
$("query").addEventListener("click", queryOnce);
$("run").addEventListener("click", () => {
  let last = null;
  for (let i = 0; i < 100; i++) {
    last = takeReading(Math.round(rand() * 360 - 180), Math.round(rand() * 150 - 75));
  }
  if (last) showReading(last);
  refresh(); draw(); kick();
});
$("rotate").addEventListener("click", (e) => {
  state.rotating = !state.rotating && !reducedMotion;
  e.currentTarget.setAttribute("aria-pressed", String(state.rotating));
  e.currentTarget.textContent = state.rotating ? "Stop rete" : "Rotate rete";
  kick();
});
$("reset").addEventListener("click", () => {
  state.queries = 0; state.totalTicks = 0; state.swaps = 0;
  state.errSum = 0; state.errMax = 0; seed = 42;
  refresh(); draw();
});
canvas.addEventListener("keydown", (e) => {
  const step = e.shiftKey ? 10 : 2;
  if (e.key === "ArrowRight") state.hourAngle = Math.min(180, state.hourAngle + step);
  else if (e.key === "ArrowLeft") state.hourAngle = Math.max(-180, state.hourAngle - step);
  else if (e.key === "ArrowUp") state.declination = Math.min(75, state.declination + step);
  else if (e.key === "ArrowDown") state.declination = Math.max(-75, state.declination - step);
  else if (e.key === "Enter" || e.key === " ") { queryOnce(); e.preventDefault(); return; }
  else return;
  e.preventDefault();
  $("hour-angle").value = String(state.hourAngle);
  $("declination").value = String(state.declination);
  refresh(); draw();
});

/* init: build the starting plate, first reading, drop the loading state */
state.plate = ensurePlate(state.trueLat);
queryOnce();
$("loading").remove();
