const icons = {
  film: '<rect x="2" y="2" width="20" height="20" rx="2"/><path d="M7 2v20M17 2v20M2 12h20M2 7h5m-5 10h5M17 7h5m-5 10h5"/>',
  plus: '<path d="M5 12h14m-7-7v14"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71m2.25 5.82a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  captions: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 15h2m2 0h2m2 0h4M6 11h4m2 0h2m2 0h2"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4m14-7-5-5-5 5m5-5v12"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4m4-3 5 5 5-5m-5 5V3"/>',
  eye: '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
  x: '<path d="m18 6-12 12M6 6l12 12"/>',
  trash: '<path d="M3 6h18M19 6v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6m3 0V3h8v3m-6 4v7m4-7v7"/>',
  play: '<path d="M5 5a1 1 0 0 1 1.5-.86l13 7a1 1 0 0 1 0 1.72l-13 7A1 1 0 0 1 5 19z"/>',
  pause: '<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2m3.45-6.9L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.9A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.1Z"/>',
  layout: '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
  folder: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
  sparkles: '<path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  layers: '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1Z"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  edit: '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
  cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
};

const VIEW_META = {
  overview: ["工作台总览", "一站式导入视频、AI 去除硬字幕与二创去重生产"],
  assets: ["原视频素材库", "管理我的 TikTok 下载与本地导入素材，支持去除字幕或直接发起二创去重"],
  repair: ["去字幕队列", "GPU 智能擦除硬字幕与水印，完成后可一键发起二创去重"],
  dedup: ["二创去重队列", "独立二次处理队列，支持多策略组合去重与成片下载"],
  team: ["团队队列监控", "实时查看全队算力通道负载与成员排队情况"],
};

const STATES = {queued: "排队中", running: "处理中", ready: "已完成", failed: "失败", cancelled: "已取消"};
const LABELS = {source: "TikTok 视频", import: "本地 MP4", repair: "去字幕成品", dedup: "二创去重成片"};
const INITIAL_REGION = {x: .08, y: .62, w: .84, h: .33};
const MAX_REGIONS = 6;
const MIN_REGION = .025;

const $ = (id) => document.getElementById(id);

let activeView = "overview";
let cudaReady = false;
let currentProfile = null;
let allProfiles = [];
let statusData = null;
let updateData = null;
let restartingForUpdate = false;
let currentAppVersion = "";
let jobs = [];
let jobsSignature = "";
let refreshing = false;

// Filters & layout state
let assetsSearch = "";
let assetsFilter = "all";
let assetsLayout = "grid";
let repairSearch = "";
let repairFilter = "all";
let dedupSearch = "";
let dedupFilter = "all";

// Preview & region modal state
let selected = null;
let autoMode = true;
let regions = [{...INITIAL_REGION}];
let regionIndex = 0;
let drawMode = null;
let drag = null;

// Dedup modal state
let dedupTarget = null;
let noteTarget = null;

function icon(name, classes = "") {
  const span = document.createElement("span");
  span.dataset.icon = name;
  if (classes) span.className = classes;
  fill(span);
  return span;
}

function fill(span) {
  span.setAttribute("aria-hidden", "true");
  span.innerHTML = `<svg viewBox="0 0 24 24" focusable="false">${icons[span.dataset.icon] || ""}</svg>`;
}

function el(tag, classes, text) {
  const node = document.createElement(tag);
  if (classes) node.className = classes;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function toast(message, type = "info") {
  const stack = $("toast-stack");
  const node = el("div", `toast ${type}`, message);
  stack.append(node);
  setTimeout(() => {
    node.style.opacity = "0";
    node.style.transition = "opacity .25s";
    setTimeout(() => node.remove(), 260);
  }, 3200);
}

function chinese(error) {
  const value = String(error || "");
  if (value.includes("No reliable subtitle was found automatically")) return "全画面自动检测未找到连续字幕，可切换到「手动框选区域」指定位置重试。";
  if (value.includes("No reliable bright caption")) return "没有找到可靠的浅色字幕，请缩小选区或换一段视频。";
  if (value.includes("subtitle detector is unavailable")) return "自动字幕检测未安装或文件损坏，请运行 tools/setup.ps1。";
  if (value.includes("TikTok is unavailable")) return "TikTok 未返回可用的公开视频，可能受地区或隐私限制，建议导入本地 MP4。";
  if (value.includes("eligible MP4 playback")) return "没有找到符合条件的 TikTok 播放源，请导入本地 MP4。";
  if (value.includes("short link did not resolve")) return "短链接未跳转到可用的 TikTok 单条视频。";
  if (value.includes("HTTPS TikTok")) return "请输入有效的 TikTok 单条视频链接或短链接。";
  if (value.includes("CUDA repair engine")) return "CUDA 修复引擎不可用，请检查服务器 GPU 环境。";
  if (value.includes("Queue limit")) return "队列已满，请等待部分任务完成。";
  if (value.includes("Upload capacity")) return "当前上传通道繁忙，请稍后重试。";
  if (value.includes("unreadable video or audio")) return "视频或音频数据不完整，无法导入。";
  if (value.includes("readable MP4")) return "无法读取该 MP4 文件。";
  if (value.includes("256 MiB")) return "视频不能超过 256 MB。";
  return value || "操作未能完成。";
}

async function api(url, init) {
  const response = await fetch(url, init);
  if (response.ok) return response.json();
  const body = await response.json().catch(() => ({}));
  let detail = `请求未完成（${response.status}）`;
  if (typeof body.detail === "string") {
    detail = body.detail;
  } else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
    detail = body.detail[0].msg;
  }
  throw new Error(chinese(detail));
}

function sendJson(method, url, data) {
  return api(url, {
    method,
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data),
  });
}

function fileUrl(job, download = false) {
  return `/api/files/${job.id}${download ? "?download=1" : ""}`;
}

function thumbUrl(job) {
  return `/api/thumbnails/${job.id}`;
}

function formatDuration(sec) {
  if (!Number.isFinite(sec) || sec <= 0) return "";
  const s = Math.round(sec);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function formatBytes(bytes) {
  if (!bytes) return "";
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.round(bytes / 1024)} KB`;
}

function formatDate(ts) {
  return new Date(ts * 1000).toLocaleString("zh-CN", {
    month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  });
}

function baseSourceName(job) {
  if (job.kind === "import" || !job.source.startsWith("https:")) return job.source;
  const parts = job.source.split("/");
  return parts[3]?.startsWith("@") ? `${parts[3]} / ${parts.at(-1)}` : "TikTok 视频";
}

function displayName(job) {
  return job.note ? job.note : baseSourceName(job);
}

function jobSpecs(job) {
  const parts = [];
  if (job.note) parts.push(baseSourceName(job));
  if (job.state === "ready" && job.info) {
    const {width, height, duration, bytes} = job.info;
    if (width && height) parts.push(`${width}×${height}`);
    if (duration) parts.push(`${Math.round(duration)}秒`);
    if (bytes) parts.push(formatBytes(bytes));
  } else {
    parts.push(LABELS[job.kind] || job.kind);
  }
  if (job.kind === "repair") {
    if (job.options?.auto) parts.push("全画面自动检测");
    else if (Array.isArray(job.options?.regions)) parts.push(`手动 ${job.options.regions.length} 个选区`);
    else if (job.options?.roi) parts.push("手动选区");
  } else if (job.kind === "dedup" && job.parent) {
    const parentJob = jobs.find((item) => item.id === job.parent);
    if (parentJob) {
      parts.push(parentJob.kind === "repair" ? "去字幕后去重" : "原视频直接去重");
    }
  }
  return parts.filter(Boolean).join(" · ");
}

function strategyLabels(options) {
  if (!options) return [];
  const tags = [];
  if (options.pip?.enabled) tags.push(`画中画 ${options.pip.opacity ?? 2}%`);
  if (options.frame_drop?.enabled) tags.push(`抽帧(1/${options.frame_drop.interval ?? 45})`);
  if (options.watermark?.enabled) tags.push("移动水印");
  if (options.sweep?.enabled) tags.push("扫光");
  if (options.transitions?.enabled) tags.push("叠化转场");
  if (options.sharpen?.enabled) tags.push(`清晰 ${options.sharpen.strength ?? 20}`);
  if (options.mirror?.enabled) tags.push("画面镜像");
  return tags;
}

function makeButton(label, iconName, onClick, classes = "", iconOnly = false) {
  const btn = el("button", iconOnly ? `icon-button ${classes}`.trim() : classes);
  btn.type = "button";
  if (iconOnly) {
    btn.title = label;
    btn.setAttribute("aria-label", label);
  }
  if (iconName) btn.append(icon(iconName));
  if (!iconOnly) btn.append(label);
  btn.addEventListener("click", onClick);
  return btn;
}

function makeDownloadLink(job, label = "下载", classes = "", iconOnly = true) {
  const a = el("a", iconOnly ? `button icon-button ${classes}`.trim() : `button ${classes}`.trim());
  a.href = fileUrl(job, true);
  a.title = label;
  a.setAttribute("aria-label", label);
  a.append(icon("download"));
  if (!iconOnly) a.append(label);
  return a;
}

function makeThumb(job) {
  const box = el("div", "thumb-box");
  if (job.state === "ready") {
    const img = el("img");
    img.src = thumbUrl(job);
    img.alt = "";
    img.loading = "lazy";
    img.addEventListener("error", () => {
      img.remove();
      box.append(icon("film"));
    });
    box.append(img);
    const dur = formatDuration(job.info?.duration);
    if (dur) box.append(el("span", "dur-tag", dur));
  } else {
    box.append(icon("film"));
  }
  return box;
}

function makeEmpty(title, subtitle, actionLabel = null, onAction = null) {
  const box = el("div", "empty-state");
  box.append(icon("inbox", "empty-icon"), el("strong", "", title), el("p", "", subtitle));
  if (actionLabel && onAction) {
    box.append(makeButton(actionLabel, "plus", onAction, "primary sm-btn"));
  }
  return box;
}

/* ===== View Switching ===== */
function switchView(view) {
  if (!VIEW_META[view]) return;
  activeView = view;
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  document.querySelectorAll(".view").forEach((sec) => {
    sec.hidden = sec.id !== `view-${view}`;
  });
  const [title, sub] = VIEW_META[view];
  $("view-title").textContent = title;
  $("view-subtitle").textContent = sub;
  renderActiveView();
  if (view === "team") refreshUpdateStatus();
}

function renderActiveView() {
  renderBadgesAndKpis();
  if (activeView === "overview") renderOverviewPipeline();
  else if (activeView === "assets") renderAssetsView();
  else if (activeView === "repair") renderRepairView();
  else if (activeView === "dedup") renderDedupView();
  else if (activeView === "team") renderTeamView();
}

/* ===== Profiles (方案 A: 免密选人/输名进入) ===== */
function renderProfileHeader() {
  if (currentProfile) {
    $("current-avatar").textContent = currentProfile.name.slice(0, 1).toUpperCase();
    $("current-avatar").style.background = currentProfile.color || "#0d7a5f";
    $("current-name").textContent = currentProfile.name;
  } else {
    $("current-avatar").textContent = "?";
    $("current-avatar").style.background = "#64748b";
    $("current-name").textContent = "选择成员身份";
  }
}

function renderProfileDialog() {
  const wrap = $("profile-existing-wrap");
  const grid = $("profile-picker-grid");
  wrap.hidden = allProfiles.length === 0;
  grid.replaceChildren();
  for (const prof of allProfiles) {
    const isCurrent = currentProfile?.id === prof.id;
    const card = el("button", `member-card ${isCurrent ? "current" : ""}`);
    card.type = "button";
    const av = el("span", "avatar", prof.name.slice(0, 1).toUpperCase());
    av.style.background = prof.color || "#0d7a5f";
    const meta = el("div", "member-card-meta");
    meta.append(
      el("strong", "", prof.name + (isCurrent ? "（当前）" : "")),
      el("small", "", `${prof.total_jobs || 0} 个任务 · ${prof.active_jobs || 0} 进行中`)
    );
    card.append(av, meta);
    card.addEventListener("click", () => chooseProfile(prof.id));
    grid.append(card);
  }
  const settingsWrap = $("profile-settings-wrap");
  settingsWrap.hidden = !currentProfile;
  if (currentProfile) {
    $("setting-name").value = currentProfile.name;
    $("setting-watermark").value = currentProfile.default_watermark || "";
  }
}

async function loadProfiles(promptIfMissing = false) {
  try {
    const data = await api("/api/profiles");
    currentProfile = data.current;
    allProfiles = data.profiles || [];
    renderProfileHeader();
    renderProfileDialog();
    if (promptIfMissing && !currentProfile) {
      openProfileDialog();
    }
  } catch {
    // non-fatal
  }
}

function openProfileDialog() {
  renderProfileDialog();
  $("profile-name-input").value = "";
  if (!$("profile-dialog").open) $("profile-dialog").showModal();
}

async function chooseProfile(profileId) {
  try {
    const data = await sendJson("POST", `/api/profiles/${profileId}/select`, {});
    currentProfile = data.current;
    allProfiles = data.profiles || [];
    renderProfileHeader();
    $("profile-dialog").close();
    jobsSignature = "";
    await Promise.all([refresh(), refreshStatus()]);
    toast(`已切换至工作区：${currentProfile.name}`, "success");
  } catch (err) {
    toast(err.message, "error");
  }
}

/* ===== Badges & KPIs ===== */
function renderBadgesAndKpis() {
  const sources = jobs.filter((j) => j.kind === "source" || j.kind === "import");
  const repairs = jobs.filter((j) => j.kind === "repair");
  const dedups = jobs.filter((j) => j.kind === "dedup");
  const activeRepair = repairs.filter((j) => j.state === "queued" || j.state === "running").length;
  const activeDedup = dedups.filter((j) => j.state === "queued" || j.state === "running").length;
  const activeSource = sources.filter((j) => j.state === "queued" || j.state === "running").length;
  const pendingDedup = repairs.filter((j) => j.state === "ready" && !(j.dedup_count > 0)).length;
  const readyDedup = dedups.filter((j) => j.state === "ready").length;

  $("badge-assets").textContent = String(sources.length);
  $("badge-repair").textContent = String(activeRepair || repairs.length);
  $("badge-repair").className = `nav-badge ${activeRepair ? "busy" : ""}`;
  $("badge-dedup").textContent = String(activeDedup || dedups.length);
  $("badge-dedup").className = `nav-badge ${activeDedup ? "dedup-busy" : ""}`;

  $("kpi-assets").textContent = String(sources.length);
  $("kpi-assets-sub").textContent = activeSource ? `${activeSource} 个下载中` : "下载与本地导入";
  $("kpi-active").textContent = String(activeSource + activeRepair + activeDedup);
  $("kpi-active-sub").textContent = `去字幕 ${activeRepair} · 二创去重 ${activeDedup}`;
  $("kpi-pending-dedup").textContent = String(pendingDedup);
  $("kpi-dedup-ready").textContent = String(readyDedup);
}

/* ===== Overview Pipeline ===== */
function renderOverviewPipeline() {
  const host = $("overview-pipeline");
  const sources = jobs.filter((j) => j.kind === "source" || j.kind === "import").slice(0, 6);
  if (!sources.length) {
    host.replaceChildren(makeEmpty(
      "还没有视频任务",
      "在上方粘贴 TikTok 链接或直接拖入本地 MP4，即可开始「去字幕 → 二创去重」流水线。"
    ));
    return;
  }
  const repairsByParent = new Map();
  for (const r of jobs.filter((j) => j.kind === "repair")) {
    if (!repairsByParent.has(r.parent)) repairsByParent.set(r.parent, r);
  }
  const dedupsByParent = new Map();
  for (const d of jobs.filter((j) => j.kind === "dedup")) {
    if (!dedupsByParent.has(d.parent)) dedupsByParent.set(d.parent, d);
  }

  const fragment = document.createDocumentFragment();
  for (const src of sources) {
    const rep = repairsByParent.get(src.id);
    const ded = (rep && dedupsByParent.get(rep.id)) || dedupsByParent.get(src.id);
    const skippedRepair = !rep && Boolean(ded);
    const row = el("div", "pipeline-row");

    const info = el("div", "job-info");
    info.append(makeThumb(src));
    const txt = el("div", "job-text");
    txt.append(el("span", "job-title", displayName(src)), el("span", "job-meta", `${jobSpecs(src)} · ${formatDate(src.created)}`));
    info.append(txt);

    const steps = el("div", "pipeline-steps");
    const s1 = el("span", `step-pill ${src.state === "ready" ? "done" : src.state === "running" ? "running" : ""}`,
      `① 原视频 · ${STATES[src.state]}`);
    const s2 = el("span", `step-pill ${rep?.state === "ready" ? "done" : rep && (rep.state === "running" || rep.state === "queued") ? "running" : skippedRepair ? "skipped" : ""}`,
      rep ? `② 去字幕 · ${STATES[rep.state]}${rep.state === "running" ? ` ${Math.round(rep.progress * 100)}%` : ""}` : (skippedRepair ? "② 去字幕 · 已跳过" : "② 去字幕 · 未开始"));
    const s3 = el("span", `step-pill ${ded?.state === "ready" ? "dedup-done" : ded && (ded.state === "running" || ded.state === "queued") ? "running" : ""}`,
      ded ? `③ 去重 · ${STATES[ded.state]}${ded.state === "running" ? ` ${Math.round(ded.progress * 100)}%` : ""}` : "③ 去重 · 未开始");
    steps.append(s1, el("span", "step-arrow", "→"), s2, el("span", "step-arrow", "→"), s3);

    const acts = el("div", "row-actions");
    if (ded?.state === "ready") {
      acts.append(makeButton("预览成片", "eye", () => showPreview(ded, false), "sm-btn"));
      acts.append(makeDownloadLink(ded, "下载成片", "dedup-btn sm-btn", false));
    } else if (rep?.state === "ready") {
      acts.append(makeButton("去重处理", "sparkles", () => openDedupModal(rep), "dedup-btn sm-btn"));
      acts.append(makeDownloadLink(rep, "下载去字幕版", "sm-btn", true));
    } else if (src.state === "ready") {
      acts.append(makeButton("去除字幕", "captions", () => showPreview(src, true), "primary sm-btn"));
      acts.append(makeButton("直接去重", "sparkles", () => openDedupModal(src), "dedup-btn sm-btn"));
    } else {
      acts.append(el("span", "toolbar-meta", STATES[src.state]));
    }

    row.append(info, steps, acts);
    fragment.append(row);
  }
  host.replaceChildren(fragment);
}

/* ===== View 2: Assets ===== */
function renderAssetsView() {
  const host = $("assets-container");
  const kw = assetsSearch.trim().toLowerCase();
  const list = jobs.filter((j) => {
    if (j.kind !== "source" && j.kind !== "import") return false;
    if (assetsFilter !== "all" && j.kind !== assetsFilter) return false;
    if (kw && !`${j.note} ${j.source}`.toLowerCase().includes(kw)) return false;
    return true;
  });

  if (!list.length) {
    host.replaceChildren(makeEmpty(
      kw ? "未找到匹配的原视频" : "素材库空空如也",
      kw ? "试试更换搜索关键词或重置来源筛选。" : "点击右上角导入本地 MP4，或返回工作台总览粘贴 TikTok 链接。",
      kw ? null : "去导入视频",
      () => switchView("overview")
    ));
    return;
  }

  if (assetsLayout === "grid") {
    const grid = el("div", "assets-grid");
    for (const job of list) {
      const card = el("article", "asset-card");
      const cover = el("div", "asset-cover");
      if (job.state === "ready") {
        const img = el("img");
        img.src = thumbUrl(job);
        img.alt = "";
        img.loading = "lazy";
        img.addEventListener("error", () => { img.remove(); cover.append(icon("film")); });
        cover.append(img);
      } else {
        cover.append(icon("film"));
      }
      const topBadges = el("div", "asset-cover-badges");
      topBadges.append(el("span", "cover-pill", job.kind === "source" ? "TikTok" : "本地 MP4"));
      topBadges.append(el("span", `state-pill ${job.state}`, STATES[job.state] + (job.state === "running" && job.progress > 0 ? ` ${Math.round(job.progress * 100)}%` : "")));
      cover.append(topBadges);
      const dur = formatDuration(job.info?.duration);
      if (dur) {
        const bottom = el("div", "asset-cover-bottom");
        bottom.append(el("span", "cover-pill", dur));
        cover.append(bottom);
      }

      const body = el("div", "asset-body");
      const titleRow = el("div", "job-title-row");
      titleRow.append(el("span", "job-title", displayName(job)));
      if (job.dedup_count > 0) {
        titleRow.append(el("span", "dedup-done-badge", `已去重 ×${job.dedup_count}`));
      }
      titleRow.append(makeButton("修改备注", "edit", () => openNoteModal(job), "edit-note-btn", true));
      body.append(titleRow, el("span", "job-meta", `${jobSpecs(job)} · ${formatDate(job.created)}`));
      if (job.error) body.append(el("div", "job-error-bar", chinese(job.error)));

      const acts = el("div", "asset-actions");
      if (job.state === "ready") {
        acts.classList.add("asset-actions-ready");
        const primaryRow = el("div", "asset-primary-actions");
        primaryRow.append(
          makeButton("去除字幕", "captions", () => showPreview(job, true), "primary sm-btn"),
          makeButton("直接去重", "sparkles", () => openDedupModal(job), "dedup-btn sm-btn")
        );
        const utilRow = el("div", "asset-utility-actions");
        const dl = makeDownloadLink(job, "下载", "secondary sm-btn", false);
        dl.title = "下载原片";
        utilRow.append(
          makeButton("预览", "eye", () => showPreview(job, false), "secondary sm-btn"),
          dl,
          makeButton("删除", "trash", (e) => deleteJob(e, job), "danger-btn", true)
        );
        acts.append(primaryRow, utilRow);
      } else if (job.state === "queued" || job.state === "running") {
        acts.append(makeButton("取消下载", "x", (e) => changeJob(e, job, "cancel"), "sm-btn"));
      } else {
        acts.append(makeButton("重试", "refresh", (e) => changeJob(e, job, "retry"), "sm-btn"));
        acts.append(makeButton("删除", "trash", (e) => deleteJob(e, job), "danger-btn", true));
      }
      body.append(acts);
      card.append(cover, body);
      grid.append(card);
    }
    host.replaceChildren(grid);
  } else {
    const panel = el("div", "panel table-panel");
    const head = el("div", "table-head asset-list-cols");
    head.append(el("span", "", "视频素材"), el("span", "", "状态"), el("span", "", "导入时间"), el("span", "align-right", "操作"));
    panel.append(head);
    for (const job of list) {
      panel.append(buildTableRow(job, "asset-list-cols"));
    }
    host.replaceChildren(panel);
  }
}

/* ===== Shared Status Cell & Table Row Builder ===== */
function buildStatusCell(job) {
  const col = el("div", "job-status-col");
  const pct = job.state === "running" && job.progress > 0 ? ` ${Math.round(job.progress * 100)}%` : "";
  col.append(el("span", `state-pill ${job.state}`, STATES[job.state] + pct));
  if (job.state === "queued" && job.queue_position) {
    const aheadText = job.queue_ahead > 0 ? ` · 前方 ${job.queue_ahead} 个` : "";
    col.append(el("span", "queue-rank-tag", `全局第 ${job.queue_position} 位${aheadText}`));
  }
  if (job.state === "running") {
    const bar = el("div", `progress-mini ${job.kind === "dedup" ? "dedup" : ""}`);
    const fillBar = el("span");
    fillBar.style.width = `${Math.max(4, Math.round((job.progress || 0) * 100))}%`;
    bar.append(fillBar);
    col.append(bar);
  }
  return col;
}

function buildTableRow(job, colClass) {
  const row = el("article", `job-row ${colClass} job`);
  row.dataset.id = job.id;

  const info = el("div", "job-info");
  info.append(makeThumb(job));
  const txt = el("div", "job-text");
  const titleRow = el("div", "job-title-row");
  titleRow.append(el("span", "job-title", displayName(job)));
  if ((job.kind === "repair" || job.kind === "source" || job.kind === "import") && job.dedup_count > 0) {
    titleRow.append(el("span", "dedup-done-badge", `已去重 ×${job.dedup_count}`));
  }
  titleRow.append(makeButton("修改备注", "edit", () => openNoteModal(job), "edit-note-btn", true));
  txt.append(titleRow, el("span", "job-meta", jobSpecs(job)));

  if (job.kind === "dedup") {
    const tags = strategyLabels(job.options);
    if (tags.length) {
      const tagWrap = el("div", "strategy-tags");
      for (const t of tags) tagWrap.append(el("span", "strategy-tag", t));
      txt.append(tagWrap);
    }
  }
  info.append(txt);

  const acts = el("div", "row-actions");
  if (job.state === "ready") {
    if (job.kind === "source" || job.kind === "import") {
      acts.append(makeButton("去除字幕", "captions", () => showPreview(job, true), "primary sm-btn"));
      acts.append(makeButton("直接去重", "sparkles", () => openDedupModal(job), "dedup-btn sm-btn"));
    } else if (job.kind === "repair") {
      acts.append(makeButton("去重处理", "sparkles", () => openDedupModal(job), "dedup-btn sm-btn"));
    } else if (job.kind === "dedup") {
      acts.append(makeDownloadLink(job, "下载成片", "dedup-btn sm-btn", false));
      const parentJob = jobs.find((item) => item.id === job.parent);
      if (parentJob?.state === "ready") {
        acts.append(makeButton("调参重跑", "refresh", () => openDedupModal(parentJob, job.options), "sm-btn"));
      }
    }
    acts.append(makeButton("预览", "eye", () => showPreview(job, false), "", true));
    if (job.kind !== "dedup") acts.append(makeDownloadLink(job, "下载"));
    acts.append(makeButton("删除", "trash", (e) => deleteJob(e, job), "danger-btn", true));
  } else if (job.state === "queued" || job.state === "running") {
    acts.append(makeButton("取消", "x", (e) => changeJob(e, job, "cancel"), "sm-btn"));
  } else {
    acts.append(makeButton("重试", "refresh", (e) => changeJob(e, job, "retry"), "sm-btn"));
    if (job.kind === "repair" && job.parent) {
      const original = jobs.find((item) => item.id === job.parent);
      if (original?.state === "ready") {
        acts.append(makeButton("重选区域", null, () => showPreview(original, true, job.options.auto ? null : (job.options.regions || job.options.roi)), "sm-btn"));
      }
    }
    if (job.kind === "dedup" && job.parent) {
      const original = jobs.find((item) => item.id === job.parent);
      if (original?.state === "ready") {
        acts.append(makeButton("调参重试", null, () => openDedupModal(original, job.options), "sm-btn"));
      }
    }
    acts.append(makeButton("删除", "trash", (e) => deleteJob(e, job), "danger-btn", true));
  }

  row.append(info, buildStatusCell(job), el("time", "job-time", formatDate(job.created)), acts);
  if (job.error) row.append(el("div", "job-error-bar", chinese(job.error)));
  return row;
}

function filterByState(list, filter, search) {
  const kw = search.trim().toLowerCase();
  return list.filter((j) => {
    if (filter === "active" && j.state !== "queued" && j.state !== "running") return false;
    if (filter === "ready" && j.state !== "ready") return false;
    if (filter === "failed" && j.state !== "failed" && j.state !== "cancelled") return false;
    if (kw && !`${j.note} ${j.source}`.toLowerCase().includes(kw)) return false;
    return true;
  });
}

/* ===== View 3: Repair Queue ===== */
function renderRepairView() {
  const all = jobs.filter((j) => j.kind === "repair");
  const active = all.filter((j) => j.state === "queued" || j.state === "running").length;
  $("repair-summary").textContent = active ? `${active} 个处理/排队中 · 共 ${all.length} 条` : `共 ${all.length} 条去字幕记录`;
  const list = filterByState(all, repairFilter, repairSearch);
  const host = $("repair-list");
  if (!list.length) {
    host.replaceChildren(makeEmpty(
      all.length ? "当前筛选下无去字幕任务" : "暂无去字幕任务",
      all.length ? "尝试切换状态筛选或清空搜索词。" : "请先在「原视频素材库」中选择已就绪的视频点击「去除字幕」。",
      all.length ? null : "前往原视频素材库",
      () => switchView("assets")
    ));
    return;
  }
  const frag = document.createDocumentFragment();
  for (const job of list) frag.append(buildTableRow(job, "repair-cols"));
  host.replaceChildren(frag);
}

/* ===== View 4: Dedup Queue ===== */
function renderDedupView() {
  const all = jobs.filter((j) => j.kind === "dedup");
  const active = all.filter((j) => j.state === "queued" || j.state === "running").length;
  $("dedup-summary").textContent = active ? `${active} 个去重处理中 · 共 ${all.length} 条` : `共 ${all.length} 条二创去重记录`;
  const list = filterByState(all, dedupFilter, dedupSearch);
  const host = $("dedup-list");
  if (!list.length) {
    host.replaceChildren(makeEmpty(
      all.length ? "当前筛选下无去重任务" : "暂无二创去重任务",
      all.length ? "尝试切换状态筛选或清空搜索词。" : "可在「原视频素材库」点击「直接去重」，或在「去字幕队列」对已完成视频点击「去重处理」。",
      all.length ? null : "前往原视频素材库",
      () => switchView("assets")
    ));
    return;
  }
  const frag = document.createDocumentFragment();
  for (const job of list) frag.append(buildTableRow(job, "dedup-cols"));
  host.replaceChildren(frag);
}

/* ===== View 5: Team & Queue Monitor + GPU Concurrency ===== */
function renderGpuControlPanel() {
  const cuda = statusData?.cuda || {};
  const conc = statusData?.concurrency || {
    mode: "auto", manual_concurrency: 1, pipeline_overlap: true,
    recommended_gpu: 1, effective_gpu_limit: 1, effective_pipeline_limit: 2,
    active_gpu: 0, active_pipeline: 0, dedup_workers: 2,
  };
  $("gpu-card-name").textContent = cuda.device || "GPU 显存与算力监测";
  $("gpu-card-engine").textContent = cuda.ready
    ? `${cuda.engine || "CUDA 引擎"} · 按显存动态评估安全并发`
    : "CUDA 推理引擎当前未就绪";
  $("gpu-rec-badge").textContent = `硬件推荐并发 ${conc.recommended_gpu}`;

  const totalMb = cuda.total_mb || 0;
  const usedMb = cuda.used_mb || 0;
  const freeMb = cuda.free_mb || 0;
  if (totalMb > 0) {
    const pct = Math.min(100, Math.round((usedMb / totalMb) * 100));
    $("vram-text").textContent = `${(usedMb / 1024).toFixed(1)} / ${(totalMb / 1024).toFixed(1)} GB (${pct}%)`;
    $("vram-free-text").textContent = `实时空闲显存 ${(freeMb / 1024).toFixed(1)} GB`;
    const bar = $("vram-fill");
    bar.style.width = `${pct}%`;
    bar.className = `vram-fill ${pct >= 85 ? "danger" : pct >= 65 ? "warn" : ""}`;
  } else {
    $("vram-text").textContent = cuda.ready ? "显存信息读取中" : "无可用 GPU";
    $("vram-free-text").textContent = "空闲显存 --";
    $("vram-fill").style.width = "0%";
  }
  $("gpu-slots-text").textContent = `GPU 推理 ${conc.active_gpu}/${conc.effective_gpu_limit} · 流水线 ${conc.active_pipeline}/${conc.effective_pipeline_limit}`;

  $("conc-mode-group").querySelectorAll("button[data-mode]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.mode === conc.mode);
  });
  $("conc-manual-row").hidden = conc.mode !== "manual";
  $("conc-manual-group").querySelectorAll("button[data-val]").forEach((btn) => {
    btn.classList.toggle("active", Number(btn.dataset.val) === conc.manual_concurrency);
  });
  const warn = $("conc-oom-warn");
  if (conc.mode === "manual" && conc.manual_concurrency > conc.recommended_gpu) {
    warn.hidden = false;
    const totalGb = totalMb ? `${(totalMb / 1024).toFixed(0)} GB` : "当前";
    warn.textContent = `提示：${totalGb} 显存推荐 GPU 并发为 ${conc.recommended_gpu}，手动设为 ${conc.manual_concurrency} 可能触发显存溢出 (CUDA OOM)。`;
  } else {
    warn.hidden = true;
  }
  $("conc-overlap-toggle").checked = Boolean(conc.pipeline_overlap);
  $("conc-dedup-group").querySelectorAll("button[data-val]").forEach((btn) => {
    btn.classList.toggle("active", Number(btn.dataset.val) === conc.dedup_workers);
  });
}

async function patchConcurrency(patch) {
  try {
    const res = await sendJson("PATCH", "/api/system/concurrency", patch);
    if (statusData) {
      statusData.concurrency = res.concurrency;
      statusData.cuda = res.cuda;
    }
    await refreshStatus();
    toast("动态并发策略已更新并立即生效", "success");
  } catch (err) {
    toast(err.message, "error");
  }
}

function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(text);
  }
  return new Promise((resolve, reject) => {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    try {
      const ok = document.execCommand("copy");
      ta.remove();
      ok ? resolve() : reject(new Error("复制失败"));
    } catch (err) {
      ta.remove();
      reject(err);
    }
  });
}

function renderServerUpdatePanel() {
  const data = updateData;
  if (!data) return;

  const ver = data.version || statusData?.version || "1.0.0";
  const modeText = data.supervised
    ? (data.in_docker ? "Docker 守护托管模式（支持网页一键热更新与自动回滚）" : "守护托管模式（支持一键热更新与自动回滚）")
    : "手动启动模式（请用 Docker 或「启动去字幕服务端.bat」启用自动重启）";
  $("server-version-meta").textContent = `当前版本 v${ver} · ${modeText}`;
  $("rail-version-text").textContent = `v${ver}`;

  const urls = Array.isArray(data.lan_urls) && data.lan_urls.length
    ? data.lan_urls
    : [`http://${window.location.hostname}:${data.port || window.location.port || 8765}`];
  const urlsBox = $("lan-urls-list");
  urlsBox.replaceChildren();
  for (const url of urls) {
    urlsBox.append(el("code", "lan-url-chip", url));
  }
  $("btn-copy-lan-url").dataset.url = urls[0] || window.location.origin;

  const admin = data.admin || {is_local: false, is_admin: false, password_configured: false, env_password_locked: false};
  const pill = $("admin-status-pill");
  if (admin.is_local) {
    pill.textContent = "本机管理员（免密）";
    pill.className = "admin-pill authorized";
  } else if (admin.is_admin) {
    pill.textContent = "已解锁管理员";
    pill.className = "admin-pill authorized";
  } else {
    pill.textContent = "局域网访客（仅查看）";
    pill.className = "admin-pill";
  }
  $("btn-admin-unlock").hidden = admin.is_admin;
  $("btn-admin-password").hidden = !admin.is_admin || admin.env_password_locked;
  $("btn-admin-password").textContent = admin.password_configured ? "修改局域网口令" : "设置局域网口令";
  $("btn-admin-logout").hidden = admin.is_local || !admin.is_admin;

  $("update-admin-wrap").hidden = !admin.is_admin;
  $("update-guest-hint").hidden = admin.is_admin;
  if (!admin.is_admin) {
    $("update-guest-hint").textContent = data.in_docker && !admin.password_configured
      ? "当前为 Docker 部署且尚未配置管理员口令。请在宿主机 .env 或 docker-compose.yml 中设置 QUZIMU_ADMIN_PASSWORD 并重启容器，即可在网页解锁并一键更新。"
      : "当前为局域网访客视图。如需检查更新、上传离线更新包或调整算力并发，请在服务器本机打开页面或点击右上角「管理员解锁」。";
  }

  const last = data.last_result;
  const lastBanner = $("update-last-banner");
  if (last && last.message) {
    lastBanner.hidden = false;
    lastBanner.textContent = last.message;
    lastBanner.className = `update-notice ${last.status === "updated" ? "success" : last.status === "rolled_back" ? "warn" : "error"}`;
  } else {
    lastBanner.hidden = true;
  }

  if (admin.is_admin && data.config) {
    const cfg = data.config;
    const form = $("update-config-form");
    if (form.hidden) {
      $("cfg-github-repo").value = cfg.github_repo || "";
      $("cfg-github-proxy").value = cfg.github_proxy || "";
      $("cfg-manifest-url").value = cfg.manifest_url || "";
      $("cfg-pypi-index").value = cfg.pypi_index || "";
    }
  }

  const box = $("update-result-box");
  const pending = data.pending;
  const latest = data.latest;
  if (pending && (pending.state === "draining" || pending.state === "restarting" || pending.state === "staged_manual")) {
    box.hidden = false;
    box.className = "update-result-box has-update";
    if (pending.state === "draining") {
      $("update-result-title").textContent = `准备升级至 v${pending.target_version || ver}（等待当前任务完成）`;
      $("update-result-meta").textContent = `当前仍有 ${data.running_jobs || 0} 个任务运行中，已暂停接收新任务，完成后将自动切换并重启。`;
      $("btn-apply-update").hidden = true;
      $("btn-force-update").hidden = false;
      $("btn-cancel-update").hidden = false;
    } else if (pending.state === "restarting") {
      $("update-result-title").textContent = `正在切换至 v${pending.target_version || ver} 并重启…`;
      $("update-result-meta").textContent = "服务正在重启，页面将在恢复后自动刷新。";
      $("btn-apply-update").hidden = true;
      $("btn-force-update").hidden = true;
      $("btn-cancel-update").hidden = true;
    } else {
      $("update-result-title").textContent = `已暂存 v${pending.target_version}`;
      $("update-result-meta").textContent = "当前未运行在守护托管模式下，请使用「启动去字幕服务端.bat」启动以支持一键热重启。";
      $("btn-apply-update").hidden = true;
      $("btn-force-update").hidden = true;
      $("btn-cancel-update").hidden = false;
    }
    $("update-result-notes").hidden = true;
  } else if (latest) {
    box.hidden = false;
    box.className = `update-result-box ${latest.has_update ? "has-update" : ""}`;
    if (latest.has_update) {
      $("update-result-title").textContent = `发现新版本 v${latest.version}`;
      $("update-result-meta").textContent = `当前版本 v${ver} · 来源：${latest.source === "manifest" ? "自定义更新源" : latest.repo || "GitHub Releases"}${latest.published_at ? ` · 发布于 ${latest.published_at.slice(0, 10)}` : ""}`;
      $("btn-apply-update").hidden = false;
      $("btn-apply-update").textContent = "一键更新并重启";
    } else {
      $("update-result-title").textContent = `当前已是最新版本（v${ver}）`;
      $("update-result-meta").textContent = `远端最新版本：v${latest.version}（无需更新，也可手动重新部署）`;
      $("btn-apply-update").hidden = false;
      $("btn-apply-update").textContent = "重新安装此版本";
    }
    $("btn-force-update").hidden = true;
    $("btn-cancel-update").hidden = true;
    if (latest.notes) {
      $("update-result-notes").hidden = false;
      $("update-result-notes").textContent = latest.notes;
    } else {
      $("update-result-notes").hidden = true;
    }
  } else {
    box.hidden = true;
  }
}

async function refreshUpdateStatus() {
  try {
    updateData = await api("/api/system/update");
    if (activeView === "team") renderServerUpdatePanel();
  } catch {}
}

function beginReconnectWatch(targetVersion) {
  if (restartingForUpdate) return;
  restartingForUpdate = true;
  const banner = $("maintenance-banner");
  banner.hidden = false;
  banner.textContent = targetVersion
    ? `服务端正在升级至 v${targetVersion} 并重启，请稍候，恢复后页面将自动刷新…`
    : "服务端正在重启，请稍候，恢复后页面将自动刷新…";

  let sawDisconnect = false;
  const startedAt = Date.now();
  const timer = setInterval(async () => {
    try {
      const resp = await fetch("/api/health", {cache: "no-store"});
      if (resp.ok) {
        const info = await resp.json();
        const versionChanged = currentAppVersion && info.version && info.version !== currentAppVersion;
        if (info.ok && (sawDisconnect || versionChanged || Date.now() - startedAt > 5000)) {
          clearInterval(timer);
          window.location.reload();
        }
      } else {
        sawDisconnect = true;
      }
    } catch {
      sawDisconnect = true;
    }
  }, 1200);
}

function uploadUpdateZip(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".zip")) {
    toast("请选择 .zip 格式的更新包", "error");
    return;
  }
  const btn = $("btn-upload-update");
  btn.disabled = true;
  toast(`正在上传并校验更新包：${file.name}…`, "info");
  const xhr = new XMLHttpRequest();
  xhr.open("POST", `/api/system/update/upload?name=${encodeURIComponent(file.name)}`);
  xhr.addEventListener("load", async () => {
    btn.disabled = false;
    let body = {};
    try { body = JSON.parse(xhr.responseText); } catch {}
    if (xhr.status >= 200 && xhr.status < 300) {
      toast(body.message || "更新包已生效", "success");
      await refreshUpdateStatus();
      if (body.status === "restarting") beginReconnectWatch(body.target_version);
    } else {
      toast(chinese(body.detail || `上传失败（${xhr.status}）`), "error");
    }
  });
  xhr.addEventListener("error", () => {
    btn.disabled = false;
    toast("网络异常，更新包上传中断。", "error");
  });
  xhr.send(file);
}

function renderTeamView() {
  renderGpuControlPanel();
  renderServerUpdatePanel();
  const team = statusData?.team;
  if (!team) return;
  $("team-today-done").textContent = String(team.today_done || 0);

  const specs = [
    {key: "repair", title: "GPU 去字幕通道", desc: "CUDA 深度学习推理", color: "teal"},
    {key: "dedup", title: "CPU 二创去重通道", desc: "FFmpeg 独立二次队列", color: "violet"},
    {key: "source", title: "视频下载通道", desc: "TikTok 链接解析下载", color: "blue"},
  ];
  const chGrid = $("team-channels");
  chGrid.replaceChildren();
  for (const sp of specs) {
    const ch = team.channels?.[sp.key] || {running: 0, queued: 0, workers: 1, items: []};
    const card = el("div", "channel-card");
    const head = el("div", "channel-head");
    head.append(el("strong", "", sp.title), el("span", "channel-cap", `并发 ${ch.running}/${ch.workers}`));
    const stats = el("div", "channel-stats");
    const s1 = el("div", "channel-stat");
    s1.append(el("strong", "", String(ch.running)), el("small", "", "正在运行"));
    const s2 = el("div", "channel-stat");
    s2.append(el("strong", "", String(ch.queued)), el("small", "", "排队等待"));
    stats.append(s1, s2);
    card.append(head, stats);

    const itemsBox = el("div", "channel-items");
    if (!ch.items?.length) {
      itemsBox.append(el("p", "job-meta", "当前通道空闲，提交任务可立即执行。"));
    } else {
      for (const item of ch.items.slice(0, 8)) {
        const row = el("div", `channel-item ${item.is_mine ? "mine" : ""}`);
        const av = el("span", "avatar", (item.owner_name || "?").slice(0, 1).toUpperCase());
        av.style.background = item.owner_color || "#64748b";
        const info = el("div", "channel-item-info");
        const whoText = item.owner_name + (item.is_mine ? "（我）" : "");
        const statusText = item.state === "running"
          ? `处理中 · ${Math.round((item.progress || 0) * 100)}%`
          : `排队第 ${item.queue_position || "-"} 位`;
        info.append(el("strong", "", whoText), el("small", "", statusText));
        row.append(av, info, el("span", `state-pill ${item.state}`, STATES[item.state]));
        itemsBox.append(row);
      }
    }
    card.append(itemsBox);
    chGrid.append(card);
  }

  const memBox = $("team-members");
  memBox.replaceChildren();
  const members = team.members || [];
  if (!members.length) {
    memBox.append(el("p", "job-meta", "尚无已登记成员，点击右上角「新增/切换成员」创建工作区。"));
  } else {
    for (const m of members) {
      const isMe = currentProfile?.id === m.id;
      const card = el("button", `member-card ${isMe ? "current" : ""}`);
      card.type = "button";
      const av = el("span", "avatar avatar-lg", m.name.slice(0, 1).toUpperCase());
      av.style.background = m.color || "#0d7a5f";
      const meta = el("div", "member-card-meta");
      meta.append(
        el("strong", "", m.name + (isMe ? "（当前）" : "")),
        el("small", "", `进行中 ${m.active_jobs || 0} · 已完成 ${m.ready_jobs || 0} · 共 ${m.total_jobs || 0}`)
      );
      card.append(av, meta);
      card.addEventListener("click", () => {
        if (!isMe) chooseProfile(m.id);
      });
      memBox.append(card);
    }
  }
}

/* ===== Data Refresh Loops ===== */
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    const incoming = await api("/api/jobs");
    const sig = JSON.stringify(incoming);
    if (sig !== jobsSignature) {
      jobs = incoming;
      jobsSignature = sig;
      renderActiveView();
    }
    $("connection").hidden = true;
  } catch (err) {
    $("connection").hidden = false;
    $("connection").textContent = `服务连接异常：${err.message}`;
  } finally {
    refreshing = false;
  }
}

async function refreshStatus() {
  try {
    const info = await api("/api/status");
    statusData = info;
    if (info.version) {
      if (!currentAppVersion) currentAppVersion = info.version;
      $("rail-version-text").textContent = `v${info.version}`;
    }
    const maint = $("maintenance-banner");
    if (!restartingForUpdate) {
      if (info.draining) {
        const targetVer = info.pending_update?.target_version;
        maint.hidden = false;
        maint.textContent = targetVer
          ? `服务端即将升级至 v${targetVer}（正在等待当前任务完成后自动重启，期间暂不开始新排队任务）。`
          : "服务端即将重启维护，正在等待当前任务完成…";
      } else {
        maint.hidden = true;
      }
    }
    cudaReady = Boolean(info.cuda?.ready);
    $("device-title").textContent = cudaReady
      ? (info.subtitle_detector?.ready ? "CUDA 可用" : "字幕检测未就绪")
      : "CUDA 未就绪";
    $("device-detail").textContent = info.cuda?.device || "去字幕修复暂不可用";
    $("device-dot").className = `dot ${cudaReady ? "ready" : "offline"}`;
    const totalMb = info.cuda?.total_mb || 0;
    const usedMb = info.cuda?.used_mb || 0;
    $("device-vram").textContent = totalMb > 0
      ? `显存 ${(usedMb / 1024).toFixed(1)} / ${(totalMb / 1024).toFixed(1)} GB`
      : "";

    const ch = info.team?.channels || {};
    const conc = info.concurrency || {};
    const repCh = ch.repair || {running: 0, queued: 0, workers: 1};
    const dedCh = ch.dedup || {running: 0, queued: 0, workers: 2};
    const srcCh = ch.source || {running: 0, queued: 0, workers: 2};
    const gpuLim = conc.effective_gpu_limit || 1;
    const pipeLim = conc.effective_pipeline_limit || repCh.workers;
    $("mini-gpu").textContent = conc.pipeline_overlap
      ? `GPU ${conc.active_gpu ?? repCh.running}/${gpuLim} · 流水线 ${pipeLim}`
      : `GPU 去字幕 ${repCh.running}/${gpuLim}${repCh.queued ? ` (+${repCh.queued})` : ""}`;
    $("mini-cpu").textContent = `CPU 去重 ${dedCh.running}/${dedCh.workers}${dedCh.queued ? ` (+${dedCh.queued})` : ""}`;

    const totalGlobalActive = repCh.running + repCh.queued + dedCh.running + dedCh.queued + srcCh.running + srcCh.queued;
    $("badge-team").textContent = String(totalGlobalActive);
    $("badge-team").className = `nav-badge ${totalGlobalActive ? "busy" : ""}`;

    const pill = $("global-queue-pill");
    pill.classList.toggle("busy", totalGlobalActive > 0);
    if (totalGlobalActive === 0) {
      $("global-queue-text").textContent = "全站算力空闲";
    } else {
      const parts = [];
      if (repCh.running + repCh.queued > 0) parts.push(`GPU ${repCh.running}运行/${repCh.queued}排队`);
      if (dedCh.running + dedCh.queued > 0) parts.push(`去重 ${dedCh.running}运行/${dedCh.queued}排队`);
      if (!parts.length) parts.push(`下载 ${srcCh.running + srcCh.queued}进行中`);
      $("global-queue-text").textContent = parts.join(" · ");
    }
    if (activeView === "team") {
      renderTeamView();
      refreshUpdateStatus();
    }
  } catch {
    $("device-title").textContent = "服务未连接";
    $("device-dot").className = "dot offline";
    if (statusData?.draining && !restartingForUpdate) {
      beginReconnectWatch(statusData?.pending_update?.target_version);
    }
  }
}

/* ===== Job Actions ===== */
async function changeJob(event, job, action) {
  const control = event.currentTarget;
  control.disabled = true;
  try {
    await sendJson("POST", `/api/jobs/${job.id}/${action}`, {});
    toast(action === "cancel" ? "任务已取消" : "已重新加入队列", "success");
    await Promise.all([refresh(), refreshStatus()]);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    control.disabled = false;
  }
}

async function deleteJob(event, job) {
  const control = event.currentTarget;
  control.disabled = true;
  try {
    await api(`/api/jobs/${job.id}`, {method: "DELETE"});
    toast("任务及关联文件已删除", "success");
    await Promise.all([refresh(), refreshStatus()]);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    control.disabled = false;
  }
}

/* ===== Upload with XHR Progress ===== */
function uploadFile(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".mp4")) {
    toast("请选择 MP4 格式的视频文件", "error");
    return;
  }
  const noteVal = $("import-note").value.trim();
  const progWrap = $("upload-progress");
  const progBar = $("upload-progress-bar");
  const progPct = $("upload-progress-pct");
  $("upload-progress-name").textContent = `正在上传：${file.name}`;
  progWrap.hidden = false;
  progBar.style.width = "0%";
  progPct.textContent = "0%";

  const xhr = new XMLHttpRequest();
  const url = `/api/imports?name=${encodeURIComponent(file.name)}&note=${encodeURIComponent(noteVal)}`;
  xhr.open("POST", url);
  xhr.upload.addEventListener("progress", (e) => {
    if (e.lengthComputable) {
      const pct = Math.min(99, Math.round((e.loaded / e.total) * 100));
      progBar.style.width = `${pct}%`;
      progPct.textContent = `${pct}%`;
    }
  });
  xhr.addEventListener("load", async () => {
    progWrap.hidden = true;
    if (xhr.status >= 200 && xhr.status < 300) {
      $("import-note").value = "";
      toast("已导入本地视频，封面生成完成！", "success");
      await Promise.all([refresh(), refreshStatus()]);
    } else {
      let msg = `导入失败（${xhr.status}）`;
      try {
        const body = JSON.parse(xhr.responseText);
        if (typeof body.detail === "string") msg = chinese(body.detail);
      } catch {}
      toast(msg, "error");
    }
  });
  xhr.addEventListener("error", () => {
    progWrap.hidden = true;
    toast("网络异常，视频上传中断。", "error");
  });
  xhr.send(file);
}

/* ===== Dedup Configuration Modal (7 Techniques) ===== */
async function loadDedupPresets() {
  try {
    const data = await api("/api/dedup/defaults");
    const sel = $("opt-pip-preset");
    if (Array.isArray(data.pip_presets) && data.pip_presets.length) {
      sel.replaceChildren();
      for (const p of data.pip_presets) {
        const opt = el("option", "", p.label);
        opt.value = p.id;
        sel.append(opt);
      }
    }
  } catch {}
}

function applyDedupFormState(opts) {
  $("opt-pip-enabled").checked = Boolean(opts.pip?.enabled);
  $("opt-pip-opacity").value = String(opts.pip?.opacity ?? 2);
  $("opt-pip-preset").value = opts.pip?.preset || "auto";

  $("opt-fd-enabled").checked = Boolean(opts.frame_drop?.enabled);
  $("opt-fd-interval").value = String(opts.frame_drop?.interval ?? 45);

  $("opt-wm-enabled").checked = Boolean(opts.watermark?.enabled);
  const defaultWm = currentProfile?.default_watermark || (currentProfile ? `@${currentProfile.name}` : "@小白学剪辑");
  $("opt-wm-text").value = opts.watermark?.text || defaultWm;
  $("opt-wm-opacity").value = String(opts.watermark?.opacity ?? 20);
  $("opt-wm-direction").value = opts.watermark?.direction || "tl_br";

  $("opt-sweep-enabled").checked = Boolean(opts.sweep?.enabled);
  $("opt-sweep-interval").value = String(opts.sweep?.interval ?? 4.0);
  $("opt-sweep-intensity").value = String(opts.sweep?.intensity ?? 30);

  $("opt-trans-enabled").checked = Boolean(opts.transitions?.enabled);
  $("opt-trans-interval").value = String(opts.transitions?.interval ?? 5.0);
  $("opt-trans-duration").value = String(opts.transitions?.duration ?? 0.12);

  $("opt-sharpen-enabled").checked = Boolean(opts.sharpen?.enabled);
  $("opt-sharpen-strength").value = String(opts.sharpen?.strength ?? 20);

  $("opt-mirror-enabled").checked = Boolean(opts.mirror?.enabled);
  syncDedupUI();
}

function defaultDedupState() {
  return {
    pip: {enabled: true, opacity: 2, preset: "auto"},
    frame_drop: {enabled: true, interval: 45},
    watermark: {enabled: false, text: "", opacity: 20, size: 28, direction: "tl_br"},
    sweep: {enabled: false, interval: 4.0, intensity: 30},
    transitions: {enabled: true, interval: 5.0, duration: 0.12},
    sharpen: {enabled: true, strength: 20},
    mirror: {enabled: false},
  };
}

function readDedupFormPayload() {
  return {
    pip: {
      enabled: $("opt-pip-enabled").checked,
      opacity: Number($("opt-pip-opacity").value),
      preset: $("opt-pip-preset").value || "auto",
    },
    frame_drop: {
      enabled: $("opt-fd-enabled").checked,
      interval: Number($("opt-fd-interval").value),
    },
    watermark: {
      enabled: $("opt-wm-enabled").checked,
      text: $("opt-wm-text").value.trim(),
      opacity: Number($("opt-wm-opacity").value),
      size: 28,
      direction: $("opt-wm-direction").value,
    },
    sweep: {
      enabled: $("opt-sweep-enabled").checked,
      interval: Number($("opt-sweep-interval").value),
      intensity: Number($("opt-sweep-intensity").value),
    },
    transitions: {
      enabled: $("opt-trans-enabled").checked,
      interval: Number($("opt-trans-interval").value),
      duration: Number($("opt-trans-duration").value),
    },
    sharpen: {
      enabled: $("opt-sharpen-enabled").checked,
      strength: Number($("opt-sharpen-strength").value),
    },
    mirror: {
      enabled: $("opt-mirror-enabled").checked,
    },
  };
}

function syncDedupUI() {
  const map = [
    ["pip", "opt-pip-enabled", "params-pip"],
    ["frame_drop", "opt-fd-enabled", "params-frame_drop"],
    ["watermark", "opt-wm-enabled", "params-watermark"],
    ["sweep", "opt-sweep-enabled", "params-sweep"],
    ["transitions", "opt-trans-enabled", "params-transitions"],
    ["sharpen", "opt-sharpen-enabled", "params-sharpen"],
    ["mirror", "opt-mirror-enabled", null],
  ];
  let count = 0;
  for (const [key, checkId, paramId] of map) {
    const on = $(checkId).checked;
    if (on) count += 1;
    const card = document.querySelector(`.dedup-card[data-opt="${key}"]`);
    if (card) card.classList.toggle("enabled", on);
    if (paramId) $(paramId).hidden = !on;
  }
  $("val-pip-opacity").textContent = `${$("opt-pip-opacity").value}%`;
  $("val-wm-opacity").textContent = `${$("opt-wm-opacity").value}%`;
  $("val-sweep-interval").textContent = `${Number($("opt-sweep-interval").value).toFixed(1)}s`;
  $("val-sweep-intensity").textContent = `${$("opt-sweep-intensity").value}%`;
  $("val-trans-interval").textContent = `${Number($("opt-trans-interval").value).toFixed(1)}s`;
  $("val-trans-duration").textContent = `${Number($("opt-trans-duration").value).toFixed(2)}s`;
  $("val-sharpen-strength").textContent = $("opt-sharpen-strength").value;
  $("dedup-selected-count").textContent = `已启用 ${count} 项策略`;

  const isDefault = $("opt-pip-enabled").checked && $("opt-fd-enabled").checked && $("opt-trans-enabled").checked
    && $("opt-sharpen-enabled").checked && !$("opt-wm-enabled").checked && !$("opt-sweep-enabled").checked && !$("opt-mirror-enabled").checked;
  $("dedup-preset-default").classList.toggle("active", isDefault);
  $("dedup-preset-all").classList.toggle("active", count === 7);
  $("dedup-message").textContent = "";
}

function openDedupModal(job, previousOptions = null) {
  dedupTarget = job;
  $("dedup-dialog-title").textContent = "二创视频去重配置";
  const sourceHint = job.kind === "repair"
    ? "来源：去字幕成品 · 提交后将进入独立二次处理队列"
    : "来源：原视频直出（跳过字幕擦除） · 提交后将进入独立二次处理队列";
  $("dedup-dialog-sub").textContent = `当前视频：${displayName(job)} · ${sourceHint}`;
  applyDedupFormState(previousOptions ? {...defaultDedupState(), ...previousOptions} : defaultDedupState());
  $("dedup-dialog").showModal();
}

/* ===== Note Edit Modal ===== */
function openNoteModal(job) {
  noteTarget = job;
  $("note-input").value = job.note || "";
  $("note-dialog").showModal();
  $("note-input").focus();
}

/* ===== Preview & Subtitle Region Selection (Preserved Core) ===== */
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

function matchPlane() {
  const video = $("preview-video");
  if (!video.videoWidth) return;
  const k = Math.min(video.clientWidth / video.videoWidth, video.clientHeight / video.videoHeight);
  const width = k * video.videoWidth;
  const height = k * video.videoHeight;
  Object.assign($("region-plane").style, {
    width: `${width}px`, height: `${height}px`,
    left: `${(video.clientWidth - width) / 2}px`, top: `${(video.clientHeight - height) / 2}px`,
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
    const node = plane.children[index] || plane.appendChild(el("div"));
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
    if (!group.children[index]) {
      group.append(makeButton(`选区 ${index + 1}`, null, () => {
        regionIndex = index;
        setDraw(null);
        renderRegions();
      }));
    }
    group.children[index].setAttribute("aria-pressed", String(index === regionIndex));
  }
  $("add-region").disabled = regions.length >= MAX_REGIONS;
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

function showPreview(job, canRepair, previous = null) {
  selected = job;
  const useManual = previous !== null && previous !== undefined;
  const seed = useManual ? previous : INITIAL_REGION;
  regions = (Array.isArray(seed) ? seed : [seed]).map((box) => ({...box}));
  regionIndex = 0;
  setDraw(null);
  $("preview-title").textContent = canRepair ? "去除字幕配置" : "视频预览";
  $("preview-subtitle").textContent = `${displayName(job)} · ${jobSpecs(job)}`;
  $("preview-video").controls = !canRepair;
  $("preview-video").src = fileUrl(job);
  $("preview-download").href = fileUrl(job, true);
  $("region-controls").hidden = !canRepair;
  $("region-transport").hidden = !canRepair;
  $("queue-repair").hidden = !canRepair;
  $("dialog-message").textContent = canRepair && !cudaReady ? "CUDA 推理引擎当前未就绪" : "";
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

function pointerPos(event) {
  const box = $("region-plane").getBoundingClientRect();
  return [clamp((event.clientX - box.left) / box.width, 0, 1), clamp((event.clientY - box.top) / box.height, 0, 1)];
}

function draggedBox(event) {
  const [ox, oy] = drag.origin;
  const [x, y] = pointerPos(event);
  if (Math.abs(x - ox) < .008 || Math.abs(y - oy) < .008) return null;
  const w = Math.max(MIN_REGION, Math.abs(x - ox));
  const h = Math.max(MIN_REGION, Math.abs(y - oy));
  return {x: Math.min(x, ox, 1 - w), y: Math.min(y, oy, 1 - h), w, h};
}

/* ===== Event Wiring ===== */
document.querySelectorAll("[data-icon]").forEach(fill);

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});
document.querySelectorAll("[data-jump]").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.jump));
});
$("global-queue-pill").addEventListener("click", () => switchView("team"));
$("rail-version-btn").addEventListener("click", () => {
  switchView("team");
  refreshUpdateStatus();
  setTimeout(() => $("server-update-panel")?.scrollIntoView({behavior: "smooth", block: "start"}), 60);
});
$("profile-chip").addEventListener("click", openProfileDialog);

// Server Admin & One-Click Update Controls
$("btn-copy-lan-url").addEventListener("click", async (e) => {
  const url = e.currentTarget.dataset.url || window.location.origin;
  try {
    await copyText(url);
    toast(`已复制局域网访问地址：${url}`, "success");
  } catch {
    toast(`请手动复制：${url}`, "info");
  }
});

$("btn-admin-unlock").addEventListener("click", () => {
  $("admin-unlock-input").value = "";
  $("admin-unlock-dialog").showModal();
  $("admin-unlock-input").focus();
});
$("close-admin-unlock").addEventListener("click", () => $("admin-unlock-dialog").close());
$("cancel-admin-unlock").addEventListener("click", () => $("admin-unlock-dialog").close());
$("admin-unlock-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.currentTarget.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    updateData = await sendJson("POST", "/api/system/admin/unlock", {password: $("admin-unlock-input").value});
    $("admin-unlock-dialog").close();
    renderServerUpdatePanel();
    toast("管理员权限已解锁", "success");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

$("btn-admin-logout").addEventListener("click", async () => {
  try {
    await sendJson("POST", "/api/system/admin/logout", {});
    await refreshUpdateStatus();
    toast("已退出管理员模式", "info");
  } catch (err) {
    toast(err.message, "error");
  }
});

$("btn-admin-password").addEventListener("click", () => {
  $("admin-password-input").value = "";
  $("admin-password-dialog").showModal();
  $("admin-password-input").focus();
});
$("close-admin-password").addEventListener("click", () => $("admin-password-dialog").close());
$("cancel-admin-password").addEventListener("click", () => $("admin-password-dialog").close());
$("admin-password-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.currentTarget.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    const pw = $("admin-password-input").value.trim();
    updateData = await sendJson("POST", "/api/system/admin/password", {password: pw});
    $("admin-password-dialog").close();
    renderServerUpdatePanel();
    toast(pw ? "局域网管理口令已更新" : "已清空管理口令（仅限服务器本机管理）", "success");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

$("btn-toggle-update-cfg").addEventListener("click", () => {
  const form = $("update-config-form");
  const opening = form.hidden;
  form.hidden = !opening;
  if (opening && updateData?.config) {
    $("cfg-github-repo").value = updateData.config.github_repo || "";
    $("cfg-github-proxy").value = updateData.config.github_proxy || "";
    $("cfg-manifest-url").value = updateData.config.manifest_url || "";
    $("cfg-pypi-index").value = updateData.config.pypi_index || "";
  }
});

$("update-config-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.currentTarget.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    const res = await sendJson("PATCH", "/api/system/update/config", {
      github_repo: $("cfg-github-repo").value.trim(),
      github_proxy: $("cfg-github-proxy").value.trim(),
      manifest_url: $("cfg-manifest-url").value.trim(),
      pypi_index: $("cfg-pypi-index").value.trim(),
    });
    if (updateData) updateData.config = res.config;
    $("update-config-form").hidden = true;
    toast("更新源配置已保存", "success");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

$("btn-check-update").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    const res = await sendJson("POST", "/api/system/update/check", {});
    if (updateData) updateData.latest = res.latest;
    else await refreshUpdateStatus();
    renderServerUpdatePanel();
    toast(res.latest?.has_update ? `发现新版本 v${res.latest.version}` : "当前已是最新版本", "success");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

async function runApplyUpdate(force = false) {
  const btn = force ? $("btn-force-update") : $("btn-apply-update");
  btn.disabled = true;
  try {
    toast("正在下载并校验更新包，请稍候…", "info");
    const res = await sendJson("POST", "/api/system/update/apply", {force});
    toast(res.message || "更新已提交", "success");
    await refreshUpdateStatus();
    if (res.status === "restarting") beginReconnectWatch(res.target_version);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
}

$("btn-apply-update").addEventListener("click", () => runApplyUpdate(false));
$("btn-force-update").addEventListener("click", () => runApplyUpdate(true));

$("btn-cancel-update").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    await sendJson("POST", "/api/system/update/cancel", {});
    await Promise.all([refreshStatus(), refreshUpdateStatus()]);
    toast("已取消待执行的升级并恢复队列接单", "info");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

$("btn-upload-update").addEventListener("click", () => $("update-zip-file").click());
$("update-zip-file").addEventListener("change", (e) => {
  const file = e.target.files?.[0];
  e.target.value = "";
  if (file) uploadUpdateZip(file);
});

$("btn-restart-server").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    const res = await sendJson("POST", "/api/system/restart", {force: false});
    toast(res.message || "正在重启服务", "success");
    await refreshUpdateStatus();
    if (res.status === "restarting") beginReconnectWatch("");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});
$("team-open-picker").addEventListener("click", openProfileDialog);
$("close-profile-dialog").addEventListener("click", () => $("profile-dialog").close());

// Dynamic GPU & CPU Concurrency hot-reload controls
$("conc-mode-group").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-mode]");
  if (!btn) return;
  patchConcurrency({mode: btn.dataset.mode});
});
$("conc-manual-group").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-val]");
  if (!btn) return;
  patchConcurrency({mode: "manual", manual_concurrency: Number(btn.dataset.val)});
});
$("conc-overlap-toggle").addEventListener("change", (e) => {
  patchConcurrency({pipeline_overlap: e.currentTarget.checked});
});
$("conc-dedup-group").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-val]");
  if (!btn) return;
  patchConcurrency({dedup_workers: Number(btn.dataset.val)});
});

$("profile-create-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.currentTarget.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    const data = await sendJson("POST", "/api/profiles", {name: $("profile-name-input").value.trim()});
    currentProfile = data.current;
    allProfiles = data.profiles || [];
    renderProfileHeader();
    $("profile-dialog").close();
    jobsSignature = "";
    await Promise.all([refresh(), refreshStatus()]);
    toast(`欢迎进入工作区：${currentProfile.name}`, "success");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

$("profile-settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.currentTarget.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    const data = await sendJson("PATCH", "/api/profiles/me", {
      name: $("setting-name").value.trim(),
      default_watermark: $("setting-watermark").value.trim(),
    });
    currentProfile = data.current;
    allProfiles = data.profiles || [];
    renderProfileHeader();
    renderProfileDialog();
    toast("个人偏好已保存", "success");
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

// Intake: TikTok link
$("source-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.currentTarget.querySelector("button[type=submit]");
  btn.disabled = true;
  $("intake-message").textContent = "";
  $("intake-message").classList.remove("error");
  try {
    await sendJson("POST", "/api/sources", {
      url: $("source-url").value.trim(),
      note: $("source-note").value.trim(),
    });
    $("source-url").value = "";
    $("source-note").value = "";
    $("intake-message").textContent = "已加入下载队列。";
    toast("TikTok 视频已加入下载队列", "success");
    await Promise.all([refresh(), refreshStatus()]);
  } catch (err) {
    $("intake-message").textContent = err.message;
    $("intake-message").classList.add("error");
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

// Intake: Dropzone & file upload
const dropzone = $("dropzone");
dropzone.addEventListener("click", () => $("import-file").click());
dropzone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    $("import-file").click();
  }
});
dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  const file = e.dataTransfer?.files?.[0];
  if (file) uploadFile(file);
});
$("import-file").addEventListener("change", (e) => {
  const file = e.target.files?.[0];
  e.target.value = "";
  if (file) uploadFile(file);
});
$("assets-quick-import").addEventListener("click", () => $("import-file").click());

// View filters
$("assets-search").addEventListener("input", (e) => { assetsSearch = e.target.value; renderAssetsView(); });
$("assets-filter").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-filter]");
  if (!btn) return;
  assetsFilter = btn.dataset.filter;
  $("assets-filter").querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
  renderAssetsView();
});
$("assets-layout").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-layout]");
  if (!btn) return;
  assetsLayout = btn.dataset.layout;
  $("assets-layout").querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
  renderAssetsView();
});

$("repair-search").addEventListener("input", (e) => { repairSearch = e.target.value; renderRepairView(); });
$("repair-filter").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-filter]");
  if (!btn) return;
  repairFilter = btn.dataset.filter;
  $("repair-filter").querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
  renderRepairView();
});

$("dedup-search").addEventListener("input", (e) => { dedupSearch = e.target.value; renderDedupView(); });
$("dedup-filter").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-filter]");
  if (!btn) return;
  dedupFilter = btn.dataset.filter;
  $("dedup-filter").querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
  renderDedupView();
});

// Dedup modal events
$("close-dedup").addEventListener("click", () => $("dedup-dialog").close());
$("cancel-dedup").addEventListener("click", () => $("dedup-dialog").close());
$("dedup-dialog").addEventListener("close", () => { dedupTarget = null; });
$("dedup-dialog").addEventListener("input", syncDedupUI);
$("dedup-dialog").addEventListener("change", syncDedupUI);

$("dedup-preset-default").addEventListener("click", () => applyDedupFormState(defaultDedupState()));
$("dedup-preset-all").addEventListener("click", () => {
  const state = defaultDedupState();
  state.watermark.enabled = true;
  state.sweep.enabled = true;
  state.mirror.enabled = true;
  applyDedupFormState(state);
});

$("submit-dedup").addEventListener("click", async (e) => {
  if (!dedupTarget) return;
  const payload = readDedupFormPayload();
  if (payload.watermark.enabled && !payload.watermark.text) {
    $("dedup-message").textContent = "开启移动水印时，请填写水印文字。";
    $("opt-wm-text").focus();
    return;
  }
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    await sendJson("POST", `/api/jobs/${dedupTarget.id}/dedup`, payload);
    $("dedup-dialog").close();
    toast("已提交至二创去重二次处理队列！", "success");
    await Promise.all([refresh(), refreshStatus()]);
    switchView("dedup");
  } catch (err) {
    $("dedup-message").textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});

// Note dialog events
$("close-note-dialog").addEventListener("click", () => $("note-dialog").close());
$("cancel-note").addEventListener("click", () => $("note-dialog").close());
$("note-dialog").addEventListener("close", () => { noteTarget = null; });
$("note-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!noteTarget) return;
  const btn = e.currentTarget.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    await sendJson("PATCH", `/api/jobs/${noteTarget.id}`, {note: $("note-input").value.trim()});
    $("note-dialog").close();
    toast("视频备注已更新", "success");
    await refresh();
  } catch (err) {
    toast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

// Preview & region modal events
$("close-preview").addEventListener("click", () => $("preview-dialog").close());
$("preview-dialog").addEventListener("close", () => {
  $("preview-video").removeAttribute("src");
  $("preview-video").load();
  setDraw(null);
  selected = null;
});
$("preview-video").addEventListener("error", () => {
  if (selected) $("dialog-message").textContent = "浏览器无法播放此视频，可以下载后查看。";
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
    $("dialog-message").textContent = "暂时无法播放此视频。";
  }
});
$("region-time").addEventListener("input", (event) => {
  if (Number.isFinite($("preview-video").duration)) $("preview-video").currentTime = event.target.valueAsNumber;
});
new ResizeObserver(matchPlane).observe($("preview-video"));
$("mode-auto").addEventListener("click", () => setMode(true));
$("mode-manual").addEventListener("click", () => setMode(false));
$("reset-region").addEventListener("click", () => {
  regions[regionIndex] = {...INITIAL_REGION};
  setDraw(null);
});
$("draw-region").addEventListener("click", () => setDraw(drawMode === "replace" ? null : "replace"));
$("add-region").addEventListener("click", (event) => {
  if (regions.length >= MAX_REGIONS) return;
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
  region[part] = clamp(value, part === "x" || part === "y" ? 0 : MIN_REGION, 1 - region[opposite]);
  positionBoxes();
}));

const plane = $("region-plane");
plane.addEventListener("touchstart", (event) => {
  if (drawMode) event.preventDefault();
}, {passive: false});
plane.addEventListener("pointerdown", (event) => {
  if (!drawMode || drag || event.button !== 0) return;
  drag = {origin: pointerPos(event), id: event.pointerId};
  event.currentTarget.setPointerCapture(event.pointerId);
});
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
    await sendJson("POST", `/api/jobs/${current}/repair`, autoMode ? {auto: true} : {regions});
    if (selected?.id === current) $("preview-dialog").close();
    toast("已加入 GPU 去字幕队列！", "success");
    await Promise.all([refresh(), refreshStatus()]);
    switchView("repair");
  } catch (err) {
    $("dialog-message").textContent = err.message;
  } finally {
    control.disabled = false;
  }
});

// Boot
loadProfiles(true);
loadDedupPresets();
refresh();
refreshStatus();
refreshUpdateStatus();
setInterval(refresh, 1800);
setInterval(refreshStatus, 3200);
