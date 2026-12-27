import { askPage } from "./ask.js";
import { el, getJSON } from "./dom.js";
import { examsPage } from "./exams.js";
import { mistakesPage, practicePage } from "./practice.js";
import { resultsPage } from "./results.js";
import { teachPage } from "./teach.js";
import { loadFiles, state } from "./store.js";
import { dayKey, daysBetween, dueMistakes } from "./study.js";

const main = document.getElementById("main");
const cache = {};
const once = (url) => (cache[url] ??= getJSON(url).catch((error) => { delete cache[url]; throw error; }));
const PAGES = {
  ask: ["Ask", async () => askPage(once("/api/status"))],
  practice: ["Practice", async (rest) => practicePage(await once("/api/questions"), refresh, rest, () => once("/api/status"))],
  teach: ["Teach", async () => teachPage(() => once("/api/status"))],
  mistakes: ["Mistakes", async () => mistakesPage(await once("/api/questions"), refresh)],
  exams: ["Exams", async () => examsPage(await once("/api/questions"), refresh)],
  results: ["Results", async () => resultsPage(await once("/api/results"))],
};

function refresh() {
  const today = dayKey(), due = dueMistakes(state, today).length;
  const badge = document.getElementById("due"); badge.hidden = !due; badge.textContent = due; badge.setAttribute("aria-label", `${due} due`);
  const next = state.exams.filter((e) => e.date >= today).sort((a, b) => a.date.localeCompare(b.date))[0];
  const box = document.getElementById("next-exam"); box.hidden = !next;
  if (next) { const d = daysBetween(today, next.date); box.replaceChildren(el("strong", {}, String(d)), `${d === 1 ? "day" : "days"} to ${next.course}`); }
}

let visit = 0;
async function show() {
  const mine = ++visit;
  const [name, ...rest] = location.hash.slice(1).split("/").map(decodeURIComponent);
  const key = Object.hasOwn(PAGES, name) ? name : "ask", [title, build] = PAGES[key];
  document.title = key === "ask" ? "UniRAG" : `${title} | UniRAG`;
  document.querySelectorAll(".side nav a, .to-results").forEach((a) => a.getAttribute("href") === `#${key}` ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  // Only seen if the server is slow to wake up.
  const slow = setTimeout(() => mine === visit && main.replaceChildren(el("div", { class: "page", "aria-busy": "true" },
    el("h1", {}, title), ...Array.from({ length: 5 }, () => el("div", { class: "bone" })))), 200);
  try {
    const page = await build(rest); clearTimeout(slow);
    if (mine === visit) { main.replaceChildren(page); window.scrollTo(0, 0); if (key === "ask" && state.thread.length) page.querySelector(".turn:last-child")?.scrollIntoView(); }
  } catch (error) {
    clearTimeout(slow);
    if (mine === visit) main.replaceChildren(el("div", { class: "page" }, el("h1", {}, "This page didn't load"), el("p", {}, error.message), el("button", { class: "main-button after", type: "button", onclick: show }, "Try again")));
  }
  refresh();
}
addEventListener("hashchange", show);
document.addEventListener("visibilitychange", () => document.hidden || refresh());
await loadFiles();
show();
