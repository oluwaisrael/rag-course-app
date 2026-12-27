import { el, tool } from "./dom.js";
import { save, state } from "./store.js";
import { buildPlan, dayKey, daysBetween, dueMistakes, mastery } from "./study.js";

const nice = (key) => { const [y, m, d] = key.split("-").map(Number); return new Date(y, m - 1, d).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }); };

export function examsPage(bank, refresh) {
  const page = el("div", { class: "page" });
  const draw = () => {
    const today = dayKey();
    const exams = [...state.exams].sort((a, b) => a.date.localeCompare(b.date));
    page.replaceChildren(el("h1", {}, "Exams"),
      el("p", {}, "Set your exam date and get a topic for each day. Weak topics come up more often, and the plan changes as you practise."),
      ...exams.map((exam) => examBlock(exam, today)), form(today));
    refresh();
  };

  function examBlock(exam, today) {
    const days = daysBetween(today, exam.date);
    const remove = tool("trash", "Remove", () => { state.exams = state.exams.filter((e) => e.id !== exam.id); save(); draw(); }, "risky");
    if (days < 0) return el("section", { class: "exam" }, el("h2", {}, `${exam.course} is done`), el("div", { class: "actions" }, remove));
    if (days === 0) return el("section", { class: "exam" }, el("h2", {}, `${exam.course} is today`), el("p", { class: "after" }, "No new topics now. Read your summary once and go well."), el("div", { class: "actions" }, remove));
    const topics = exam.topics.map((name) => ({ name, mastery: mastery(state.attempts, name, exam.course) }));
    const plan = buildPlan({ topics, studied: exam.studied, today, examDate: exam.date });
    const first = plan[0], done = exam.doneOn === today;
    const canPractise = first.topics.find((t) => bank.questions.some((q) => q.course === exam.course && q.topic === t));
    const task = (day) => day.kind === "review" ? "Review everything and clear your mistakes" : day.topics.join(", ");
    const visible = done ? plan.slice(1, 8) : plan.slice(0, 7);
    return el("section", { class: "exam" },
      el("header", {}, el("span", { class: "big" }, String(days)),
        el("div", {}, el("h2", {}, `${days === 1 ? "day" : "days"} to ${exam.course}`), el("p", { class: "soft small" }, nice(exam.date)))),
      el("div", { class: "days", role: "img", "aria-label": `${days} days left. The last ${plan.filter((d) => d.kind === "review").length} are for review.` },
        plan.slice(0, 120).map((d, i) => el("i", { class: [i === 0 && "today", d.kind === "review" && "review"].filter(Boolean).join(" ") }))),
      el("div", { class: "key", "aria-hidden": "true" }, el("span", {}, "Today"), el("span", {}, "Review, then exam")),
      done && el("p", { class: "good after" }, "Today is done."),
      el("table", { class: "table schedule" }, el("tbody", {}, visible.map((day) =>
        el("tr", {}, el("td", {}, day.date === today ? "Today" : nice(day.date)), el("td", {}, task(day)))))),
      el("div", { class: "actions" },
        !done && el("button", { class: "main-button", type: "button", onclick: () => {
          exam.studied ??= {}; first.topics.forEach((t) => (exam.studied[t] = (exam.studied[t] || 0) + 1)); exam.doneOn = today; save(); draw();
        } }, "Mark today done"),
        !done && !canPractise && first.topics.length > 0 && el("a", { class: "text-button", href: `#practice/My%20notes/${encodeURIComponent(first.topics[0])}` }, "Quiz me on this"),
        !done && canPractise && el("a", { class: "text-button", href: `#practice/${encodeURIComponent(exam.course)}/${encodeURIComponent(canPractise)}` }, "Practise this topic"),
        dueMistakes(state, today).length > 0 && el("a", { class: "text-button", href: "#mistakes" }, "Review mistakes"), remove));
  }

  function form(today) {
    const topicsFor = (code) => [...new Set(bank.questions.filter((q) => q.course === code).map((q) => q.topic))].join("\n");
    const course = el("input", { class: "field", name: "course", required: true, maxlength: 40, list: "known", placeholder: "Any course code", autocomplete: "off" });
    const topics = el("textarea", { class: "field", name: "topics", required: true, rows: 5, maxlength: 2000, placeholder: "One per line" });
    let filled = "";
    course.addEventListener("input", () => {
      const known = topicsFor(course.value.trim().toUpperCase().replace(/\s/g, ""));
      if (known && (!topics.value || topics.value === filled)) topics.value = filled = known;
    });
    const node = el("form", { class: "new-exam", onsubmit: (event) => {
      event.preventDefault();
      const data = new FormData(node), code = data.get("course").trim().toUpperCase().replace(/^([A-Z]+)\s+(\d+)$/, "$1$2");
      const list = [...new Set(data.get("topics").split("\n").map((t) => t.trim()).filter(Boolean))];
      if (!code || !list.length) return;
      state.exams.push({ id: `${Date.now()}`, course: code, date: data.get("date"), topics: list, studied: {} }); save(); draw(); window.scrollTo(0, 0);
    } },
      el("h2", { class: "wide" }, state.exams.length ? "Add another exam" : "Add an exam"),
      el("label", {}, "Course", course, el("datalist", { id: "known" }, Object.keys(bank.courses).map((c) => el("option", { value: c })))),
      el("label", {}, "Exam date", el("input", { class: "field", type: "date", name: "date", required: true, min: today })),
      el("label", { class: "wide" }, "Topics to cover", topics),
      el("button", { class: "main-button", type: "submit" }, "Make my plan"));
    node.style.marginTop = state.exams.length ? "64px" : "32px";
    return node;
  }
  draw();
  return page;
}
