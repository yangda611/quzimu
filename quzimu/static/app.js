const icons = {
  film: '<rect x="2" y="2" width="20" height="20" rx="2"/><path d="M7 2v20M17 2v20M2 12h20M2 7h5m-5 10h5M17 7h5m-5 10h5"/>',
  plus: '<path d="M5 12h14m-7-7v14"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71m2.25 5.82a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  captions: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 15h2m2 0h2m2 0h4M6 11h4m2 0h2m2 0h2"/>',
  server: '<rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4m14-7-5-5-5 5m5-5v12"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4m4-3 5 5 5-5m-5 5V3"/>',
  eye: '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
  x: '<path d="m18 6-12 12M6 6l12 12"/>',
  trash: '<path d="M3 6h18M19 6v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6m3 0V3h8v3m-6 4v7m4-7v7"/>',
  play: '<path d="M5 5a1 1 0 0 1 1.5-.86l13 7a1 1 0 0 1 0 1.72l-13 7A1 1 0 0 1 5 19z"/>',
  pause: '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2m3.45-6.9L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.9A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.1Z"/>',
};

const $ = (id) => document.getElementById(id);
const states = {queued: "等待中", running: "处理中", ready: "已完成", failed: "失败", cancelled: "已取消"};
const initialRegion = {x: .08, y: .62, w: .84, h: .33};
const maxRegions = 6;
const labels = {source: "TikTok 视频", import: "本地视频", repair: "去字幕成品"};
let cudaReady = false;
let jobs = [];
let signature = "";
let refreshing = false;
let selected = null;
let autoMode = true;
let regions = [{...initialRegion}];
let regionIndex = 0;
let drawMode = null;
let drag = null;

function icon(name, classes = "") {
  const span = document.createElement("span");
  span.dataset.icon = name;
  span.className = classes;
  fill(span);
  return span;
}

function fill(span) {
  span.setAttribute("aria-hidden", "true");
  span.innerHTML = `<svg viewBox="0 0 24 24" focusable="false">${icons[span.dataset.icon]}</svg>`;
}

function element(tag, classes, text) {
  const node = document.createElement(tag);
  if (classes) node.className = classes;
  if (text) node.textContent = text;
  return node;
}

function chinese(error) {
  const value = String(error || "");
  if (value.includes("No reliable subtitle was found automatically")) return "全画面自动检测未找到连续字幕。可以切换到「手动框选区域」指定位置重试。";
  if (value.includes("No reliable bright caption")) return "没有找到可靠的浅色字幕。请缩小选区，或换一段视频。";
  if (value.includes("subtitle detector is unavailable")) return "自动字幕检测未安装或文件损坏，请运行 tools/setup.ps1。";
  if (value.includes("TikTok is unavailable")) return "TikTok 未返回可用的公开视频。视频可能受地区或隐私限制，可以导入原始 MP4。";
  if (value.includes("eligible MP4 playback")) return "没有找到符合条件的 TikTok 播放源。请导入原始 MP4。";
  if (value.includes("short link did not resolve")) return "短链接未跳转到可用的 TikTok 单条视频。";
  if (value.includes("HTTPS TikTok")) return "请输入有效的 TikTok 单条视频链接或短链接。";
  if (value.includes("CUDA repair engine")) return "CUDA 修复引擎不可用，请检查本机环境。";
  if (value.includes("Queue limit")) return "队列已满，请等待部分任务完成。";
  if (value.includes("Upload capacity")) return "当前导入任务已满，请稍后重试。";
  if (value.includes("unreadable video or audio")) return "视频或音频数据不完整，无法导入。";
  if (value.includes("readable MP4")) return "无法读取该 MP4 文件。";
  if (value.includes("256 MiB")) return "视频不能超过 256 MB。";
  return value || "任务未完成。";
}

async function api(url, init) {
  const response = await fetch(url, init);
  if (response.ok) return response.json();
  const body = await response.json().catch(() => ({}));
  throw new Error(chinese(typeof body.detail === "string" ? body.detail : `请求未完成（${response.status}）`));
}

function post(url, data) {
  return api(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
}

function notice(node, value = "", isError = false) {
  node.textContent = value;
  node.classList.toggle("error", isError);
}

function fileUrl(job, download = false) {
  return `/api/files/${job.id}${download ? "?download=1" : ""}`;
}

function nameFor(job) {
  if (job.kind === "import" || (job.kind === "repair" && !job.source.startsWith("https:"))) return job.source;
  const parts = job.source.split("/");
  return parts[3]?.startsWith("@") ? `${parts[3]} / ${parts.at(-1)}` : "TikTok 视频";
}

function details(job) {
  if (job.state !== "ready") return labels[job.kind];
  const {width, height, duration} = job.info;
  const size = width && height ? `${width} × ${height}` : "";
  const seconds = duration ? `${Math.round(duration)} 秒` : "";
  const tag = job.kind === "source" ? "播放源 · 水印未检验" : job.info.engine;
  return [size, seconds, tag].filter(Boolean).join(" · ") || labels[job.kind];
}

function button(label, name, click, iconOnly = false) {
  const node = element("button", iconOnly ? "icon-button" : "");
  node.type = "button";
  if (iconOnly) {
    node.title = label;
    node.setAttribute("aria-label", label);
  }
  if (name) node.append(icon(name));
  if (!iconOnly) node.append(label);
  node.addEventListener("click", click);
  return node;
}

function actions(job) {
  const box = element("div", "actions");
  if (job.state === "ready") {
    if (job.kind !== "repair") {
      const start = button("去除字幕", "captions", () => show(job, true));
      box.append(start);
    }
    box.append(button("预览", "eye", () => show(job, false), true));
    const download = element("a", "button icon-button");
    download.href = fileUrl(job, true);
    download.title = "下载";
    download.setAttribute("aria-label", "下载");
    download.append(icon("download"));
    box.append(download);
  } else if (job.state === "queued" || job.state === "running") {
    box.append(button("取消", "x", (event) => changeJob(event, job, "cancel"), true));
  } else {
    box.append(button("重试", null, (event) => changeJob(event, job, "retry")));
    if (job.kind === "repair" && job.parent) {
      const original = jobs.find((item) => item.id === job.parent);
      if (original?.state === "ready") box.append(button("重选区域", null, () => show(original, true, job.options.auto ? null : (job.options.regions || job.options.roi))));
    }
  }
  return box;
}

function row(job) {
  const item = element("article", "job");
  item.dataset.id = job.id;
  const title = element("div");
  title.append(element("span", "job-title", nameFor(job)), element("span", "job-meta", details(job)));
  const name = element("div", "job-name");
  name.append(icon("film", "surface-icon"), title);
  const status = element("div", "job-status");
  const percent = job.state === "running" && job.progress > 0 ? ` ${Math.round(job.progress * 100)}%` : "";
  status.append(element("span", `state ${job.state}`, states[job.state] + percent));
  if (job.state === "running" && job.progress > 0) {
    const bar = element("progress");
    bar.value = job.progress;
    bar.max = 1;
    bar.setAttribute("aria-label", "处理进度");
    status.append(bar);
  }
  const date = new Date(job.created * 1000).toLocaleString("zh-CN", {
    month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  });
  item.append(name, status, element("time", "job-time", date), actions(job));
  if (job.error) item.append(element("p", "job-error", chinese(job.error)));
  return item;
}

function renderQueue(kind, list) {
  const active = list.filter((job) => job.state === "running" || job.state === "queued").length;
  $(`${kind}-count`).textContent = active ? `${active} 个进行中 · ${list.length} 个任务` : `${list.length} 个任务`;
  const view = $(`${kind}-list`);
  if (!list.length) {
    const empty = element("div", "empty");
    empty.append(icon("inbox"), kind === "source" ? "暂无下载或导入记录" : "暂无去字幕任务");
    view.replaceChildren(empty);
    return;
  }
  const rows = [...view.children];
  const sameOrder = rows.length === list.length && list.every((job, i) => rows[i].dataset.id === job.id);
  for (const [i, job] of list.entries()) {
    const key = JSON.stringify(job);
    if (sameOrder && rows[i].dataset.key === key) continue;
    const node = row(job);
    node.dataset.key = key;
    if (sameOrder) {
      const focusIndex = [...rows[i].querySelectorAll("button,a")].indexOf(document.activeElement);
      rows[i].replaceWith(node);
      if (focusIndex >= 0) node.querySelectorAll("button,a")[focusIndex]?.focus();
    } else if (i === 0) {
      view.replaceChildren(node);
    } else {
      view.append(node);
    }
  }
}

async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    const incoming = await api("/api/jobs");
    const next = JSON.stringify(incoming);
    if (next !== signature) {
      jobs = incoming;
      signature = next;
      renderQueue("source", jobs.filter((job) => job.kind !== "repair"));
      renderQueue("repair", jobs.filter((job) => job.kind === "repair"));
    }
    notice($("connection"));
  } catch (error) {
    notice($("connection"), `队列连接异常：${error.message}`, true);
  } finally {
    refreshing = false;
  }
}

async function device() {
  try {
    const info = await api("/api/status");
    cudaReady = info.cuda.ready;
    $("device-title").textContent = cudaReady
      ? (info.subtitle_detector?.ready ? "CUDA 可用" : "字幕检测未就绪")
      : "CUDA 未就绪";
    $("device-detail").textContent = info.cuda.device || "修复暂不可用";
  } catch {
    $("device-title").textContent = "服务未连接";
  }
  $("device-dot").className = `dot ${cudaReady ? "ready" : "offline"}`;
}

async function changeJob(event, job, action) {
  const control = event.currentTarget;
  control.disabled = true;
  try {
    await post(`/api/jobs/${job.id}/${action}`, {});
    await refresh();
  } catch (error) {
    notice($("intake-message"), error.message, true);
  } finally {
    control.disabled = false;
  }
}

function matchPlane() {
  const video = $("preview-video");
  if (!video.videoWidth) return;
  const k = Math.min(video.clientWidth / video.videoWidth, video.clientHeight / video.videoHeight);
  const width = k * video.videoWidth;
  const height = k * video.videoHeight;
  Object.assign($("region-plane").style, {
    width: `${width}px`, height: `${height}px`, left: `${(video.clientWidth - width) / 2}px`,
    top: `${(video.clientHeight - height) / 2}px`,
  });
}

function positionBoxes(draft = null) {
  const boxes = [...regions];
  let active = regionIndex;
  if (draft) {
    if (drawMode === "append") active = boxes.length;
    boxes[active] = draft;
  }
  const plane = $("region-plane");
  while (plane.childElementCount > boxes.length) plane.lastElementChild.remove();
  boxes.forEach((box, index) => {
    const node = plane.children[index] || plane.appendChild(element("div"));
    if (index === 0) node.id = "region-box";
    node.className = index === active ? "region-box current" : "region-box";
    Object.assign(node.style, {
      left: `${box.x * 100}%`, top: `${box.y * 100}%`,
      width: `${box.w * 100}%`, height: `${box.h * 100}%`,
    });
  });
  document.querySelectorAll(".region-value").forEach((input) => {
    input.value = (boxes[active][input.dataset.part] * 100).toFixed(1);
  });
}

function renderRegions() {
  const group = $("region-tabs");
  while (group.childElementCount > regions.length) group.lastElementChild.remove();
  for (const index of regions.keys()) {
    if (!group.children[index]) group.append(button(`选区 ${index + 1}`, null, () => {
      regionIndex = index;
      setDraw(null);
      renderRegions();
    }));
    group.children[index].setAttribute("aria-pressed", String(index === regionIndex));
  }
  $("add-region").disabled = regions.length >= maxRegions;
  $("remove-region").disabled = regions.length <= 1;
  positionBoxes();
}

function setDraw(mode) {
  drawMode = mode;
  $("draw-region").setAttribute("aria-pressed", String(mode === "replace"));
  $("add-region").setAttribute("aria-pressed", String(mode === "append"));
  $("region-plane").classList.toggle("drawing", Boolean(mode));
  drag = null;
  positionBoxes();
}

function setMode(isAuto) {
  autoMode = Boolean(isAuto);
  $("mode-auto").setAttribute("aria-pressed", String(autoMode));
  $("mode-manual").setAttribute("aria-pressed", String(!autoMode));
  $("auto-region-note").hidden = !autoMode;
  $("manual-region-wrap").hidden = autoMode;
  const hidePlane = !selected || $("region-controls").hidden || autoMode;
  $("region-plane").hidden = hidePlane;
  if (autoMode) {
    setDraw(null);
    $("region-plane").replaceChildren();
  } else {
    matchPlane();
    renderRegions();
  }
}

function show(job, canRepair, previous = null) {
  selected = job;
  const useManual = previous !== null && previous !== undefined;
  const seed = useManual ? previous : initialRegion;
  regions = (Array.isArray(seed) ? seed : [seed]).map((box) => ({...box}));
  regionIndex = 0;
  setDraw(null);
  $("preview-title").textContent = canRepair ? "去除字幕" : "视频预览";
  $("preview-video").controls = !canRepair;
  $("preview-video").src = fileUrl(job);
  $("preview-download").href = fileUrl(job, true);
  $("region-controls").hidden = !canRepair;
  $("region-transport").hidden = !canRepair;
  $("queue-repair").hidden = !canRepair;
  notice($("dialog-message"), canRepair && !cudaReady ? "CUDA 未就绪" : "");
  setMode(canRepair ? !useManual : true);
  if (!canRepair) $("region-plane").hidden = true;
  $("preview-dialog").showModal();
}

function syncTransport() {
  const video = $("preview-video");
  const duration = Number.isFinite(video.duration) ? video.duration : 0;
  const position = Number.isFinite(video.currentTime) ? video.currentTime : 0;
  $("region-time").max = duration || 1;
  $("region-time").value = position;
  const seconds = Math.floor(position);
  $("region-clock").textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  const player = $("region-play");
  player.title = video.paused ? "播放" : "暂停";
  player.setAttribute("aria-label", player.title);
  const symbol = player.firstElementChild;
  const kind = video.paused ? "play" : "pause";
  if (symbol.dataset.icon !== kind) {
    symbol.dataset.icon = kind;
    fill(symbol);
  }
}

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const minRegion = .025;
function pointer(event) {
  const box = $("region-plane").getBoundingClientRect();
  return [clamp((event.clientX - box.left) / box.width, 0, 1), clamp((event.clientY - box.top) / box.height, 0, 1)];
}

document.querySelectorAll("[data-icon]").forEach(fill);
document.querySelectorAll("nav a").forEach((link) => link.addEventListener("click", () => {
  document.querySelectorAll("nav a").forEach((item) => item.classList.toggle("active", item === link));
}));
$("source-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector("button");
  submit.disabled = true;
  try {
    await post("/api/sources", {url: $("source-url").value.trim()});
    $("source-url").value = "";
    notice($("intake-message"), "已加入下载队列。");
    await refresh();
  } catch (error) {
    notice($("intake-message"), error.message, true);
  } finally {
    submit.disabled = false;
  }
});
$("import-button").addEventListener("click", () => $("import-file").click());
$("import-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = "";
  $("import-button").disabled = true;
  notice($("intake-message"), "正在导入…");
  try {
    await api(`/api/imports?name=${encodeURIComponent(file.name)}`, {method: "POST", body: file});
    notice($("intake-message"), "已导入本地视频。");
    await refresh();
  } catch (error) {
    notice($("intake-message"), error.message, true);
  } finally {
    $("import-button").disabled = false;
  }
});
$("close-preview").addEventListener("click", () => $("preview-dialog").close());
$("preview-dialog").addEventListener("close", () => {
  $("preview-video").removeAttribute("src");
  $("preview-video").load();
  setDraw(null);
  selected = null;
});
$("preview-video").addEventListener("error", () => {
  if (selected) notice($("dialog-message"), "浏览器无法播放此视频，可以下载后查看。", true);
});
$("preview-video").addEventListener("loadedmetadata", matchPlane);
for (const type of ["loadedmetadata", "timeupdate", "play", "pause", "emptied"]) {
  $("preview-video").addEventListener(type, syncTransport);
}
$("region-play").addEventListener("click", async () => {
  const video = $("preview-video");
  if (!video.paused) return video.pause();
  try {
    await video.play();
  } catch {
    notice($("dialog-message"), "暂时无法播放此视频。", true);
  }
});
$("region-time").addEventListener("input", (event) => {
  if (Number.isFinite($("preview-video").duration)) $("preview-video").currentTime = event.target.valueAsNumber;
});
new ResizeObserver(matchPlane).observe($("preview-video"));
$("mode-auto").addEventListener("click", () => setMode(true));
$("mode-manual").addEventListener("click", () => setMode(false));
$("reset-region").addEventListener("click", () => {
  regions[regionIndex] = {...initialRegion};
  setDraw(null);
});
$("draw-region").addEventListener("click", () => setDraw(drawMode === "replace" ? null : "replace"));
$("add-region").addEventListener("click", (event) => {
  if (regions.length >= maxRegions) return;
  if (event.detail === 0) {
    regions.push({...regions[regionIndex]});
    regionIndex = regions.length - 1;
    setDraw(null);
    renderRegions();
    document.querySelector(".region-value").focus();
    return;
  }
  setDraw(drawMode === "append" ? null : "append");
});
$("remove-region").addEventListener("click", () => {
  if (regions.length <= 1) return;
  regions.splice(regionIndex, 1);
  regionIndex = Math.min(regionIndex, regions.length - 1);
  setDraw(null);
  renderRegions();
  $("region-tabs").children[regionIndex].focus();
});
document.querySelectorAll(".region-value").forEach((input) => input.addEventListener("change", () => {
  const region = regions[regionIndex];
  const part = input.dataset.part;
  const opposite = {x: "w", y: "h", w: "x", h: "y"}[part];
  const value = Number.isFinite(input.valueAsNumber) ? input.valueAsNumber / 100 : region[part];
  region[part] = clamp(value, part === "x" || part === "y" ? 0 : minRegion, 1 - region[opposite]);
  positionBoxes();
}));
const plane = $("region-plane");
plane.addEventListener("touchstart", (event) => {
  if (drawMode) event.preventDefault();
}, {passive: false});
plane.addEventListener("pointerdown", (event) => {
  if (!drawMode || drag || event.button !== 0) return;
  drag = {origin: pointer(event), id: event.pointerId};
  event.currentTarget.setPointerCapture(event.pointerId);
});
function draggedBox(event) {
  const [ox, oy] = drag.origin;
  const [x, y] = pointer(event);
  if (Math.abs(x - ox) < .008 || Math.abs(y - oy) < .008) return null;
  const w = Math.max(minRegion, Math.abs(x - ox));
  const h = Math.max(minRegion, Math.abs(y - oy));
  return {x: Math.min(x, ox, 1 - w), y: Math.min(y, oy, 1 - h), w, h};
}
plane.addEventListener("pointermove", (event) => {
  if (drag?.id === event.pointerId) positionBoxes(draggedBox(event));
});
plane.addEventListener("pointerup", (event) => {
  if (drag?.id !== event.pointerId) return;
  const box = draggedBox(event);
  if (box) {
    if (drawMode === "append") regionIndex = regions.length;
    regions[regionIndex] = box;
  }
  setDraw(null);
  renderRegions();
});
plane.addEventListener("lostpointercapture", (event) => {
  if (drag?.id === event.pointerId) setDraw(null);
});
$("queue-repair").addEventListener("click", async (event) => {
  if (!selected) return;
  const control = event.currentTarget;
  const current = selected.id;
  control.disabled = true;
  try {
    await post(`/api/jobs/${current}/repair`, autoMode ? {auto: true} : {regions});
    if (selected?.id === current) $("preview-dialog").close();
    notice($("intake-message"), "已加入去字幕队列。");
    await refresh();
    $("repair-queue").scrollIntoView({block: "nearest"});
  } catch (error) {
    notice($("dialog-message"), error.message, true);
  } finally {
    control.disabled = false;
  }
});
refresh();
device();
setInterval(refresh, 1800);
