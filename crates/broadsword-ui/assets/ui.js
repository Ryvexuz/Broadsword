"use strict";
const $ = (selector) => document.querySelector(selector);
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const plain = (text) =>
  String(text)
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\*\*|`/g, "");
const num = (value) => (Number.isFinite(value) ? value.toLocaleString("en-US") : "—");
const compact = (value) =>
  value == null
    ? "—"
    : new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(value);
const icons = {
  overview:
    '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  play: '<path d="M6 4a1 1 0 0 1 1.5-.8l13 8a1 1 0 0 1 0 1.6l-13 8A1 1 0 0 1 6 20z"/>',
  pipeline:
    '<circle cx="6" cy="5" r="2.6"/><circle cx="6" cy="19" r="2.6"/><circle cx="18" cy="5" r="2.6"/><path d="M6 8v8m12-8q0 5-6 5t-6 4"/>',
  sdks: '<path d="M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5"/>',
  tests: '<path d="M9 3h6m-5 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8"/>',
  agents:
    '<rect x="3" y="7" width="18" height="14" rx="4"/><path d="M12 7V3m-2 0h4M8 13v2m8-2v2M1 12v4m22-4v4"/>',
  attention: '<path d="M10.2 4a2 2 0 0 1 3.6 0l8 14a2 2 0 0 1-1.8 3H4a2 2 0 0 1-1.8-3zM12 9v5m0 3v.1"/>',
  roadmap: '<path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15m6-12v15"/>',
  refresh: '<path d="M20 10a8 8 0 1 0-1 7M20 4v6h-6"/>',
  search: '<circle cx="10" cy="10" r="7"/><path d="M15 15l6 6"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  up: '<path d="M6 18 18 6M7 6h11v11"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  fail: '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m-6 0 6-6"/>',
  commit: '<circle cx="12" cy="12" r="4"/><path d="M2 12h6m8 0h6"/>',
  activity: '<path d="M2 12h5l3-8 4 16 3-8h5"/>',
  terminal: '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m6 9 3 3-3 3m6 0h5"/>',
  folder: '<path d="M2 6q0-2 2-2h6l2 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v6l4 2"/>',
  close: '<path d="M6 6l12 12M6 18 18 6"/>',
  layers: '<path d="M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5"/>',
  flag: '<path d="M5 22V3q4-2 8 0t7 0v11q-3 2-7 0t-8 0"/>',
  gauge: '<path d="M4 18a10 10 0 1 1 16 0zM12 14l5-6"/>',
  file: '<path d="M6 2h8l5 5v15H5V2zm8 0v6h5M9 12h6m-6 4h5"/>',
};
const icon = (name, size = 18) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`;
const pages = {
  overview: "Overview",
  play: "Try it",
  attention: "Needs attention",
  pipeline: "Pipeline",
  sdks: "SDKs & libraries",
  tests: "Tests",
  roadmap: "Roadmap",
  agents: "Agents & usage",
};
const fragment = location.hash.slice(1);
if (/^[a-f0-9]{64}$/.test(fragment)) {
  sessionStorage.setItem("bs-key", fragment);
  history.replaceState(null, "", "#overview");
}
const key = sessionStorage.getItem("bs-key");
const current = () => (Object.hasOwn(pages, location.hash.slice(1)) ? location.hash.slice(1) : "overview");
let data,
  ci,
  busy = false,
  running = null,
  updated,
  selectedRepo = "Broadsword",
  filter = "all";
const results = new Map();
const date = (t) => (typeof t === "number" ? new Date(t * 1000) : new Date(t));
const shortDate = (t) =>
  t ? date(t).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "date unknown";
const stamp = (t) =>
  t
    ? date(t).toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "unknown time";
function age(t) {
  if (!t) return "unknown";
  const seconds = Math.max(0, Math.floor((Date.now() - date(t)) / 1000));
  if (!Number.isFinite(seconds)) return "unknown";
  for (const [unit, len] of [
    ["d", 86400],
    ["h", 3600],
    ["m", 60],
    ["s", 1],
  ]) {
    if (seconds >= len || len === 1) return Math.floor(seconds / len) + unit + " ago";
  }
}
const when = (t) =>
  `<time title="${esc(t ? date(t).toLocaleString() : "No timestamp")}" data-time="${esc(t)}">${age(t)}</time>`;
const pathName = (str) =>
  str?.startsWith(data.root + "/")
    ? str.slice(data.root.length + 1)
    : str?.startsWith(data.home + "/")
      ? "~" + str.slice(data.home.length)
      : str;
const source = (path, t = data.time, label = "read") =>
  `<div class="source"><code title="${esc(path)}">${esc(pathName(path))}</code><span>${label} ${when(t)}</span></div>`;
const file = (doc) => source(doc.source, doc.time, "modified");
const missing = (reason) => `<p class="empty"><strong>Not wired yet</strong> · ${esc(reason)}</p>`;
const badge = (label, color = "", tip = "") =>
  `<span class="badge ${color}"${tip ? ` title="${esc(tip)}"` : ""}>${esc(label)}</span>`;
const link = (id, text) => `<a class="link" href="#${id}">${esc(text)} ${icon("arrow", 15)}</a>`;
const title = (name, heading, extra = "") =>
  `<div class="card-title">${icon(name, 19)}<h2>${esc(heading)}</h2>${extra}</div>`;
const panel = (top, content, foot, cls = "") =>
  `<section class="card ${cls}">${top}${content}${foot}</section>`;
const page = (heading, description, action = "") =>
  `<div class="page"><div><h1>${heading}</h1>${description ? `<p>${description}</p>` : ""}</div>${action}</div>`;
const row = (left, right = "") => `<div class="row"><div>${left}</div>${right}</div>`;
const detail = (name, text) =>
  `<details><summary>${name}</summary><div class="detail">${text}</div></details>`;
const latestWave = () => data.review.waves.filter((w) => w.value?.survey).sort((a, b) => b.time - a.time)[0];
const surveyDateInfo = (wave) => {
  const survey = wave?.value?.survey;
  const recorded = survey?.date;
  const inferred = survey?.date_inferred === true;
  if (recorded) {
    const label = inferred ? `${recorded} (inferred)` : recorded;
    const short = inferred ? `${recorded}, inferred` : recorded;
    return {
      label,
      short,
      inferred,
      tip: inferred
        ? "Date inferred from the STATE.md wave header and HH:MM line clocks (not an inline survey date)."
        : "",
      tag: `${label} survey`,
      historic: `Historical (${short})`,
    };
  }
  const updatedLabel = `STATE.md updated ${shortDate(wave?.time)}`;
  return {
    label: updatedLabel,
    short: updatedLabel,
    inferred: false,
    tip: "",
    tag: updatedLabel,
    historic: `Historical (${updatedLabel})`,
  };
};
const sdkOk = () => data.native.packages.filter((p) => !p.problem).length;
const appsOk = () => data.apps.filter((p) => !p.problem).length;
const records = (text) =>
  text
    ?.trimEnd()
    .split("\n")
    .filter(Boolean)
    .map((line) => line.split("\t")) ?? [];
const trees = (repo) =>
  repo.trees
    ?.split("\0\0")
    .filter(Boolean)
    .map((block) =>
      Object.fromEntries(
        block
          .split("\0")
          .filter(Boolean)
          .map((pair) => {
            const i = pair.indexOf(" ");
            return [pair.slice(0, i), pair.slice(i + 1)];
          }),
      ),
    ) ?? [];
const ciStatus = (run) => run.conclusion || run.status;
const ciTone = (status) =>
  status === "success"
    ? "green"
    : ["failure", "timed_out", "action_required", "startup_failure"].includes(status)
      ? "red"
      : "amber";
const ciSource = () => source("gh run list -R Ryvexuz/Broadsword", ci?.time ?? null, "checked");
const rig = () => trees(data.repos.Broadsword)[0];

function navigation() {
  const id = current(),
    count = priorities().length;
  $("nav").innerHTML = Object.entries(pages)
    .map(
      ([slug, label]) =>
        (slug === "overview" ? "<h3>Workspace</h3>" : slug === "pipeline" ? "<h3>Development</h3>" : "") +
        `<a href="#${slug}" ${slug === id ? 'aria-current="page"' : ""}>${icon(slug)}${label}${slug === "attention" && count ? `<span>${count}</span>` : ""}</a>`,
    )
    .join("");
  $("#crumb").innerHTML = `<span>Workspace</span><b>/</b>${pages[id]}`;
  const local = rig();
  $("#workspace").innerHTML =
    `<div>${icon("folder", 16)} Local workspace</div><code title="${esc(data.root)}">${esc(pathName(data.root.replace(data.home + "/", "~/")))}</code>
    <a href="#pipeline">${icon("pipeline", 15)} ${esc(local?.branch?.replace("refs/heads/", "") ?? "Detached")}<code>${esc(local?.HEAD?.slice(0, 7))}</code></a>`;
  document.title = "Broadsword · " + pages[id];
}

// Decorative line art, independent of any metric. Project a folded, backlit terrain.
function terrain() {
  let mesh = "",
    stars = "";
  for (let j = 0; j < 40; j++) {
    const points = [];
    for (let i = 0; i <= 104; i++) {
      const t = j / 39,
        x = i * 6 - 22 + (i - 52) * t * 0.46;
      const peak = (cx, width) => Math.exp(-(((x - cx) / width) ** 2));
      const z = 1 - 0.86 * t;
      const height =
        (119 * peak(350 - 105 * t, 68) +
          52 * peak(495 + t * 36, 59) +
          42 * peak(185 + 80 * t, 55) +
          10 * Math.sin(x / 24 + t * 7) +
          6 * Math.sin(x / 13 + t * 11) +
          3 * Math.cos(x / 5 + t * 23) +
          2 * Math.sin(x / 3 + t * 9)) *
        z;
      const y = 175 + t * 93 - height + Math.sin(x / 52 + t * 6) * 17 + 14 * Math.sin(t * 6.2);
      points.push([x.toFixed(1), y.toFixed(1)]);
    }
    const line = "M" + points.map((p) => p.join(",")).join("L");
    mesh += `<path d="${line}V290H-150Z" fill="url(#slope)" stroke="none"/><path d="${line}" stroke="url(#lava)" stroke-width="${j === 0 ? 1.75 : 0.85}" fill="none"/>`;
  }
  for (let i = 0; i < 86; i++)
    stars += `<circle cx="${(i * 673) % 593}" cy="${(i * i * 53) % 157}" r="${i % 6 === 0 ? 1.2 : 0.55}" fill="#ffbb83" opacity=".53"/>`;
  return `<svg class="terrain" viewBox="0 0 560 240" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
    <defs>
      <radialGradient id="sun"><stop stop-color="#ec561b" stop-opacity=".54"/><stop offset="1" stop-color="#e7470a" stop-opacity="0"/></radialGradient>
      <linearGradient id="lava" x2=".08" y2="1"><stop stop-color="#ffe7ae"/><stop offset=".46" stop-color="#ff762e"/><stop offset="1" stop-color="#7a3924"/></linearGradient>
      <linearGradient id="slope" x2="0" y2="1"><stop stop-color="#421e16"/><stop offset=".7" stop-color="#1f1716"/><stop offset="1" stop-color="#17181c"/></linearGradient>
      <pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M0 32V0H32" fill="none" stroke="#e17b4b" stroke-width=".7" opacity=".22"/></pattern>
    </defs>
    <path d="M0 0H560V240H0Z" fill="url(#grid)"/><ellipse cx="349" cy="111" rx="244" ry="175" fill="url(#sun)"/>
    <g fill="none" stroke="#ffb174" stroke-opacity=".35" stroke-width=".8"><circle cx="350" cy="116" r="88"/><circle cx="350" cy="116" r="101" stroke-dasharray="1 5"/><path d="M350 0v145M150 115h380" stroke-dasharray="3 6"/><path d="M168 56h12m-6-6v12m312-32h12m-6-6v12"/></g>
    ${stars}${mesh}</svg>`;
}
const landscape = terrain();
function hero() {
  const latest = data.review.latest_test;
  if (latest?.value) {
    const v = latest.value,
      crashed = v.crashed_targets ?? 0,
      unaccounted = v.unaccounted ?? 0,
      hasCrashes = crashed > 0 || unaccounted > 0,
      total = v.passed + v.failed + unaccounted,
      percent = total ? (100 * v.passed) / total : null,
      jobDir = latest.source.split("/").slice(-2, -1)[0] ?? "",
      job = jobDir.replace(/-evidence$/, "") || "evidence";
    const ringBody = hasCrashes
      ? `<strong>${crashed ? num(crashed) : "!"}</strong><span>${crashed ? "Crashed" : "Incomplete"}</span>`
      : `<strong>${percent == null ? "—" : percent.toFixed(1)}<small>%</small></strong><span>Pass rate</span>`;
    const crashedStat = hasCrashes
      ? `<span class="crashed">${icon("attention", 16)}${num(crashed)} crashed target${crashed === 1 ? "" : "s"}${unaccounted ? ` · ${num(unaccounted)} unaccounted` : ""}</span>`
      : "";
    return `<section class="card hero">${landscape}<div class="hero-inner"><div class="ring${hasCrashes ? " crashed" : ""}">
      <svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="53"/><circle class="arc" cx="60" cy="60" r="53" pathLength="100" stroke-dasharray="${percent || 0} 100"/></svg>
      ${ringBody}</div>
      <div class="reading"><div class="eyebrow">Linux port <i></i> Latest run · ${esc(job)}${v.exit == null ? " · unconfirmed" : ""}${hasCrashes ? " · incomplete" : ""}</div>
      <h2>Desktop Studio</h2>${originLine(latest.origin)}<div class="stats"><span>${icon("check", 16)}${num(v.passed)} passed</span><span>${icon("fail", 16)}${num(v.failed)} failed</span>${crashedStat}${v.ignored ? `<span class="ignored">${icon("clock", 16)}${num(v.ignored)} ignored</span>` : ""}</div>
      ${link("tests", "Inspect results")}</div></div><div class="source"><code title="${esc(latest.source)}">${esc(pathName(latest.source))}</code><span>recorded ${esc(stamp(latest.time))} · ${when(latest.time)}</span></div></section>`;
  }
  const wave = latestWave();
  if (!wave)
    return panel(
      title("tests", "Linux port"),
      missing("Need desktop-studio Cargo test logs under review/*/*-evidence/."),
      source("review/*/*-evidence/*desktop-studio*.log"),
    );
  const v = wave.value.survey,
    info = surveyDateInfo(wave),
    total = v.passed + v.failed,
    percent = total ? (100 * v.passed) / total : null;
  return `<section class="card hero">${landscape}<div class="hero-inner"><div class="ring">
    <svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="53"/><circle class="arc" cx="60" cy="60" r="53" pathLength="100" stroke-dasharray="${percent || 0} 100"/></svg>
    <strong>${percent == null ? "—" : percent.toFixed(1)}<small>%</small></strong><span>Pass rate</span></div>
    <div class="reading"><div class="eyebrow"${info.tip ? ` title="${esc(info.tip)}"` : ""}>Linux port <i></i> Historical ${esc(wave.source.split("/")[1].replace("team-wave", "Wave "))} survey · ${esc(info.label)}</div>
    <h2>Desktop Studio</h2><div class="stats"><span>${icon("check", 16)}${v.passed} passed</span><span>${icon("fail", 16)}${v.failed} failed</span></div>
    ${link("tests", "Inspect results")}</div></div>${file(wave)}</section>`;
}

const gitSource = (repo) => source("git rev-list --left-right --count HEAD...@{upstream}", repo.time);
function distance(repo) {
  if (!repo.upstream || !repo.distance) return null;
  const [ahead, behind] = repo.distance.trim().split(/\s+/).map(Number);
  return { ahead, behind, description: `${ahead} ahead · ${behind} behind cached ${repo.upstream.trim()}` };
}

function priorities() {
  const list = [];
  const add = (level, name, reason, go, src) => list.push({ level, name, reason, go, src });
  const wave = latestWave();
  const seen = new Set();
  for (const r of ci?.value ?? []) {
    const id = r.workflowName + "/" + r.headBranch;
    if (seen.has(id) || r.status !== "completed") continue;
    seen.add(id);
    if (ciTone(ciStatus(r)) === "red")
      add("red", "CI failed · " + r.headBranch, r.displayTitle, "pipeline", ciSource());
  }
  const lastLogs = new Set();
  for (const f of testLogs()) {
    const job = f.source.split("/").slice(0, -1).join("/");
    if (lastLogs.has(job)) continue;
    lastLogs.add(job);
    const log = f.source.split("/").pop();
    const crashed = f.value?.crashed_targets ?? 0;
    const unaccounted = f.value?.unaccounted ?? 0;
    if (crashed > 0)
      add(
        "red",
        (f.value?.exit == null ? "Crashed Studio run (unconfirmed) · " : "Crashed Studio run · ") +
          job.split("/").pop(),
        `${crashed} crashed target${crashed === 1 ? "" : "s"} (${unaccounted} unaccounted) · ${f.value.failed} failed · ${f.value.passed} passed${f.value?.exit == null ? " · no exit marker" : ""} · ${log}`,
        "tests",
        file(f),
      );
    else if (f.value?.exit == null || !f.value.summaries)
      add(
        "amber",
        "Unconfirmed test run · " + job.split("/").pop(),
        (f.value?.exit == null ? "No exit marker in " : "No test summaries in ") + log,
        "tests",
        file(f),
      );
    else if (f.value.failed || f.value.exit !== 0)
      add(
        "red",
        "Failing Studio run · " + job.split("/").pop(),
        `${f.value.failed} failed · ${f.value.passed} passed · ${log}`,
        "tests",
        file(f),
      );
  }
  for (const f of data.review.python) {
    if (f.value?.verdict !== "Passed")
      add(
        f.value ? "red" : "amber",
        f.source.split("/").pop(),
        f.value?.result ?? "No complete Python test summary",
        "tests",
        file(f),
      );
  }
  if (wave) {
    const info = surveyDateInfo(wave);
    for (const c of wave.value.survey.classes) {
      const name = c.label.startsWith("unstaged native")
        ? "Native SDK staging"
        : c.label.includes("Win32")
          ? "Off-screen windows"
          : c.label.includes("package-game")
            ? "Game packaging"
            : c.label;
      add(
        "amber",
        `${name} · ${info.tag}`,
        `${info.historic}: ${c.count} failed · ${c.label}`,
        "tests",
        file(wave),
      );
    }
  }
  if (!wave)
    add(
      "amber",
      "Linux survey unavailable",
      "No complete survey found",
      "tests",
      source("review/*/STATE.md"),
    );
  for (const p of data.native.packages) if (p.problem) add("amber", p.id, p.problem, "sdks", source(p.path));
  for (const a of data.apps)
    if (a.problem) add("amber", a.id, a.problem, "play", source("build/ · ~/.cache/bs-target-*"));
  if (ci?.error) add("amber", "Actions unavailable", ci.error, "pipeline", ciSource());
  for (const [name, repo] of Object.entries(data.repos)) {
    const d = distance(repo);
    if (d?.behind) add("amber", name + " checkout", d.description, "pipeline", gitSource(repo));
  }
  if (!data.native.packages.length)
    add(
      "amber",
      "Missing SDK inventory",
      "No build targets found",
      "sdks",
      source("native/build/build-all.sh"),
    );
  return list.sort((a, b) => Number(b.level === "red") - Number(a.level === "red"));
}

function issues(short = false) {
  const items = priorities();
  const body = items
    .slice(0, short ? 3 : undefined)
    .map(
      (item) => `<a href="#${item.go}" class="issue">
    <span class="symbol ${item.level}">${icon(item.level === "red" ? "fail" : "attention", 17)}</span>
    <div><strong>${esc(item.name)}</strong><p>${esc(item.reason)}</p>${short ? "" : item.src}</div>${icon("arrow", 16)}</a>`,
    )
    .join("");
  return panel(
    title(
      "attention",
      "Needs attention",
      short ? link("attention", "View all") : badge(num(items.length) + " signals"),
    ),
    body || '<p class="empty">No flagged signals in the available sources.</p>',
    short
      ? source("review/*/STATE.md · test logs · SDKs · gh")
      : source("gh run list · review/ · build/ · native/build/"),
  );
}

function commits(name, short = false) {
  const repo = data.repos[name],
    log = records(repo.commits);
  const content = log
    .slice(0, short ? 3 : undefined)
    .map(
      ([sha, t, parents, ...subject]) => `<div class="commit">
    ${icon(parents.includes(" ") ? "pipeline" : "commit", 18)}<div><strong title="${esc(subject.join(" "))}">${esc(subject.join(" "))}</strong>
    <p><code>${esc(sha)}</code> · ${parents.includes(" ") ? "Merge · " : ""}${when(+t)}</p></div></div>`,
    )
    .join("");
  return panel(
    title(
      "activity",
      short ? "Recent commits" : "Commit history",
      short ? link("pipeline", "Pipeline") : badge("HEAD"),
    ),
    content || missing("Git history unavailable"),
    source(name + " · git log -24", repo.time),
  );
}

function metric(go, label, value, sub, foot, chart) {
  return `<a href="#${go}" class="card metric"><div class="metric-label">${icon(go, 17)} ${label} ${icon("up", 16)}</div>
    <div class="metric-value"><strong>${value}</strong>${chart}</div><p>${sub}</p>${foot}</a>`;
}
const strip = (colors) =>
  `<div class="strip" aria-hidden="true">${colors.map((c) => `<i class="${c}"></i>`).join("")}</div>`;
const fraction = (a, b) => (b ? `${num(a)} <small>/ ${num(b)}</small>` : "—");
function overview() {
  const runs = ci?.value ?? [],
    pkg = data.native.packages;
  const latest = runs[0],
    status = latest && ciStatus(latest);
  return (
    page("Mission control", "", `<a class="primary" href="#play">${icon("play", 15)} Try a build</a>`) +
    hero() +
    `<div class="grid three">${metric("play", "Linux builds", fraction(appsOk(), data.apps.length), "Detected", source("build/ · ~/.cache/bs-target-*"), strip(data.apps.map((a) => (a.problem ? "muted" : "orange"))))}
    ${metric("sdks", "Native SDKs", fraction(sdkOk(), pkg.length), pkg.length ? "Installed with matching inventory" : "Not wired yet · need SDK recipes", source("native/build/ · receipts"), strip(pkg.map((p) => (p.problem ? "amber" : "green"))))}
    ${metric(
      "pipeline",
      "Latest CI run",
      latest
        ? `<span class="${ciTone(status)}">${esc(status.replaceAll("_", " "))}</span>`
        : ci?.error
          ? "Offline"
          : ci
            ? "No runs"
            : "Checking",
      latest ? esc(latest.headBranch) : ci?.error ? "Check gh access" : "GitHub Actions",
      ciSource(),
      strip(
        runs
          .slice(0, 14)
          .reverse()
          .map((r) => ciTone(ciStatus(r))),
      ),
    )} </div>
    <div class="grid two">${issues(true)}${commits("Broadsword", true)}</div>` +
    roadmapStats(true) +
    waves(true)
  );
}
const names = {
  "broadsword-studio": "Desktop Studio",
  broadsword: "Broadsword CLI",
  derby: "Derby",
  heat: "Heat",
  pass: "Pass",
  sprint: "Sprint",
  "crash-race-cli": "Crash Race CLI",
};
const demos = {
  "broadsword-studio": [
    "layers",
    "Runs a script to build a model and blend a material graph in memory (headless). The interactive window runs from the command line on Linux via SDL3 (set FORGE_SDL3_DIR).",
  ],
  broadsword: ["terminal", "Read disk, memory, CPU, build identity and pause status."],
  derby: ["gauge", "Drive against one AI car in the enclosed arena."],
  heat: ["flag", "Start a one-lap race on the oval with an AI opponent."],
  pass: ["pipeline", "Chase a car from the rear grid position."],
  sprint: ["activity", "Accelerate from the front grid position."],
  "crash-race-cli": [
    "terminal",
    "Follow the oval input script and report track geometry and final position.",
  ],
};
function originLine(origin) {
  if (!origin || origin.kind === "build") return "";
  const where = origin.branch
    ? `Branch <code>${esc(origin.branch)}</code>` +
      (origin.worktree ? ` · worktree <code>${esc(origin.worktree)}</code>` : "")
    : origin.worktree
      ? `Worktree <code>${esc(origin.worktree)}</code>`
      : origin.tag
        ? `${origin.kind === "evidence" ? "Job" : "Agent cache"} <code>${esc(origin.tag)}</code>`
        : "External build";
  const tip =
    origin.kind === "evidence"
      ? "Reflects the job worktree or branch's current HEAD against local origin/main (local origin/main may be stale)."
      : "Reflects the worktree or branch's current HEAD against local origin/main, not the commit the cached binary was built from (local origin/main may be stale).";
  const status =
    origin.unmerged === true
      ? badge("Unmerged · not in origin/main", "amber", tip)
      : origin.unmerged === false
        ? badge("In origin/main", "green", tip)
        : badge("Merge status unknown", "amber", "Could not compare current HEAD against local origin/main.");
  return `<div class="origin"><span>${where}</span>${status}</div>`;
}
function play() {
  return (
    page("Try it", "Run a local build and inspect its output. Race demos simulate one second.") +
    `<div class="grid two">${data.apps
      .map((a) => {
        const [mark, desc] = demos[a.id],
          report = results.get(a.id),
          ready = !a.problem;
        return panel(
          title(
            mark,
            names[a.id],
            badge(ready ? (a.input ? "Headless" : "Linux ELF") : "Unavailable", ready ? "green" : "amber"),
          ),
          `<p>${esc(desc)}</p>${a.problem ? `<p class="amber">${esc(a.problem)}</p>` : ""}${originLine(a.origin)}
        ${detail(esc(a.id) + " · command", `<code>${esc(pathName(a.cwd))}</code><pre>${esc((pathName(a.path) ?? a.id) + " " + a.args)}</pre>${a.input ? `<pre>${esc(a.input)}</pre>` : ""}`)}
        <div class="controls"><button class="run" data-run="${a.id}" ${!ready || running ? "disabled" : ""}>${icon("play", 14)} ${running === a.id ? "Running…" : a.input ? "Run Studio script" : "Run"}</button>
        ${report ? `<button data-result="${a.id}" class="${report.exit === 0 ? "green" : "red"}">Last output ${icon("up", 14)}</button>` : ""}</div>`,
          a.path ? source(a.path, a.time, "built") : source("build/ · ~/.cache/bs-target-*"),
          "demo",
        );
      })
      .join("")}</div>
    <p class="note">Demos use the displayed local executable, including agent builds. Check the path, branch and command before running. A Linux ELF file can still have missing runtime libraries.</p>` +
    panel(
      title("layers", "Other Forge targets"),
      data.other
        .map((t) =>
          row(
            `<strong>${esc(t.id)}</strong><p>${esc(t.reason)}</p>${originLine(t.origin)}${t.path ? source(t.path, t.time, "built") : ""}`,
          ),
        )
        .join(""),
      source("build/ · projects/forge/ · ~/.cache/bs-target-*"),
    )
  );
}

function pipeline() {
  const repo = data.repos[selectedRepo],
    branches = records(repo.branches),
    work = trees(repo);
  const ciRows = (ci?.value ?? []).map((r) => {
    const status = ciStatus(r),
      tone = ciTone(status);
    return `<a class="ci-row" target="_blank" rel="noopener noreferrer" href="https://github.com/Ryvexuz/Broadsword/actions/runs/${Number(r.databaseId)}">
      <div class="${tone}">${icon(tone === "green" ? "check" : tone === "red" ? "fail" : "clock", 17)}${esc(status.replaceAll("_", " "))}</div>
      <div><strong>${esc(r.displayTitle)}</strong><p>${esc(r.workflowName)} · <code>${esc(r.headBranch)} · ${esc(r.headSha.slice(0, 7))}</code></p></div>
      ${when(r.updatedAt)}${icon("up", 15)}</a>`;
  });
  return (
    page("Pipeline", "Broadsword Actions and the two local Git histories.") +
    panel(
      title("activity", "GitHub Actions", badge("Broadsword · Windows")),
      ciRows.length
        ? ciRows.slice(0, 4).join("") +
            (ciRows.length > 4
              ? detail("Show " + (ciRows.length - 4) + " more runs", ciRows.slice(4).join(""))
              : "")
        : `<p class="empty">${esc(ci?.error || (ci ? "No workflow runs returned" : "Checking GitHub…"))}</p>`,
      ciSource(),
    ) +
    `<div class="grid two">${Object.entries(data.repos)
      .map(([name, local]) => {
        const d = distance(local);
        const head = trees(local)[0]?.HEAD?.slice(0, 7);
        return panel(
          title("pipeline", name, head ? badge(head) : ""),
          d ? `<p>${esc(d.description)}</p>` : missing("A checkout with a local tracking branch is needed."),
          gitSource(local),
        );
      })
      .join("")}</div>
    <div class="tabs">${Object.keys(data.repos)
      .map((name) => `<button data-repo="${name}" aria-pressed="${selectedRepo === name}">${name}</button>`)
      .join("")}</div>
    <div class="grid two align"><div class="stack">
      ${panel(
        title("pipeline", "Local branches", badge(repo.branches == null ? "Unknown" : num(branches.length))),
        branches.length
          ? branches
              .map(([name, sha, t]) => row(`<code>${esc(name)}</code><p>${esc(sha)}</p>`, when(+t)))
              .join("")
          : missing("Local Git refs needed"),
        source(selectedRepo + " · git for-each-ref", repo.time),
        "scroll",
      )}
      ${panel(title("folder", "Worktrees", badge(repo.trees == null ? "Unknown" : num(work.length))), work.length ? work.map((w) => row(`<strong>${esc(w.branch?.replace("refs/heads/", "") ?? "Detached")}</strong><p>${esc(pathName(w.worktree))}</p>`, `<code>${esc(w.HEAD?.slice(0, 7))}</code>`)).join("") : missing("A local Git worktree is needed"), source(selectedRepo + " · git worktree list --porcelain", repo.time), "scroll")}
    </div>${commits(selectedRepo)}</div>`
  );
}

function sdks() {
  const { packages, prefix, bundles, archives, mirror } = data.native;
  return (
    page("SDKs & libraries", "Linux x86-64 builds, installed files and Forge staging.") +
    panel(
      title(
        "sdks",
        "Recipe inventory",
        badge(
          sdkOk() + " / " + packages.length + " installed",
          packages.length && sdkOk() === packages.length ? "green" : "amber",
        ),
      ),
      `<p>Checked package, platform, version, file sizes and symlink targets. <strong>Not wired yet</strong> · Full digest validation requires <code>native/build/build-all.sh --verify-identity</code>.</p>
      <p><code>${esc(pathName(prefix))}</code></p>
      <div class="matrix"><div class="labels"><span>Package</span><span>Version</span><span>Files</span><span>ELFs</span><span>Receipt</span><span>Inventory</span></div>
      ${
        packages
          .map((p) =>
            detail(
              `<code>${esc(p.id)}</code><span>${esc(p.version)}</span><span>${num(p.receipt?.file_count)}</span><span>${num(p.elf)}</span>${when(p.time)}${badge(p.problem ? "Check" : "Installed", p.problem ? "amber" : "green")}`,
              `<p>${esc(p.problem ?? [p.receipt?.license, p.receipt?.linkage].join(" · "))}</p><code>${esc(p.script)}<br>${esc(pathName(p.path))}</code>${p.receipt?.sha256 ? `<p>Source SHA-256 <code>${esc(p.receipt.sha256)}</code></p>` : ""}`,
            ),
          )
          .join("") || missing("Need ALL_TARGETS in native/build/build-all.sh")
      }</div>`,
      source("native/build/build-all.sh · " + pathName(prefix) + "/*/build-receipt.json"),
    ) +
    `<div class="grid two align">${["shared/native", "projects/forge/shared/native"]
      .map((base) => {
        const rows = bundles.filter((b) => b.base === base);
        return panel(
          title("layers", base, badge(rows.length)),
          rows
            .map((b) =>
              detail(
                `${esc(b.name)} ${badge(b.identity?.platform ?? (b.dll ? "DLLs" : b.identity ? "Receipt" : "No receipt"))}`,
                file(b) + `<code>${esc(b.identity?.receipt_sha256 || b.identity?.license)}</code>`,
              ),
            )
            .join("") || '<p class="empty">No staged bundles found at this path.</p>',
          source(base + "/"),
        );
      })
      .join("")}</div>` +
    panel(
      title("folder", "Archive mirror"),
      archives
        .map((a) => row(`<code>${esc(a.source)}</code><p>${num(a.bytes)} bytes</p>`, when(a.time)))
        .join("") || '<p class="empty">No archives found.</p>',
      source(mirror),
    )
  );
}

const testLogs = () => data.review.tests.slice().sort((a, b) => b.time - a.time);
function tests() {
  const wave = latestWave(),
    survey = wave?.value.survey,
    surveyInfo = survey ? surveyDateInfo(wave) : null;
  return (
    page(
      "Tests",
      "Linux survey and per-job results. Different revisions and test selections are shown separately.",
    ) +
    (survey
      ? panel(
          title(
            "tests",
            "Desktop Studio · Historical survey",
            badge("Historical · " + surveyInfo.label, "amber", surveyInfo.tip),
          ),
          `<div class="numbers"><div>${num(survey.passed + survey.failed)}<p>Tests reported</p></div><div class="green">${num(survey.passed)}<p>Passed</p></div><div class="amber">${num(survey.failed)}<p>Failed (${esc(surveyInfo.short)})</p></div></div>
      <p>${esc(survey.scope)}</p>${survey.classes.map((c) => row(esc(c.label), `<meter class="amber" min="0" max="${survey.failed}" value="${c.count}" aria-label="Share of historical failures"></meter>${badge(c.count + " failed · " + surveyInfo.label, "amber", surveyInfo.tip)}`)).join("")}`,
          file(wave),
        )
      : hero()) +
    panel(
      title("activity", "Studio test logs"),
      testLogs()
        .map((f) => {
          const r = f.value;
          const crashed = r?.crashed_targets ?? 0;
          const unaccounted = r?.unaccounted ?? 0;
          const status =
            crashed > 0
              ? r?.exit == null
                ? `Crashed (${crashed}) · Unconfirmed`
                : `Crashed (${crashed})`
              : r?.exit == null || !r.summaries
                ? "Unknown"
                : r.exit === 0 && !r.failed
                  ? "Passed"
                  : "Failed";
          const summary =
            r?.summaries || crashed
              ? `${r.passed} passed · ${r.failed} failed` +
                (crashed ? ` · ${crashed} crashed (${unaccounted} unaccounted)` : "") +
                ` · ${r.ignored} ignored · ${r.summaries} summaries` +
                (r.targets_failed != null ? ` · ${r.targets_failed} targets failed` : "")
              : "No readable test summaries";
          return `<div class="testlog">${row(
            `<strong>${esc(f.source.split("/").slice(-2).join(" / "))}</strong>
      <p>${summary} · ${r?.exit == null ? "No exit marker" : "Exit " + r.exit}</p>${originLine(f.origin)}`,
            badge(status, status === "Unknown" ? "amber" : status === "Passed" ? "green" : "red"),
          )}
      ${r?.crashed?.length ? detail("Crashed targets", r.crashed.map((c) => `<code>${esc(c.target)}</code>${c.tests != null ? ` (${num(c.tests)} unaccounted)` : ""} · ${esc(c.detail)}<br>`).join("")) : ""}${r?.cases.length ? detail("Recorded failures", r.cases.map((c) => `<code>${esc(c)}</code><br>`).join("")) : ""}${file(f)}</div>`;
        })
        .join("") || missing("Need desktop-studio Cargo test logs under review/*/*-evidence/"),
      source("review/*/*-evidence/*desktop-studio*.log"),
    ) +
    panel(
      title("terminal", "Python suites"),
      data.review.python
        .slice()
        .sort((a, b) => b.time - a.time)
        .map((f) => {
          const r = f.value;
          return `<div class="testlog">${row(`<strong>${esc(f.source.split("/").slice(-2).join(" / "))}</strong><p>${r ? num(r.ran) + " tests · " + esc(r.result) : "No complete test summary"}</p>`, badge(r?.verdict ?? "Unknown", r?.verdict === "Passed" ? "green" : r ? "red" : "amber"))}${file(f)}</div>`;
        })
        .join("") || missing("Need scripts or clients unittest summaries in review evidence"),
      source("review/*/*-suite.log · review/*/*-evidence/"),
    ) +
    panel(
      title("clock", "Archived Linux checks"),
      data.review.history
        .map((f) => {
          const r = f.value,
            c = r?.counts;
          return detail(
            `${esc(r?.claim_or_gate_id?.split("/").pop() ?? f.source)} ${badge(r?.verdict ?? "Unknown", r?.verdict === "FAIL" ? "red" : r?.verdict === "PASS" ? "green" : "amber")}`,
            `<p>${c?.passed || c?.failed ? `${num(c.passed)} passed · ${num(c.failed)} failed · ${num(c.ignored)} ignored · ${num(c.skipped)} skipped` : "No completed tests recorded"} · Exit ${num(r?.exit_code)}</p>
         <p>Broadsword ${esc(r?.revisions?.broadsword_root?.slice(0, 7))} · Forge ${esc(r?.revisions?.forge?.slice(0, 7))}</p>${file(f)}`,
          );
        })
        .join("") || missing("Need broadsword-evidence-v1 test JSON"),
      source("review/linux-*/evidence/*test*.json"),
    ) +
    missing(
      "A repository-wide current verdict requires a complete test report tied to both checked-out revisions.",
    )
  );
}

function waves(short = false) {
  const entries = data.review.waves.slice().sort((a, b) => b.time - a.time);
  return panel(
    title("activity", "Wave log", short ? link("agents", "Agents & usage") : ""),
    entries
      .slice(0, short ? 3 : undefined)
      .map((f) =>
        detail(
          `<strong>${esc(f.source.split("/")[1])}</strong> ${when(f.time)}`,
          (f.value?.lines ?? []).map((l) => `<p>${esc(plain(l))}</p>`).join("") + file(f),
        ),
      )
      .join("") || missing("Need review/*/STATE.md files"),
    source("review/*/STATE.md"),
  );
}

function documents(doc, label) {
  return panel(
    title("file", label),
    doc.value
      ?.map((entry) => {
        const [first, ...lines] = plain(entry).split("\n");
        return detail(
          esc(first),
          lines
            .filter(Boolean)
            .map((l) => `<p>${esc(l)}</p>`)
            .join(""),
        );
      })
      .join("") || missing("Need entries in " + doc.source),
    file(doc),
  );
}

function agents() {
  const usage = data.usage,
    rows = (usage.value?.rows ?? []).slice().sort((a, b) => date(b.ts) - date(a.ts));
  const totals = (jobs) => {
    const count = (label) => jobs.filter((j) => j.result.toLowerCase() === label).length;
    const sum = (key) => {
      const values = jobs.map((j) => j.tokens?.[key]).filter(Number.isFinite);
      return values.length ? values.reduce((a, b) => a + b, 0) : null;
    };
    const pass = count("pass"),
      fail = count("fail"),
      changes = count("changes");
    return {
      pass,
      fail,
      changes,
      other: jobs.length - pass - fail - changes,
      input: sum("input"),
      output: sum("output"),
      cached: sum("cached"),
    };
  };
  const t = totals(rows),
    groups = [...new Set(rows.map((j) => j.model))]
      .map((model) => [model, rows.filter((j) => j.model === model)])
      .sort((a, b) => b[1].length - a[1].length);
  const measured = rows.filter(
    (j) => Number.isFinite(j.tokens?.input) && Number.isFinite(j.tokens?.output),
  ).length;
  const modelRows = groups
    .map(([model, jobs]) => {
      const counts = totals(jobs);
      return detail(
        `<strong>${esc(model)}</strong><b>${jobs.length}</b><span class="green">${counts.pass}</span><span class="red">${counts.fail}</span><span>${counts.changes}</span><span>${counts.other}</span><span>${compact(counts.input)}</span><span>${compact(counts.output)}</span>`,
        `<p>Input ${num(counts.input)} · Cached ${num(counts.cached)} · Output ${num(counts.output)}</p>` +
          jobs
            .map((j) =>
              row(
                `<code>${esc(j.job_id)}</code><p>${esc(j.chore_type)} · ${when(j.ts)} · In ${num(j.tokens?.input)} · Out ${num(j.tokens?.output)}</p>`,
                badge(j.result),
              ),
            )
            .join(""),
      );
    })
    .join("");
  return (
    page("Agents & usage", "Logged outcomes and token counts by model.") +
    panel(
      title("agents", "Model runs", badge(num(rows.length) + " records")),
      rows.length
        ? `<div class="numbers"><div class="green">${t.pass}<p>Pass</p></div><div class="red">${t.fail}<p>Fail</p></div><div>${t.changes}<p>Changes</p></div><div>${t.other}<p>Other</p></div></div>
      <div class="matrix models"><div class="labels"><span>Model</span><span>Runs</span><span>Pass</span><span>Fail</span><span>Changes</span><span>Other</span><span>In</span><span>Out</span></div>${modelRows}</div>
      <p>${measured} of ${rows.length} runs report both token counts. Missing values are excluded. Other includes validation and custom outcomes.</p>`
        : missing("Need valid model runs in review/usage-log.jsonl"),
      file(usage),
    ) +
    (usage.value?.invalid ? `<p class="amber">${usage.value.invalid} unreadable records excluded.</p>` : "") +
    panel(
      title("clock", "Latest runs"),
      rows
        .slice(0, 8)
        .map((j) =>
          row(
            `<strong>${esc(j.job_id)}</strong><p>${esc(j.model)} · ${esc(j.chore_type)} · ${when(j.ts)}</p>`,
            badge(j.result, { pass: "green", fail: "red", changes: "amber" }[j.result.toLowerCase()]),
          ),
        )
        .join(""),
      file(usage),
    ) +
    waves() +
    documents(data.chores, "Chore log")
  );
}

function roadmapStats(short = false) {
  const doc = data.docs.nodes,
    nodes = doc.value ?? [],
    done = nodes.filter((n) => n[3] === "done").length;
  const tiers = [...new Set(nodes.map((n) => n[0].split(".")[0]))];
  return panel(
    title(
      "roadmap",
      "Capability milestones",
      short ? link("roadmap", "Roadmap") : badge(done + " / " + nodes.length + " done"),
    ),
    nodes.length
      ? `<p>${done} of ${nodes.length} historical milestones marked done. Linux readiness is tracked separately.</p>
    <div class="tiers">${tiers
      .map((id) => {
        const group = nodes.filter((n) => n[0].startsWith(id + ".")),
          count = group.filter((n) => n[3] === "done").length;
        return `<div>Tier ${esc(id)} <strong>${count}/${group.length}</strong><progress max="${group.length}" value="${count}" aria-label="Tier ${esc(id)} completed"></progress></div>`;
      })
      .join("")}</div>`
      : missing("Need a milestone table in STATUS.md"),
    file(doc),
  );
}

function roadmap() {
  const { nodes, plan, progress, decisions } = data.docs;
  const checks = plan.value?.checks ?? [];
  return (
    page("Roadmap", "Recorded capabilities, remaining checks and engineering notes.") +
    roadmapStats() +
    panel(
      title("layers", "Capability nodes"),
      `<div class="tabs">${["all", "done", "in progress", "not started"].map((status) => `<button data-filter="${status}" aria-pressed="${filter === status}">${status} (${nodes.value?.filter((n) => status === "all" || n[3] === status).length ?? "—"})</button>`).join("")}</div>` +
        (nodes.value ?? [])
          .filter((n) => filter === "all" || n[3] === filter)
          .map(([id, name, stage, status, evidence, notes]) => {
            const check = checks.find((c) => plain(c[0]) === id);
            return `<div id="node-${esc(id)}">${detail(
              `<code>${esc(id)}</code> ${esc(name)} ${badge(status, status === "done" ? "green" : "amber")}`,
              `<p>Stage ${esc(stage)} · ${esc(evidence)} evidence items</p><code>${esc(plain(notes))}</code>${check ? `<p>${esc(plain(check[1]))}</p><strong>Remaining check</strong><p>${esc(plain(check[2]))}</p>${file(plan)}` : ""}`,
            )}</div>`;
          })
          .join(""),
      file(nodes),
    ) +
    panel(
      title("flag", "Open decisions"),
      (decisions.value ?? []).map((l) => row(esc(plain(l)))).join("") ||
        missing("Need open decisions in ROADMAP.md"),
      file(decisions),
    ) +
    documents(progress, "Progress log")
  );
}

function attention() {
  const { plan, nodes } = data.docs;
  const active = nodes.value?.filter((n) => n[3] !== "done");
  const mentions = data.review.waves.flatMap((f) =>
    (f.value?.lines ?? [])
      .filter((l) => /\b(blocked|blocker|open:|queue|changes:|backlog|pending:|follow-up:)/i.test(l))
      .slice(0, 3)
      .map((l) => ({ l, f })),
  );
  return (
    page(
      "Needs attention",
      "Failures first, then unknowns and missing builds. Survey findings are historical.",
    ) +
    issues() +
    panel(
      title("activity", "Wave notes to review"),
      "<p>Recent mentions of blockers, changes and queued work. Later entries may supersede them.</p>" +
        mentions
          .sort((a, b) => b.f.time - a.f.time)
          .map(({ l, f }) => `<div class="testlog"><p>${esc(plain(l))}</p>${file(f)}</div>`)
          .join(""),
      source("review/*/STATE.md"),
    ) +
    panel(
      title("roadmap", "Open milestones", link("roadmap", "Roadmap")),
      active?.map((n) => row(esc(n[0] + " · " + n[1]), badge(n[3], "amber"))).join("") ??
        missing("Need STATUS.md"),
      file(nodes),
    ) +
    panel(
      title("flag", "Engineering backlog"),
      (plan.value?.priorities ?? []).map((l) => row(esc(plain(l.slice(2))))).join("") +
        (plan.value?.checks ?? [])
          .map(([node, context, todo]) => row(`<code>${esc(plain(node))}</code> ${esc(plain(todo))}`))
          .join(""),
      file(plan),
    )
  );
}

const renderers = { overview, play, pipeline, sdks, tests, agents, roadmap, attention };
function render(enter = false) {
  if (!data) return;
  const pane = $("#content");
  // Refresh must not collapse the user's investigation or jump back to the first branch.
  const label = (el) => {
    const heading = el.firstElementChild;
    return (
      el.closest(".testlog")?.querySelector("strong")?.textContent ??
      heading.querySelector("strong,code,h2")?.textContent ??
      heading.textContent
    );
  };
  const previous = new Map(
    Array.from(pane.querySelectorAll("details[open],.scroll"), (el) => [
      label(el),
      (el.querySelector(".detail") ?? el).scrollTop,
    ]),
  );
  const focusable = "nav a,#content :is(a,button,summary)";
  const focused = Array.from(document.querySelectorAll(focusable)).indexOf(document.activeElement);
  const pos = window.scrollY;
  navigation();
  pane.classList.toggle("enter", enter);
  pane.innerHTML = renderers[current()]();
  if (enter) {
    window.scrollTo(0, 0);
    pane.focus({ preventScroll: true });
  } else {
    for (const el of pane.querySelectorAll("details,.scroll")) {
      const scroll = previous.get(label(el));
      if (scroll == null) continue;
      if (el.matches("details")) el.open = true;
      (el.querySelector(".detail") ?? el).scrollTop = scroll;
    }
    if (focused >= 0) document.querySelectorAll(focusable)[focused]?.focus({ preventScroll: true });
    window.scrollTo(0, pos);
  }
}
async function request(url, options = {}) {
  if (!key) throw Error("Open the session link from the launcher to connect.");
  const response = await fetch("/api/" + url, {
    ...options,
    headers: { "X-Broadsword-Session": key, ...options.headers },
  });
  if (!response.ok) throw Error((await response.text()) || response.statusText);
  return response.json();
}
function tick() {
  if (updated) $("#fresh").textContent = "Updated " + age(updated);
  document.querySelectorAll("time[data-time]").forEach((el) => {
    const v = el.dataset.time;
    el.textContent = age(/^\d+$/.test(v) ? +v : v);
  });
}
async function refresh() {
  if (busy) return;
  busy = true;
  $("#refresh").classList.add("spin");
  try {
    const [snapshot, runs] = await Promise.all([request("snapshot"), request("ci")]);
    const first = !data;
    data = snapshot;
    ci = runs;
    updated = data.time;
    $("#notice").hidden = true;
    render(first);
    tick();
    if (!ci) setTimeout(refresh, 1800);
  } catch (e) {
    $("#notice").hidden = false;
    $("#notice").textContent = "Refresh failed · " + e.message + " Reopen Broadsword if the session expired.";
    if (!data) $("#content").textContent = "No workspace snapshot available.";
  } finally {
    busy = false;
    $("#refresh").classList.remove("spin");
  }
}
function show(id) {
  const dlg = $("#output"),
    report = results.get(id),
    app = data.apps.find((a) => a.id === id),
    origin = report?.origin ?? app?.origin;
  dlg.innerHTML = `<div class="card-title">${icon("terminal")}<h2>${esc(names[id])}</h2><button id="close" aria-label="Close output">${icon("close")}</button></div>
    ${originLine(origin)}
    ${
      running === id
        ? '<p role="status">Running locally…</p>'
        : `<p>${badge(report.exit == null ? "Run error" : "Exit " + report.exit, report.exit === 0 ? "green" : "red")} ${report.ms == null ? "" : num(report.ms) + " ms"}</p>
        <pre>${esc(report.output || "No output")}</pre>${source(report.path, report.time, "ran")}`
    }`;
  $("#close").onclick = () => dlg.close();
  if (!dlg.open) dlg.showModal();
}
async function launch(id) {
  const app = data.apps.find((a) => a.id === id);
  if (running || !app || app.problem) return;
  running = id;
  render();
  show(id);
  try {
    const res = await request("run/" + id, { method: "POST", headers: { "X-Build": app.stamp } });
    results.set(id, {
      ...res,
      path: app.path,
      origin: res.origin ?? app.origin,
    });
  } catch (e) {
    results.set(id, { output: e.message, path: app.path, origin: app.origin, time: Date.now() / 1000 });
  }
  running = null;
  if ($("#output").open) show(id);
  render();
}
function find() {
  const term = $("#query").value.trim().toLowerCase();
  const options = Object.entries(pages).map(([route, label]) => ({ route, label, type: "View" }));
  if (data) {
    for (const a of data.apps) options.push({ route: "play", label: a.id, type: "Build" });
    for (const s of data.native.packages) options.push({ route: "sdks", label: s.id, type: "SDK" });
    for (const n of data.docs.nodes.value ?? [])
      options.push({ route: "roadmap", label: n[0] + " · " + n[1], type: "Node", node: n[0] });
  }
  $("#matches").innerHTML =
    options
      .filter((o) => o.label.toLowerCase().includes(term))
      .slice(0, 18)
      .map(
        (o) =>
          `<button data-to="${o.route}" data-type="${o.type}" data-item="${esc(o.node ?? o.label)}">${icon(o.route)}${esc(o.label)}<small>${o.type}</small></button>`,
      )
      .join("") || "<p>No matches</p>";
}
function navigate(button) {
  const { to, type, item } = button.dataset;
  $("#finder").close();
  if (type === "Node") filter = "all";
  if (current() !== to) history.pushState(null, "", "#" + to);
  render(true);
  let target;
  if (type === "Node") target = document.getElementById("node-" + item)?.querySelector("details");
  if (type === "SDK")
    target = Array.from(document.querySelectorAll("summary code"))
      .find((el) => el.textContent === item)
      ?.closest("details");
  if (type === "Build")
    target = Array.from(document.querySelectorAll("[data-run]"))
      .find((b) => b.dataset.run === item)
      ?.closest(".card")
      .querySelector("details");
  if (target) {
    target.open = true;
    target.querySelector("summary").focus();
    target.scrollIntoView({ block: "center" });
  }
}
function menu(open) {
  const wasOpen = document.body.classList.contains("menu");
  document.body.classList.toggle("menu", open);
  $("#shade").hidden = !open;
  $("#menu").setAttribute("aria-expanded", String(open));
  if (open) $("nav a")?.focus();
  else if (wasOpen) $("#menu").focus();
}
matchMedia("(min-width: 1081px)").addEventListener("change", () => menu(false));
$("#search").innerHTML = icon("search", 16) + "<span>Search</span><kbd>Ctrl K</kbd>";
$("#menu").innerHTML = icon("menu", 22);
$("#refresh").innerHTML = icon("refresh", 17);
$("#refresh").onclick = refresh;
$("#search").onclick = () => {
  $("#query").value = "";
  find();
  $("#finder").showModal();
  $("#query").focus();
};
$("#query").oninput = find;
$("#finder").onkeydown = (e) => {
  const options = Array.from(document.querySelectorAll("#query,#matches button"));
  if (e.key === "Enter" && e.target === $("#query")) {
    // Firefox otherwise activates the newly focused summary and collapses it again.
    e.preventDefault();
    options[1]?.click();
  }
  if (["ArrowDown", "ArrowUp"].includes(e.key)) {
    e.preventDefault();
    const idx = options.indexOf(e.target) + (e.key === "ArrowUp" ? -1 : 1);
    options[(idx + options.length) % options.length].focus();
  }
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") menu(false);
  if ((((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") || e.key === "/") && !$("dialog[open]")) {
    e.preventDefault();
    menu(false);
    $("#search").click();
  }
});
document.addEventListener("click", (e) => {
  const el = e.target.closest("a,button");
  if (!el) return;
  if (el.id === "menu") menu(true);
  if (el.id === "shade" || el.matches("#sidebar a")) menu(false);
  const { repo, run, result, to, filter: status } = el.dataset;
  if (repo) {
    selectedRepo = repo;
    render();
  }
  if (status) {
    filter = status;
    render();
  }
  if (run) launch(run);
  if (result) show(result);
  if (to) navigate(el);
});
$("#skip").onclick = (e) => {
  e.preventDefault();
  $("#content").focus();
};
window.onhashchange = () => render(true);
setInterval(tick, 1000);
setInterval(refresh, 30000);
refresh();
