import { el } from "./dom.js";

const pct = (x) => `${Math.round(x * 100)}%`;
const range = ([a, b]) => `${pct(a)} to ${pct(b)}`;

export function resultsPage({ results, questions, courses, status }) {
  const answers = results?.answers, search = results?.retrieval, sure = answers?.calibration;
  return el("div", { class: "page results" }, el("h1", {}, "Does it work?"),
    el("p", {}, "UniRAG is tested on fixed questions with known answers. These are the measured results, including what hasn't been measured yet."),
    el("section", {}, el("h2", {}, "Finding the right passage"),
      search ? [el("p", {}, `${search.rows[0].n} questions were asked about ${search.passages} passages of lecture notes. A search counts as right when it returns the passage that holds the answer.`),
        table(["Search method", "Right one first", "In the top 5"], search.rows.map((r) => [r.name,
          cell(pct(r.recall_at_1), range(r.recall_at_1_interval)), cell(pct(r.recall_at_5), range(r.recall_at_5_interval))])),
        el("p", { class: "small soft" }, `Ranges are 95% confidence intervals. Measured ${search.date}. The questions were written with the notes open, so expect lower scores on real student questions.`),
        search.rows.length < 3 ? waiting("Search by meaning hasn't been measured yet, so there is no comparison.") : ""]
        : waiting("This hasn't been measured yet.")),
    el("section", {}, el("h2", {}, "What each part adds"),
      answers ? [el("p", {}, `The same ${answers.rows[0].n} exam questions, with one part switched off at a time. Model: ${answers.model}.`),
        table(["Version", "Correct", "p-value"], answers.rows.map((r) => [r.name, cell(pct(r.accuracy), range(r.interval)), r.p_value == null ? "" : r.p_value.toFixed(3)])),
        el("p", { class: "small soft" }, "The p-value compares each version with full UniRAG on the same questions (exact McNemar test). Below 0.05 means the gap is unlikely to be luck.")]
        : waiting("This study is built but hasn't been run yet.")),
    el("section", {}, el("h2", {}, "Can you trust its confidence?"),
      sure ? [el("p", {}, `When it says 80%, it should be right about 80% of the time. On average it was off by ${Math.round(sure.ece * 100)} points across ${sure.n} answers.`), chart(sure.bins),
        el("p", { class: "small soft" }, `Expected calibration error ${sure.ece.toFixed(3)}, Brier score ${sure.brier.toFixed(3)}. Bars show 95% intervals.`)]
        : waiting("This needs the study above. Until then, treat the confidence shown under an answer as a guess.")),
    el("section", {}, el("h2", {}, "The question set"),
      el("p", {}, `${questions} questions from ${courses} Nigerian university courses. Every wrong option is linked to the mistake behind it. ${status}`),
      el("a", { href: "/api/questions", download: "unirag-questions.json" }, "Download the questions")));
}

const waiting = (text) => el("p", { class: "soft" }, text);
const cell = (main, sub) => el("span", {}, main, el("br"), el("span", { class: "small soft" }, sub));
const table = (heads, rows) => el("div", { class: "scroll" }, el("table", { class: "table" },
  el("thead", {}, el("tr", {}, heads.map((h, i) => el("th", { class: i ? "num" : null, scope: "col" }, h)))),
  el("tbody", {}, rows.map((r) => el("tr", {}, r.map((c, i) => el("td", { class: i ? "num" : null }, c)))))));

function chart(bins) {
  const NS = "http://www.w3.org/2000/svg", x = (v) => 40 + v * 290, y = (v) => 305 - v * 290;
  const svg = document.createElementNS(NS, "svg");
  const add = (tag, attrs, text) => { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (text) n.textContent = text; svg.append(n); };
  svg.setAttribute("viewBox", "0 0 345 345"); svg.setAttribute("class", "chart"); svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", bins.map((b) => `Said ${pct(b.said)}, right ${pct(b.right)} of ${b.n}`).join(". "));
  for (const v of [0, .5, 1]) {
    add("line", { x1: x(0), x2: x(1), y1: y(v), y2: y(v), stroke: "#dce1ea" });
    add("text", { x: 34, y: y(v) + 4, "text-anchor": "end" }, pct(v)); add("text", { x: x(v), y: 322, "text-anchor": "middle" }, pct(v));
  }
  add("line", { x1: x(0), y1: y(0), x2: x(1), y2: y(1), stroke: "#59637a", "stroke-dasharray": "4 4" });
  for (const b of bins) {
    add("line", { x1: x(b.said), x2: x(b.said), y1: y(b.interval[0]), y2: y(b.interval[1]), stroke: "#2340c7", "stroke-width": 2, opacity: .4 });
    add("circle", { cx: x(b.said), cy: y(b.right), r: 6, fill: "#2340c7" });
  }
  add("text", { x: x(.5), y: 340, "text-anchor": "middle" }, "How sure it said it was"); add("text", { x: x(0) + 4, y: 11 }, "How often it was right");
  return svg;
}
