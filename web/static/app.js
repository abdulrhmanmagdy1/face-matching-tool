"use strict";

const BAND_LABELS = {
  high: "High confidence",
  inconclusive: "Inconclusive — manual review recommended",
  low: "Low similarity",
};
const SVG_NS = "http://www.w3.org/2000/svg";
const touchDevice = matchMedia("(pointer: coarse)").matches;

const $ = (id) => document.getElementById(id);
const faces = [1, 2].map(createFace);
let busy = false;
let pairVersion = 0;  // bumped whenever an image changes, so a late response for an old pair is ignored

function createFace(index) {
  const node = $("face-template").content.firstElementChild.cloneNode(true);
  node.querySelector("h2").textContent = `Face ${index}`;
  node.querySelector(".upload").setAttribute("aria-label", `Upload Face ${index}`);
  node.querySelector(".camera").setAttribute("aria-label", `Take photo for Face ${index}`);
  document.querySelector(".faces").append(node);
  const face = { index, node, file: null, url: null, size: null };

  for (const input of node.querySelectorAll("input[type=file]")) {
    input.addEventListener("change", () => {
      if (input.files[0]) setImage(face, input.files[0]);
      input.value = "";  // allow choosing the same file again
    });
  }
  node.querySelector(".camera").addEventListener("click", () => openCamera(face));
  return face;
}

function setImage(face, file) {
  const img = new Image();
  const url = URL.createObjectURL(file);
  img.onload = () => {
    if (face.url) URL.revokeObjectURL(face.url);
    Object.assign(face, { file, url, size: [img.naturalWidth, img.naturalHeight] });
    pairVersion++;
    face.node.querySelector(".filename").textContent = file.name || "Camera photo";
    face.node.classList.remove("invalid");
    lastFilled = face.index;
    drawPreview(face, null);
    clearResult();
  };
  img.onerror = () => {
    URL.revokeObjectURL(url);
    showError(`Face ${face.index}: the file could not be read as an image.`, face.index);
  };
  img.src = url;
}

// The preview is one SVG in image pixel coordinates, so the face box and landmarks scale with the photo.
function drawPreview(face, detection) {
  const [w, h] = face.size;
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Face ${face.index} preview${detection ? " with detected face outlined" : ""}`);
  const add = (tag, attrs) => {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    return svg.appendChild(el);
  };
  add("image", { href: face.url, width: w, height: h });
  if (detection) {
    const [x1, y1, x2, y2] = detection.bbox;
    const stroke = Math.max(w, h) / 200;
    add("rect", { x: x1, y: y1, width: x2 - x1, height: y2 - y1, fill: "none", stroke: "#0165B4", "stroke-width": stroke * 1.5 });
    for (const [x, y] of detection.landmarks) {
      add("circle", { cx: x, cy: y, r: stroke * 1.6, fill: "#fff", stroke: "#0165B4", "stroke-width": stroke });
    }
  }
  const preview = face.node.querySelector(".preview");
  preview.replaceChildren(svg);
  preview.classList.add("filled");
}

// --- camera ---------------------------------------------------------------

async function openCamera(face) {
  // Phones get the native camera app; desktops get a live preview. Either falls back to the file picker.
  if (touchDevice || !navigator.mediaDevices?.getUserMedia) {
    face.node.querySelector(".capture").click();
    return;
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 1280 } } });
  } catch {
    // A file-picker click after an await is blocked by Safari and Firefox, so explain instead.
    showError("Camera access was denied or no camera is available. Use Upload instead.");
    return;
  }
  const dialog = $("camera-dialog");
  const video = $("camera-video");
  video.srcObject = stream;
  $("camera-title").textContent = `Take photo for Face ${face.index}`;

  const close = () => {
    stream.getTracks().forEach((t) => t.stop());
    video.srcObject = null;
    $("camera-shoot").onclick = $("camera-cancel").onclick = null;
    if (dialog.open) dialog.close();
  };
  dialog.onclose = close;  // also covers Esc
  $("camera-cancel").onclick = close;
  $("camera-shoot").onclick = () => {
    if (!video.videoWidth) return;  // stream not ready yet
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    canvas.toBlob((blob) => {
      setImage(face, new File([blob], "camera-photo.jpg", { type: "image/jpeg" }));
      close();
    }, "image/jpeg", 0.92);
  };
  dialog.showModal();
}

// --- compare --------------------------------------------------------------

function updateCompare() {
  $("compare").disabled = busy || !faces.every((f) => f.file);
  $("compare").textContent = busy ? "Comparing…" : "Compare";
  $("placeholder").textContent = busy ? "Comparing the two faces…"
    : faces.every((f) => f.file) ? "Press Compare to see the result here."
    : "Select two images, then press Compare. The result appears here.";
  for (const el of document.querySelectorAll(".face input, .face .camera")) el.disabled = busy;
}

function formData() {
  const data = new FormData();
  for (const f of faces) data.append(`face${f.index}`, f.file, f.file.name || `face${f.index}.jpg`);
  return data;
}

async function post(url) {
  let res;
  try {
    res = await fetch(url, { method: "POST", body: formData() });
  } catch {  // fetch rejects with TypeError only when the request never got a response
    throw new Error("Could not reach the server.");
  }
  if (res.ok) return res;
  const body = await res.json().catch(() => ({}));
  const err = new Error(body.message || `Request failed (${res.status}).`);
  Object.assign(err, { code: body.code, face: body.face });
  throw err;
}

$("compare").addEventListener("click", async () => {
  busy = true;
  clearResult();
  updateCompare();
  const version = pairVersion;
  try {
    const result = await (await post("/api/compare")).json();
    if (version === pairVersion) showResult(result);
  } catch (err) {
    if (version === pairVersion) showError(err.message, err.face);  // server messages name the face
  } finally {
    busy = false;
    updateCompare();
  }
});

$("report").addEventListener("click", async () => {
  const button = $("report");
  button.disabled = true;
  $("report-error").textContent = "";
  try {
    const blob = await (await post("/api/report")).blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "face-comparison-report.pdf";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  } catch (err) {
    $("report-error").textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

function showResult(r) {
  const box = $("result");
  box.className = `result ${r.match ? "match" : "no-match"}`;
  $("decision").textContent = r.match ? "Match" : "No Match";
  $("band").textContent = BAND_LABELS[r.band] || "";
  $("band").className = `band ${r.band}`;
  $("similarity").textContent = `Similarity ${(r.similarity * 100).toFixed(1)}%`;
  $("details").textContent =
    `cosine ${(1 - r.distance).toFixed(3)} · distance ${r.distance.toFixed(3)} · threshold ${r.threshold.toFixed(2)}`;
  const list = $("warnings");
  list.replaceChildren();
  r.quality.forEach((q, i) => {
    for (const w of q.warnings) {
      const li = document.createElement("li");
      li.textContent = `Face ${i + 1}: ${w}`;
      list.append(li);
    }
  });
  faces.forEach((f, i) => drawPreview(f, r.faces[i]));
  showSummary(r);
  $("report-error").textContent = "";
  $("placeholder").hidden = true;
  reveal(box);
}

// On narrow screens the panel is below the photos; bring the decision or error into view.
function reveal(box) {
  box.hidden = false;
  if (box.getBoundingClientRect().bottom > innerHeight) box.scrollIntoView({ behavior: "smooth", block: "start" });
}

// The key figures from the PDF report, so they can be read without downloading it.
function showSummary(r) {
  const rows = [
    ["Detection score", (f, q) => f.det_score.toFixed(2)],
    ["Face size", (f, q) => `${q.face_size} px`],
    ["Sharpness", (f, q) => q.sharpness.toFixed(0)],
    ["Brightness", (f, q) => q.brightness.toFixed(0)],
    ["Yaw ratio", (f, q) => q.yaw_ratio.toFixed(2)],
    ["Faces found", (f, q) => String(q.num_faces)],
  ];
  $("summary-rows").replaceChildren(...rows.map(([label, value]) => {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = label;
    tr.append(th);
    for (let i = 0; i < 2; i++) {
      const td = document.createElement("td");
      td.textContent = value(r.faces[i], r.quality[i]);
      tr.append(td);
    }
    return tr;
  }));
  $("hashes").replaceChildren();
  $("summary").hidden = false;
  showHashes(pairVersion);
}

// SHA-256 of the uploaded files, the same fingerprints the report prints.
async function showHashes(version) {
  if (!crypto.subtle) return;  // only available on HTTPS and localhost
  const digests = await Promise.all(faces.map(async (f) =>
    [...new Uint8Array(await crypto.subtle.digest("SHA-256", await f.file.arrayBuffer()))]
      .map((b) => b.toString(16).padStart(2, "0")).join("")));
  if (version !== pairVersion) return;
  $("hashes").replaceChildren(...digests.flatMap((hex, i) => {
    const dt = document.createElement("dt");
    dt.textContent = `Face ${i + 1} SHA-256`;
    const dd = document.createElement("dd");
    dd.textContent = dd.title = hex;
    return [dt, dd];
  }));
}

function showError(text, faceIndex) {
  const box = $("result");
  box.className = "result error";
  $("decision").textContent = "Error";
  $("similarity").textContent = $("details").textContent = $("band").textContent = "";
  $("warnings").replaceChildren();
  $("details").textContent = text;
  $("details").className = "small";
  $("summary").hidden = true;
  $("placeholder").hidden = true;
  reveal(box);
  if (faceIndex) faces[faceIndex - 1].node.classList.add("invalid");
}

function clearResult() {
  $("result").hidden = true;
  $("summary").hidden = true;
  $("placeholder").hidden = false;
  $("details").className = "mono muted small";
  faces.forEach((f) => f.node.classList.remove("invalid"));
  for (const f of faces) if (f.size) drawPreview(f, null);
  updateCompare();
}

// --- sample photos ----------------------------------------------------------
// Pointer events cover mouse and touch with one code path (HTML5 drag and drop does not work on phones).

let lastFilled = 2;  // a tap with both faces filled replaces the one not set most recently

async function useSample(button, face) {
  if (busy) return;
  button.classList.add("picked");
  try {
    const res = await fetch(button.dataset.src);
    if (!res.ok) throw new Error();
    const name = button.dataset.src.split("/").pop();
    setImage(face, new File([await res.blob()], name, { type: "image/jpeg" }));
    face.node.classList.remove("filled-now");
    void face.node.offsetWidth;  // restart the pop animation
    face.node.classList.add("filled-now");
  } catch {
    showError("The sample photo could not be loaded. Check your connection and try again.");
  } finally {
    button.classList.remove("picked");
  }
}

function nextFace() {
  return faces.find((f) => !f.file) || faces[lastFilled === 1 ? 1 : 0];
}

function faceAt(x, y) {
  const el = document.elementFromPoint(x, y)?.closest(".face");
  return faces.find((f) => f.node === el);
}

for (const button of document.querySelectorAll(".sample")) {
  let drag = null;  // { x, y, ghost, target, moved }
  let suppressClick = false;

  button.addEventListener("pointerdown", (e) => {
    suppressClick = false;  // a drag that produced no click must not swallow the next tap
    if (e.button !== 0 || busy) return;
    drag = { x: e.clientX, y: e.clientY, ghost: null, target: null };
    button.setPointerCapture(e.pointerId);
  });

  button.addEventListener("pointermove", (e) => {
    if (!drag) return;
    if (!drag.ghost) {
      if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;  // still a tap
      drag.ghost = button.querySelector("img").cloneNode();
      drag.ghost.className = "drag-ghost";
      document.body.append(drag.ghost);
      document.body.classList.add("dragging");
    }
    drag.ghost.style.transform = `translate(${e.clientX - 36}px, ${e.clientY - 45}px)`;
    const target = faceAt(e.clientX, e.clientY);
    if (target !== drag.target) {
      drag.target?.node.classList.remove("drop-target");
      target?.node.classList.add("drop-target");
      drag.target = target;
    }
  });

  const end = (e) => {
    if (!drag) return;
    const { ghost, target } = drag;
    drag = null;
    if (!ghost) return;  // a tap: the click handler takes it
    suppressClick = true;
    ghost.remove();
    document.body.classList.remove("dragging");
    target?.node.classList.remove("drop-target");
    if (target && e.type === "pointerup") useSample(button, target);
  };
  button.addEventListener("pointerup", end);
  button.addEventListener("pointercancel", end);

  // Tap, click or keyboard: fill the next empty face.
  button.addEventListener("click", () => {
    if (suppressClick) { suppressClick = false; return; }
    useSample(button, nextFace());
  });
}
