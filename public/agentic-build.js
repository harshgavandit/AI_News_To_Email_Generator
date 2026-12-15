// "Agentic build" intro: named cursor agents rebuild the homepage in front of the reader. They draw every
// panel, type every heading and line, place images and copy repeated cards, then the page goes live.
// Purely visual and client-side: no AI, no network calls, and the real content is already loaded.
// Plays once per browser session on wide screens; never for reduced motion, bots or deep links.
// Esc skips. ?agents=build|pipeline|merged forces a mode, ?agents=0 turns it off.
//   build    – agents rebuild the page (option 1)
//   pipeline – agents show how today's desk was made, with the real numbers from the latest update (option 2)
//   merged   – the pipeline first, then the same agents build the page
import { readHomeOverview } from "./home-overview.js";

const SEEN = "informa-agentic-seen";
const CAST = [
  ["Planner", "#fb923c"], ["Crawler", "#38bdf8"], ["Deduper", "#4ade80"], ["Fact-checker", "#fb7185"],
  ["Router", "#a78bfa"], ["Ranker", "#facc15"], ["Editor", "#2dd4bf"], ["Source verifier", "#f472b6"],
  ["Summarizer", "#60a5fa"], ["Curator", "#e879f9"], ["Designer", "#a3e635"], ["Publisher", "#fdba74"],
  ["Indexer", "#5eead4"], ["Orchestrator", "#c4b5fd"], ["Validator", "#fde047"], ["Scout", "#f9a8d4"],
];
const MEDIA = /^(img|svg|video|canvas|picture|iframe)$/i;
const SIDES = ["top", "right", "bottom", "left"];
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const onScreen = (box) => box.width > 0 && box.bottom > 8 && box.top < innerHeight - 8 && box.right > 0 && box.left < innerWidth;
const centre = (box) => ({ x: box.left + box.width / 2, y: box.top + box.height / 2 });
const safeY = (y) => clamp(y, 12, innerHeight - 24);

function size(node, x, y, width, height) {
  node.style.transform = `translate3d(${x}px, ${y}px, 0)`;
  node.style.width = `${Math.max(0, width)}px`;
  node.style.height = `${Math.max(0, height)}px`;
}

function alpha(color) {
  if (!color || color === "transparent") return 0;
  const match = color.match(/rgba?\(([^)]+)\)/);
  if (!match) return 1;
  const parts = match[1].split(/[\s,/]+/).filter(Boolean);
  return parts.length < 4 ? 1 : parts[3].endsWith("%") ? parseFloat(parts[3]) / 100 : parseFloat(parts[3]);
}
const painted = (style) => style.backgroundImage !== "none" || alpha(style.backgroundColor) > 0.02 || style.boxShadow !== "none" ||
  SIDES.some((side) => parseFloat(style.getPropertyValue(`border-${side}-width`)) > 0 && alpha(style.getPropertyValue(`border-${side}-color`)) > 0.02);

const MODES = { 1: "build", build: "build", pipeline: "pipeline", merged: "merged" };
function chosenMode() {
  const params = new URLSearchParams(location.search);
  const asked = MODES[params.get("agents")];
  if (asked) return asked;
  if (params.get("agents") === "0" || location.pathname !== "/" || location.hash) return null;
  if (navigator.webdriver || /bot|crawl|spider|slurp|lighthouse|headless|preview/i.test(navigator.userAgent)) return null;
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || !matchMedia("(min-width: 1024px)").matches) return null;
  try { return sessionStorage.getItem(SEEN) !== "1" ? "merged" : null; } catch { return null; }
}

const make = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
};
const short = (text) => {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > 22 ? `${clean.slice(0, 21)}…` : clean;
};

// Every visible element that paints something becomes a task: text to type, a panel to draw, media to place.
function collect(root) {
  const tasks = [];
  const byNode = new Map();
  const walk = (element, parent) => {
    if (element.matches("[data-ae-ui], noscript, script, style, template, dialog:not([open])")) return;
    const style = getComputedStyle(element);
    if (style.display === "none" || style.visibility === "hidden" || element.hidden) return;
    const box = element.getBoundingClientRect();
    let task = null;
    if (element !== root && box.width >= 3 && box.height >= 3) {
      let kind = null;
      if (MEDIA.test(element.tagName)) kind = "media";
      else if ([...element.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && child.textContent.trim()))
        kind = painted(style) ? "solid" : "text";
      else if (painted(style)) kind = "box";
      if (kind) {
        task = { el: element, kind, parent, dup: null, state: 0, auto: kind === "media" && box.width * box.height < 1200 };
        const previous = element.previousElementSibling;
        const twin = previous && byNode.get(previous);
        if (twin && twin.kind === kind && kind !== "text" && kind !== "media" && previous.className === element.className &&
            previous.tagName === element.tagName) task.dup = twin;
        tasks.push(task);
        byNode.set(element, task);
      }
    }
    if (!task || task.kind === "box") for (const child of element.children) walk(child, task || parent);
  };
  walk(root, null);
  return tasks;
}

class Build {
  constructor(hud, { intro = true, from = [] } = {}) {
    this.hud = hud;
    this.intro = intro;
    this.from = from;
    this.root = document.documentElement;
    this.layer = make("div", "ae-layer");
    this.layer.dataset.aeUi = "";
    this.layer.setAttribute("aria-hidden", "true");
    this.tasks = [];
    this.agents = [];
    this.timers = [];
    this.done = 0;
    this.peak = 0;
    this.cast = 0;
    this.vel = 0;
    this.speed = 2;
    this.phase = "intro";
    this.log = "booting the agents";
    this.mouse = { x: innerWidth / 2, y: innerHeight * 0.6 };
    this.lastScroll = 0;
    this.lastSpawn = 0;
    this.lastCheck = 0;
    this.lastY = scrollY;
    this.alive = true;
    this.frame = this.frame.bind(this);
    this.fit = this.fit.bind(this);
    this.onScroll = () => {
      const now = performance.now();
      const gap = Math.max(16, now - this.lastScroll);
      this.vel = Math.max(this.vel, (Math.abs(scrollY - this.lastY) / gap) * 1000);
      this.lastY = scrollY;
      this.lastScroll = now;
    };
    this.onMove = (event) => { this.mouse = { x: event.clientX, y: event.clientY }; };
  }

  later(callback, wait) { this.timers.push(setTimeout(callback, wait)); }

  start() {
    scrollTo({ top: 0, behavior: "instant" });
    this.root.dataset.agentic = "fade";
    document.body.append(this.layer);
    this.later(() => {
      if (!this.alive) return;
      this.tasks = collect(document.body);
      for (const task of this.tasks) task.el.setAttribute("data-ae", task.kind);
      this.root.dataset.agentic = "build";
      this.layer.classList.add("ae-on");
      this.trail = this.canvas("ae-fx ae-trail");
      this.links = this.canvas("ae-fx");
      this.fit();
      addEventListener("resize", this.fit);
      this.core = { x: innerWidth / 2, y: innerHeight / 2 };
      if (this.intro) this.coreNode = this.reticle();
      for (let index = 0; index < 12; index++) this.spawn(false, this.from[index % (this.from.length || 1)]);
      this.t0 = this.last = performance.now();
      this.introUntil = this.t0 + (this.intro ? 1500 : 0);
      addEventListener("scroll", this.onScroll, { passive: true });
      addEventListener("pointermove", this.onMove, { passive: true });
      // A safety net: whatever happens, the real page is back within a minute.
      this.later(() => this.destroy(), 60_000);
      this.raf = requestAnimationFrame(this.frame);
    }, this.intro ? 520 : 60);
  }

  canvas(className) {
    const canvas = make("canvas", className);
    this.layer.append(canvas);
    return canvas.getContext("2d");
  }

  fit() {
    const ratio = Math.min(2, devicePixelRatio || 1);
    for (const context of [this.trail, this.links]) {
      if (!context) continue;
      context.canvas.width = innerWidth * ratio;
      context.canvas.height = innerHeight * ratio;
      context.canvas.style.width = `${innerWidth}px`;
      context.canvas.style.height = `${innerHeight}px`;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
    }
  }

  reticle() {
    const node = make("div", "ae-core");
    node.append(make("i", "ae-ring"), make("i", "ae-ring ae-ring-2"), make("b", "", "getinformdaily.com"),
      make("small", "", "initializing 12 agents"));
    this.layer.append(node);
    return node;
  }

  spawn(fromEdge, at) {
    const [name, color] = CAST[this.cast++ % CAST.length];
    const node = make("div", "ae-agent");
    node.style.setProperty("--c", color);
    node.dataset.tool = "arrow";
    node.innerHTML =
      '<svg class="ae-cursor" data-t="arrow" viewBox="0 0 24 24"><path class="f" d="M4 2.5l15.5 9.2-6.9 1.6-3.3 6.4z"/></svg>' +
      '<svg class="ae-cursor ae-centred" data-t="cross" viewBox="0 0 24 24"><circle class="s" cx="12" cy="12" r="4.5"/><path class="s" d="M12 1.5v5M12 17.5v5M1.5 12h5M17.5 12h5"/></svg>' +
      '<svg class="ae-cursor ae-centred" data-t="beam" viewBox="0 0 24 24"><path class="s" d="M8.5 3h7M8.5 21h7M12 3v18"/></svg>';
    const tag = make("span", "ae-tag");
    const tool = make("em");
    tag.append(make("b", "", name), tool);
    node.append(tag);
    const side = fromEdge ? 2 : Math.floor(Math.random() * 4);
    const x = at ? at.x + (Math.random() - 0.5) * 40 : side === 1 ? innerWidth + 30 : side === 3 ? -30 : Math.random() * innerWidth;
    const y = at ? at.y + (Math.random() - 0.5) * 40 : side === 0 ? -30 : side === 2 ? innerHeight + 30 : Math.random() * innerHeight;
    const agent = { x, y, px: x, py: y, gx: x, gy: y, seed: Math.random(), color, name, node, tool, job: null,
      restUntil: 0, leaving: false, idleSince: performance.now() };
    this.place(agent);
    this.layer.append(node);
    this.agents.push(agent);
    this.peak = Math.max(this.peak, this.agents.filter((item) => !item.leaving).length);
  }

  place(agent) { agent.node.style.transform = `translate3d(${agent.x.toFixed(1)}px, ${agent.y.toFixed(1)}px, 0)`; }

  setTool(agent, tool, label) {
    if (agent.node.dataset.tool !== tool) agent.node.dataset.tool = tool;
    if (agent.tool.textContent !== label) agent.tool.textContent = label;
  }

  // More agents join while the reader scrolls fast, and drift away again when the work dries up.
  scale(now) {
    const active = this.agents.filter((agent) => !agent.leaving);
    const wanted = 12 + Math.min(7, Math.floor(this.vel / 900));
    if (active.length < wanted && now - this.lastSpawn > 140) {
      this.lastSpawn = now;
      this.spawn(true);
    } else if (active.length > wanted) {
      const idle = active.find((agent) => !agent.job && now - agent.idleSince > 1200);
      if (idle) idle.leaving = true;
    }
  }

  assign(now) {
    const free = this.agents.filter((agent) => !agent.job && !agent.leaving && now >= agent.restUntil);
    if (!free.length) return;
    const boxes = new Map();
    const rect = (task) => {
      let box = boxes.get(task);
      if (!box) boxes.set(task, (box = task.el.getBoundingClientRect()));
      return box;
    };
    const ready = [];
    for (const task of this.tasks) {
      if (task.state) continue;
      if (!task.el.isConnected) { task.state = 2; this.done++; continue; }
      const box = rect(task);
      if (box.width > 0 && box.bottom <= 8) { this.reveal(task, false); continue; }
      if (!onScreen(box)) continue;
      if (task.parent && task.parent.state !== 2 && task.parent.el.isConnected && onScreen(rect(task.parent))) continue;
      if (task.dup && task.dup.state !== 2 && task.dup.el.isConnected && onScreen(rect(task.dup))) continue;
      if (task.auto) { this.reveal(task, true); continue; }
      ready.push({ task, box });
    }
    for (const agent of free) {
      if (!ready.length) break;
      let best = 0;
      let score = Infinity;
      ready.forEach(({ box }, index) => {
        const value = box.top + Math.hypot(box.left - agent.x, box.top - agent.y) * 0.55;
        if (value < score) { score = value; best = index; }
      });
      const [{ task, box }] = ready.splice(best, 1);
      this.begin(agent, task, box, now);
    }
  }

  begin(agent, task, box, now) {
    task.state = 1;
    const target = task.dup ? centre(task.dup.el.getBoundingClientRect()) : { x: box.left, y: box.top };
    const distance = Math.hypot(target.x - agent.x, target.y - agent.y);
    agent.job = { task, phase: 0, t0: now, dur: ((box.width * box.height < 2200 ? 150 : 230) + Math.min(460, distance * 0.34)) / this.speed,
      sx: agent.x, sy: agent.y, bend: (Math.random() - 0.5) * 0.5, nodes: [], lines: 1, lh: box.height };
    const tag = task.el.tagName.toLowerCase();
    const action = task.dup ? "duplicate()" : task.kind === "text" ? `type("${short(task.el.textContent || "")}")`
      : task.kind === "media" ? `place(<${tag}>)` : `draw_rect(${Math.round(box.width)}×${Math.round(box.height)})`;
    this.log = `${agent.name} › ${action}`;
  }

  node(className, agent) {
    const node = make("div", className);
    node.style.setProperty("--c", agent.color);
    this.layer.insertBefore(node, this.trail.canvas);
    return node;
  }

  badge(job, agent, text) {
    const badge = job.nodes[1];
    if (!badge) return;
    badge.textContent = text;
    badge.style.transform = `translate3d(${agent.gx + 14}px, ${agent.gy + 16}px, 0)`;
  }

  work(agent, now) {
    const job = agent.job;
    const task = job.task;
    if (!task.el.isConnected) return this.finish(agent, now, false);
    const box = task.el.getBoundingClientRect();
    const t = clamp((now - job.t0) / job.dur, 0, 1);
    if (job.phase === 0) {
      // Travel on a gentle curve to the element's corner (or the twin it copies).
      const target = task.dup ? centre(task.dup.el.getBoundingClientRect()) : task.kind === "media" ? centre(box) : { x: box.left, y: box.top };
      const ty = safeY(target.y);
      const k = ease(t);
      const cx = (job.sx + target.x) / 2 - (ty - job.sy) * job.bend;
      const cy = (job.sy + ty) / 2 + (target.x - job.sx) * job.bend;
      agent.gx = (1 - k) * (1 - k) * job.sx + 2 * (1 - k) * k * cx + k * k * target.x;
      agent.gy = (1 - k) * (1 - k) * job.sy + 2 * (1 - k) * k * cy + k * k * ty;
      this.setTool(agent, "arrow", "");
      if (t >= 1) this.startWork(agent, job, box, now);
      return;
    }
    const shape = job.nodes[0];
    if (task.dup) {
      const from = task.dup.el.getBoundingClientRect();
      const k = ease(t);
      const x = from.left + (box.left - from.left) * k;
      const y = from.top + (box.top - from.top) * k;
      size(shape, x, y, box.width, box.height);
      agent.gx = x + box.width / 2;
      agent.gy = safeY(y + box.height / 2);
      this.badge(job, agent, "⌥ copy");
    } else if (task.kind === "text") {
      const progress = t * job.lines;
      const line = Math.min(job.lines - 1, Math.floor(progress));
      const part = t >= 1 ? 1 : progress - line;
      task.el.style.setProperty("--ae-y", `${line * job.lh}px`);
      task.el.style.setProperty("--ae-x", `${(part * 100).toFixed(2)}%`);
      const x = box.left + part * box.width;
      const y = box.top + line * job.lh;
      shape.style.transform = `translate3d(${x}px, ${y}px, 0)`;
      agent.gx = x + 3;
      agent.gy = safeY(y + job.lh / 2);
    } else if (task.kind === "media") {
      size(shape, box.left, box.top, box.width, box.height);
      shape.style.opacity = String(Math.sin(t * Math.PI));
      agent.gx = box.left + box.width / 2;
      agent.gy = safeY(box.top + box.height / 2);
    } else {
      const k = 1 - Math.pow(1 - t, 3);
      const width = box.width * k;
      const height = box.height * k;
      size(shape, box.left, box.top, width, height);
      agent.gx = box.left + width;
      agent.gy = safeY(box.top + height);
      this.badge(job, agent, `${Math.round(width)} × ${Math.round(height)}`);
    }
    if (t >= 1) this.finish(agent, now, true);
  }

  startWork(agent, job, box, now) {
    const task = job.task;
    job.phase = 1;
    job.t0 = now;
    const small = box.width * box.height < 2200;
    if (task.kind === "text") {
      const style = getComputedStyle(task.el);
      const lineHeight = parseFloat(style.lineHeight) || parseFloat(style.fontSize) * 1.3 || 16;
      job.lines = style.display.startsWith("inline") && style.display !== "inline-block" ? 1 : Math.max(1, Math.round(box.height / lineHeight));
      job.lh = box.height / job.lines;
      task.el.style.setProperty("--ae-lh", `${job.lh}px`);
      task.el.style.setProperty("--ae-x", "0%");
      task.el.style.setProperty("--ae-y", "0px");
      task.el.setAttribute("data-ae-typing", "");
      const caret = this.node("ae-caret", agent);
      caret.style.height = `${job.lh}px`;
      job.nodes.push(caret);
      job.dur = clamp((task.el.textContent || "").trim().length * 12, 240, 1200) / this.speed;
      this.setTool(agent, "beam", "type");
    } else {
      const shape = this.node(task.dup ? "ae-box ae-dup" : "ae-box", agent);
      shape.style.width = shape.style.height = "0px";
      job.nodes.push(shape, this.node("ae-badge", agent));
      job.dur = (task.dup ? 380 : task.kind === "media" ? 260 : small ? 170 : 300 + Math.min(460, (box.width + box.height) * 0.26)) / this.speed;
      this.setTool(agent, task.dup || task.kind === "media" ? "arrow" : "cross",
        task.dup ? "duplicate" : task.kind === "media" ? "place" : "draw");
      if (task.kind === "media") job.nodes[1].style.display = "none";
    }
  }

  finish(agent, now, built) {
    const { task, nodes } = agent.job;
    agent.job = null;
    agent.restUntil = now + 80 / this.speed;
    agent.idleSince = now;
    for (const node of nodes)
      node.animate([{ opacity: node.style.opacity || 1 }, { opacity: 0 }], { duration: 400, easing: "ease-out" })
        .addEventListener("finish", () => node.remove());
    if (built && task.kind === "box" && !task.dup) this.sweep(task.el.getBoundingClientRect(), agent.color);
    this.reveal(task, built);
  }

  clear(element) {
    element.removeAttribute("data-ae");
    element.removeAttribute("data-ae-typing");
    for (const name of ["--ae-x", "--ae-y", "--ae-lh"]) element.style.removeProperty(name);
  }

  reveal(task, animate, gentle = false) {
    this.clear(task.el);
    if (task.state !== 2) this.done++;
    task.state = 2;
    if (!animate || !task.el.isConnected || task.kind === "text") return;
    if (gentle) {
      task.el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 420, easing: "ease-out" });
      return;
    }
    const box = task.el.getBoundingClientRect();
    const small = box.width * box.height < 160_000;
    task.el.animate([
      { opacity: 0, filter: `${small ? "blur(5px) " : ""}brightness(1.6)` },
      { opacity: 1, filter: "none" },
    ], { duration: small ? 380 : 520, easing: "cubic-bezier(.2, .8, .2, 1)" });
  }

  sweep(box, color) {
    if (box.height < 24 || !onScreen(box)) return;
    const scan = make("div", "ae-scan");
    scan.style.setProperty("--c", color);
    size(scan, box.left, box.top, box.width, box.height);
    this.layer.insertBefore(scan, this.layer.firstChild);
    scan.animate([{ backgroundPosition: "0 -60px", opacity: 1 }, { backgroundPosition: `0 ${box.height}px`, opacity: 0.2 }],
      { duration: Math.min(900, 380 + box.height * 0.6), easing: "cubic-bezier(.4, 0, .2, 1)" })
      .addEventListener("finish", () => scan.remove());
  }

  shockwave(x, y) {
    const wave = make("div", "ae-wave");
    wave.style.transform = `translate3d(${x}px, ${y}px, 0)`;
    this.layer.append(wave);
    this.later(() => wave.remove(), 1400);
  }

  step(agent, now, delta) {
    let pull = 0.22;
    if (agent.job) this.work(agent, now);
    else {
      pull = 0.07;
      if (agent.leaving) agent.gy = innerHeight + 80;
      else if (this.phase === "intro") {
        const angle = agent.seed * Math.PI * 2 + (now - this.t0) * 0.0022 * this.speed;
        const radius = 80 + agent.seed * 70;
        agent.gx = this.core.x + Math.cos(angle) * radius * 1.5;
        agent.gy = this.core.y + Math.sin(angle) * radius * 0.75;
        pull = 0.12;
      } else if (this.phase === "done") {
        const angle = agent.seed * Math.PI * 2 + now * 0.001;
        const radius = 40 + agent.seed * 56;
        agent.gx = this.mouse.x + Math.cos(angle) * radius;
        agent.gy = this.mouse.y + Math.sin(angle) * radius;
      } else if (this.phase === "waiting") {
        agent.gx = innerWidth * (0.1 + agent.seed * 0.8);
        agent.gy = innerHeight - 110 + Math.sin(now * 0.0018 + agent.seed * 9) * 14;
      } else {
        agent.gx += Math.sin(now * 0.0011 + agent.seed * 9) * 0.25;
        agent.gy += Math.cos(now * 0.0009 + agent.seed * 7) * 0.25;
        pull = 0.05;
      }
      this.setTool(agent, "arrow", this.phase === "waiting" ? "standby" : "");
    }
    const k = 1 - Math.pow(1 - pull, delta / 16);
    agent.px = agent.x;
    agent.py = agent.y;
    agent.x += (agent.gx - agent.x) * k;
    agent.y += (agent.gy - agent.y) * k;
    this.place(agent);
  }

  paint(delta) {
    const trail = this.trail;
    trail.globalCompositeOperation = "destination-out";
    // Trails fade by time, not frames, so they look the same on slow and fast screens.
    trail.fillStyle = `rgba(0, 0, 0, ${(1 - Math.pow(0.86, delta / 16)).toFixed(3)})`;
    trail.fillRect(0, 0, innerWidth, innerHeight);
    trail.globalCompositeOperation = "source-over";
    trail.lineWidth = 2;
    trail.lineCap = "round";
    for (const agent of this.agents) {
      trail.strokeStyle = agent.color;
      trail.globalAlpha = 0.45;
      trail.beginPath();
      trail.moveTo(agent.px, agent.py);
      trail.lineTo(agent.x, agent.y);
      trail.stroke();
    }
    trail.globalAlpha = 1;
    const links = this.links;
    links.clearRect(0, 0, innerWidth, innerHeight);
    links.lineWidth = 1;
    for (let i = 0; i < this.agents.length; i++) {
      for (let j = i + 1; j < this.agents.length; j++) {
        const a = this.agents[i];
        const b = this.agents[j];
        const distance = Math.hypot(a.x - b.x, a.y - b.y);
        if (distance > 170) continue;
        links.strokeStyle = `rgba(120, 190, 255, ${(1 - distance / 170) * 0.35})`;
        links.beginPath();
        links.moveTo(a.x, a.y);
        links.lineTo(b.x, b.y);
        links.stroke();
      }
    }
  }

  progress(now) {
    if (this.phase !== "build" && this.phase !== "waiting") return;
    if (this.done >= this.tasks.length) {
      this.phase = "done";
      this.doneAt = now;
      this.log = "Validator › build verified";
      this.shockwave(this.mouse.x, this.mouse.y);
      this.later(() => this.goLive(), 6500);
      return;
    }
    if (now - this.lastCheck < 250) return;
    this.lastCheck = now;
    const busy = this.agents.some((agent) => agent.job);
    const left = this.tasks.filter((task) => !task.state && task.el.isConnected);
    const visible = busy || left.some((task) => onScreen(task.el.getBoundingClientRect()));
    this.phase = visible ? "build" : "waiting";
    if (visible) return;
    // At the bottom of the page nothing more can come into view: reveal the rest.
    if (innerHeight + scrollY >= document.documentElement.scrollHeight - 2) for (const task of left) this.reveal(task, true, true);
  }

  frame(now) {
    if (!this.alive) return;
    try {
      const delta = Math.min(48, now - this.last);
      this.last = now;
      this.vel *= Math.pow(0.5, delta / 450);
      if (this.phase === "intro" && now >= this.introUntil) {
        this.phase = "build";
        this.log = "Planner › split the page into tasks";
        const core = this.coreNode;
        this.coreNode = null;
        core?.classList.add("ae-out");
        this.later(() => core?.remove(), 700);
      }
      if (this.phase === "build" || this.phase === "waiting") {
        this.scale(now);
        this.assign(now);
      }
      for (const agent of this.agents) this.step(agent, now, delta);
      this.agents = this.agents.filter((agent) => {
        if (agent.leaving && !agent.job && agent.y > innerHeight + 40) { agent.node.remove(); return false; }
        return true;
      });
      this.paint(delta);
      this.progress(now);
      this.hud.update(this, now);
    } catch {
      this.destroy();
      return;
    }
    this.raf = requestAnimationFrame(this.frame);
  }

  goLive() {
    if (!this.alive) return;
    this.layer.classList.add("ae-out");
    this.later(() => this.destroy(), 520);
  }

  destroy() {
    if (!this.alive) return;
    this.alive = false;
    cancelAnimationFrame(this.raf);
    this.timers.forEach(clearTimeout);
    removeEventListener("scroll", this.onScroll);
    removeEventListener("pointermove", this.onMove);
    removeEventListener("resize", this.fit);
    document.querySelectorAll("[data-ae]").forEach((element) => this.clear(element));
    this.layer.remove();
    delete this.root.dataset.agentic;
    this.hud.end(this);
  }
}

// The status bar: progress, the agent log, build speed and Skip; Replay and Go live when done.
class Hud {
  constructor() {
    this.speed = 2;
    this.node = make("div", "ae-hud");
    this.node.dataset.aeUi = "";
    this.node.setAttribute("role", "region");
    this.node.setAttribute("aria-label", "AI agents rebuilding this page");
    this.bar = make("i", "ae-bar");
    this.dot = make("span", "ae-dot");
    this.title = make("b");
    this.detail = make("small");
    this.log = make("span", "ae-log");
    this.buttons = make("span", "ae-buttons");
    const text = make("span", "ae-msg");
    text.append(this.title, this.detail);
    this.node.append(this.bar, this.dot, text, this.log, this.buttons);
    this.state = "";
  }

  button(label, action, primary = false) {
    const button = make("button", primary ? "ae-primary" : "", label);
    button.type = "button";
    button.addEventListener("click", action);
    return button;
  }

  controls(build, done) {
    if (this.state === (done ? "done" : "running")) return;
    this.state = done ? "done" : "running";
    if (done) {
      this.buttons.replaceChildren(this.button("Replay", () => run(this)), this.button("Go live", () => build.goLive(), true));
      return;
    }
    const speed = this.button(`${this.speed}×`, () => {
      this.speed = this.speed === 3 ? 1 : this.speed + 1;
      speed.textContent = `${this.speed}×`;
      build.speed = this.speed;
    });
    speed.setAttribute("aria-label", "Change build speed");
    this.buttons.replaceChildren(speed, this.button("Skip", () => build.destroy()));
  }

  update(build, now) {
    if (now - (this.lastPaint || 0) < 100) return;
    this.lastPaint = now;
    const done = build.phase === "done";
    const total = build.tasks.length || 1;
    const percent = done ? 100 : Math.round((build.done / total) * 100);
    this.bar.style.setProperty("--p", `${percent}%`);
    this.dot.classList.toggle("ae-ok", done);
    const agents = build.agents.filter((agent) => !agent.leaving).length;
    if (done) {
      this.title.textContent = "Rebuilt";
      this.detail.textContent = `by ${build.peak} agents in ${((build.doneAt - build.t0) / 1000).toFixed(1)}s`;
    } else if (build.phase === "waiting") {
      this.title.textContent = "Scroll down";
      this.detail.textContent = `agents build as you go · ${percent}%`;
    } else {
      this.title.textContent = build.phase === "intro" ? "Spinning up agents" : "Agentic build";
      this.detail.textContent = `${percent}% · ${build.done}/${total} · ${agents} agents`;
    }
    this.log.textContent = done || build.phase === "waiting" ? "" : build.log;
    this.log.hidden = !this.log.textContent;
    this.controls(build, done);
  }

  end(build) {
    if (this.build !== build) return;
    this.build = null;
    this.node.classList.add("ae-leave");
    setTimeout(() => { if (!this.build) this.node.remove(); }, 420);
  }
}

function run(hud = new Hud(), options = {}) {
  hud.build?.destroy();
  hud.state = "";
  hud.node.classList.remove("ae-leave");
  if (!hud.node.isConnected) document.body.append(hud.node);
  const build = new Build(hud, options);
  build.speed = hud.speed;
  hud.build = build;
  hud.title.textContent = "Spinning up agents";
  hud.detail.textContent = "booting";
  hud.controls(build, false);
  build.start();
  return build;
}

// Option 2: how today's desk was made, told with the real numbers from the latest update. The numbers come
// from the homepage data the page already loaded (GitHub builds it; nothing is computed here).
const STAGE_COLORS = { Crawler: "#38bdf8", Deduper: "#4ade80", "Source verifier": "#f472b6", Ranker: "#facc15", Publisher: "#fdba74" };
const CURSOR = '<svg class="ae-cursor" data-t="arrow" viewBox="0 0 24 24"><path class="f" d="M4 2.5l15.5 9.2-6.9 1.6-3.3 6.4z"/></svg>';

async function deskFacts() {
  const overview = await readHomeOverview();
  const text = (id) => document.getElementById(id)?.textContent.replace(/\s+/g, " ").trim() || "";
  const tracked = Number((text("source-health-label").match(/[\d,]+/) || ["0"])[0].replace(/,/g, ""));
  const developing = overview?.headlines?.articles || [];
  // The topic with the most official sources behind it, from "On the radar".
  const topic = [...(overview?.trending || [])].sort((a, b) => (b.official_source_count || 0) - (a.official_source_count || 0))[0];
  return {
    tracked,
    total: overview?.wire?.total || 0,
    publishers: overview?.wire?.publishers || 0,
    official: topic?.official_source_count || 0,
    officialTopic: topic?.tag || "",
    topicPublishers: topic?.source_count || 0,
    developing: developing.length,
    lead: developing[0]?.title || "",
    checked: text("edition-freshness").split(". ")[0],
    // A local copy or a quiet archive can be days old: say so instead of calling it live.
    fresh: /\btoday\b/i.test(text("edition-freshness")),
  };
}

class Pipeline {
  constructor({ merged, onDone }) {
    this.merged = merged;
    this.onDone = onDone;
    this.alive = true;
    this.timers = [];
    this.particles = [];
    this.frame = this.frame.bind(this);
  }

  later(callback, wait) { this.timers.push(setTimeout(callback, wait)); }

  stagesFrom(facts) {
    const number = (value) => Number(value).toLocaleString();
    const stages = [
      { agent: "Crawler", tool: "fetch", value: facts.tracked || 2200, plus: !facts.tracked, label: "sources checked",
        sub: facts.checked || "Feeds are checked on GitHub every hour" },
      facts.total && { agent: "Deduper", tool: "group", value: facts.total, label: "stories in the last 24 hours",
        sub: `from ${number(facts.publishers)} publishers, copies grouped together` },
      facts.official && { agent: "Source verifier", tool: "verify", value: facts.official,
        label: `official sources on ${facts.officialTopic}`,
        sub: `published on their own sites, alongside ${number(facts.topicPublishers - facts.official)} news outlets` },
      facts.developing && { agent: "Ranker", tool: "rank", value: facts.developing, label: "developing stories ranked",
        sub: facts.lead ? `Leading: ${facts.lead.length > 60 ? `${facts.lead.slice(0, 59)}…` : facts.lead}` : "ranked by how many outlets cover them" },
      { agent: "Publisher", tool: "publish", text: facts.fresh ? "Live" : "Ready", label: facts.fresh ? "today’s desk is ready" : "the desk is ready",
        sub: "built ahead of time, served from cache" },
    ];
    return stages.filter(Boolean);
  }

  async start() {
    const facts = await deskFacts();
    if (!this.alive) return;
    this.stages = this.stagesFrom(facts);
    const overlay = make("div", "ap-overlay");
    overlay.dataset.aeUi = "";
    overlay.setAttribute("role", "region");
    overlay.setAttribute("aria-label", "How today’s desk was made");
    const head = make("div", "ap-head");
    head.append(make("small", "", facts.fresh ? "How today’s desk was made" : "How the desk was made"),
      make("b", "", facts.fresh ? "Live numbers from the latest update" : "Numbers from the last update"));
    const flow = make("div", "ap-flow");
    flow.style.setProperty("--n", this.stages.length);
    this.canvas = make("canvas", "ap-stream");
    this.canvas.setAttribute("aria-hidden", "true");
    flow.append(this.canvas);
    for (const stage of this.stages) {
      const card = make("article", "ap-stage");
      card.style.setProperty("--c", STAGE_COLORS[stage.agent]);
      const chip = make("span", "ap-chip");
      chip.append(make("b", "", stage.agent), make("em", "", stage.tool));
      stage.valueNode = make("strong", "ap-value", stage.text ? "…" : "0");
      card.append(chip, stage.valueNode, make("span", "ap-label", stage.label), make("small", "ap-sub", stage.sub));
      stage.card = card;
      flow.append(card);
    }
    const foot = make("div", "ap-foot");
    this.skipButton = make("button", "", "Skip");
    this.skipButton.type = "button";
    this.skipButton.addEventListener("click", () => this.skip());
    foot.append(this.skipButton);
    overlay.append(head, flow, foot);
    document.body.append(overlay);
    this.overlay = overlay;
    this.flow = flow;
    this.fit();
    this.t0 = this.last = performance.now();
    this.stages.forEach((stage, index) => this.later(() => this.activate(stage, index), 500 + index * 950));
    this.later(() => this.finish(), 500 + this.stages.length * 950 + 900);
    this.raf = requestAnimationFrame(this.frame);
  }

  fit() {
    const box = this.flow.getBoundingClientRect();
    const ratio = Math.min(2, devicePixelRatio || 1);
    this.canvas.width = box.width * ratio;
    this.canvas.height = box.height * ratio;
    this.context = this.canvas.getContext("2d");
    this.context.setTransform(ratio, 0, 0, ratio, 0, 0);
    this.width = box.width;
    this.height = box.height;
  }

  activate(stage, index) {
    if (!this.alive) return;
    stage.card.classList.add("ap-active");
    stage.active = performance.now();
    this.stages[index - 1]?.card.classList.replace("ap-active", "ap-done");
    // The stage's agent flies in from the previous card (or the left edge) and works on it.
    const agent = make("div", "ae-agent ap-agent");
    agent.style.setProperty("--c", STAGE_COLORS[stage.agent]);
    agent.innerHTML = CURSOR;
    const tag = make("span", "ae-tag");
    tag.append(make("b", "", stage.agent), make("em", "", stage.tool));
    agent.append(tag);
    agent.dataset.tool = "arrow";
    const flowBox = this.flow.getBoundingClientRect();
    const box = stage.card.getBoundingClientRect();
    const from = index ? this.stages[index - 1].card.getBoundingClientRect() : { left: -60, top: box.top, width: 0, height: box.height };
    agent.animate([
      { transform: `translate3d(${from.left + from.width / 2 - flowBox.left}px, ${from.top + from.height - flowBox.top - 10}px, 0)` },
      { transform: `translate3d(${box.left + box.width - flowBox.left - 30}px, ${box.top + box.height - flowBox.top - 30}px, 0)` },
    ], { duration: 520, easing: "cubic-bezier(.2, .8, .2, 1)", fill: "forwards" });
    this.flow.append(agent);
  }

  frame(now) {
    if (!this.alive) return;
    const delta = Math.min(48, now - this.last);
    this.last = now;
    for (const stage of this.stages) {
      if (!stage.active || stage.text || stage.shown === stage.value) continue;
      const t = clamp((now - stage.active) / 700, 0, 1);
      stage.shown = t >= 1 ? stage.value : Math.round(stage.value * ease(t));
      stage.valueNode.textContent = `${stage.shown.toLocaleString()}${stage.plus && t >= 1 ? "+" : ""}${stage.suffix || ""}`;
    }
    for (const stage of this.stages) if (stage.text && stage.active && stage.valueNode.textContent !== stage.text) {
      if (now - stage.active > 350) stage.valueNode.textContent = stage.text;
    }
    this.stream(delta);
    this.raf = requestAnimationFrame(this.frame);
  }

  // Stories stream left to right through the stages; the Deduper folds copies together on the way.
  stream(delta) {
    const context = this.context;
    if (!context) return;
    const flowBox = this.flow.getBoundingClientRect();
    const spans = this.stages.map((stage) => {
      const box = stage.card.getBoundingClientRect();
      return { left: box.left - flowBox.left, right: box.right - flowBox.left, stage };
    });
    if (!this.finishing) for (let count = 0; count < delta / 16 * 2.4; count++)
      this.particles.push({ x: Math.max(-6, spans[0].left - 60), y: this.height / 2 + (Math.random() - 0.5) * this.height * 0.7, v: 160 + Math.random() * 260,
        color: "#9fc4ef", r: 1.2 + Math.random() * 1.6 });
    context.clearRect(0, 0, this.width, this.height);
    this.particles = this.particles.filter((particle) => {
      particle.x += (particle.v * delta) / 1000;
      const span = spans.find((item) => particle.x >= item.left && particle.x <= item.right);
      if (span && span.stage.active) {
        particle.color = STAGE_COLORS[span.stage.agent];
        if (span.stage.agent === "Deduper" && !particle.checked) {
          particle.checked = true;
          if (Math.random() < 0.4) return false;
        }
        particle.y += (this.height / 2 - particle.y) * 0.04;
      } else if (span) return particle.x < span.left + 4;
      if (particle.x > Math.min(this.width + 8, spans.at(-1).right)) return false;
      context.globalAlpha = 0.85;
      context.fillStyle = particle.color;
      context.beginPath();
      context.arc(particle.x, particle.y, particle.r, 0, Math.PI * 2);
      context.fill();
      return true;
    });
    context.globalAlpha = 1;
  }

  positions() {
    return this.stages.map(({ card }) => centre(card.getBoundingClientRect()));
  }

  finish() {
    if (!this.alive) return;
    this.finishing = true;
    this.stages.at(-1)?.card.classList.replace("ap-active", "ap-done");
    if (this.merged) {
      const positions = this.positions();
      this.overlay.classList.add("ap-handoff");
      this.later(() => this.close(positions), 650);
      return;
    }
    this.overlay.classList.add("ap-complete");
    const replay = make("button", "", "Replay");
    replay.type = "button";
    replay.addEventListener("click", () => {
      this.close();
      new Pipeline({ merged: false, onDone: this.onDone }).start();
    });
    const close = make("button", "ap-primary", "Go live");
    close.type = "button";
    close.addEventListener("click", () => this.close());
    this.skipButton.replaceWith(replay, close);
    this.later(() => this.close(), 7000);
  }

  skip() {
    this.onDone = null;
    this.close();
  }

  close(positions = []) {
    if (!this.alive) return;
    this.alive = false;
    cancelAnimationFrame(this.raf);
    this.timers.forEach(clearTimeout);
    const overlay = this.overlay;
    if (overlay) {
      overlay.classList.add("ap-leave");
      setTimeout(() => overlay.remove(), 450);
    }
    this.onDone?.(positions);
  }
}

const mode = chosenMode();
if (mode) {
  const begin = () => setTimeout(() => {
    try { sessionStorage.setItem(SEEN, "1"); } catch {}
    const hud = new Hud();
    let pipeline = null;
    addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      pipeline?.skip();
      hud.build?.destroy();
    });
    if (mode === "build") return run(hud);
    pipeline = new Pipeline({
      merged: mode === "merged",
      onDone: (positions) => {
        pipeline = null;
        if (mode === "merged") run(hud, { intro: false, from: positions });
      },
    });
    pipeline.start();
  }, 700);
  if (document.readyState === "complete") begin();
  else addEventListener("load", begin, { once: true });
}
