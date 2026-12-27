import { el, post, tool } from "./dom.js";
import { notesButton } from "./notes.js";
import { chosenNotes, save, state } from "./store.js";
import { dayKey, daysBetween, dueMistakes, mastery, nextQuestion, recordAnswer } from "./study.js";

let chosen = null;

export const OWN = "My notes";
const MOST_OWN = 80;

// The built-in questions plus the ones made from this student's notes.
export const withOwn = (bank) => ({
  courses: { [OWN]: "Questions made from your notes", ...bank.courses },
  questions: [...bank.questions, ...state.own],
});

// `wanted` is [course, topic] from the address, such as #practice/STA323/Sign%20test
export function practicePage(builtIn, refresh, wanted, loading) {
  let bank = withOwn(builtIn);
  const [course, topic] = wanted;
  chosen = bank.courses[course] ? course : chosen ?? Object.keys(bank.courses)[0];
  const known = bank.questions.some((q) => q.course === chosen && q.topic === topic);
  const area = el("div");
  const tabs = el("div", { class: "choices" }, Object.entries(bank.courses).map(([code, name]) =>
    el("button", { type: "button", title: name, "data-course": code, onclick: () => { chosen = code; start(); } }, code)));
  const levels = el("div", { class: "levels" });

  function start(only) {
    tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.course === chosen)));
    if (chosen === OWN && !state.own.length) { area.replaceChildren(maker()); levels.replaceChildren(); return; }
    const pool = bank.questions.filter((q) => q.course === chosen && (!only || q.topic === only));
    let last;
    const next = () => { last = nextQuestion(pool, state.attempts, last?.id); 
      const done = pool.filter((q) => state.attempts.some((a) => a.id === q.id)).length;
      area.replaceChildren(quiz(last, () => { next(); if (area.getBoundingClientRect().top < 0) area.scrollIntoView(); }, () => { refresh(); drawLevels(); }, "Next question", chosen === OWN ? remove(last) : el("span", { class: "small soft" }, `${done} of ${pool.length} tried`)),
        ...(chosen === OWN ? [el("details", { class: "more", open: topic && !known }, el("summary", {}, "Make more questions"), maker())] : []));
    };
    next(); drawLevels();
  }
  function remove(question) {
    return tool("trash", "Delete", () => {
      const before = [state.own, state.mistakes[question.id]];
      const redo = () => { save(); refresh(); bank = withOwn(builtIn); start(); };
      state.own = state.own.filter((q) => q.id !== question.id); delete state.mistakes[question.id]; redo();
      area.prepend(el("p", { class: "small soft", role: "status" }, "Question deleted. ", el("button", { class: "text-button", type: "button", onclick: () => {
        state.own = before[0]; if (before[1]) state.mistakes[question.id] = before[1]; redo();
      } }, "Undo")));
    }, "risky");
  }
  function maker() {
    const topicBox = el("input", { class: "field", maxlength: 200, placeholder: "Leave empty to cover everything", value: chosen === OWN && !known ? topic : null });
    const button = el("button", { class: "main-button", type: "submit" }, "Make questions");
    const note = el("p", { class: "small soft", role: "status" });
    return el("form", { class: "maker", onsubmit: async (event) => {
      event.preventDefault(); button.disabled = true; note.className = "small soft"; note.textContent = "Reading your notes and writing questions. This takes about 10 seconds…";
      try {
        const { questions } = await post("/api/quiz", { topic: topicBox.value, count: 5, ...chosenNotes(await loading()) });
        const fresh = questions.filter((q) => !state.own.some((o) => o.id === q.id));
        state.own = [...fresh, ...state.own].slice(0, MOST_OWN); // newest first
        save();
        bank = withOwn(builtIn); start(); window.scrollTo(0, 0);
      } catch (error) { note.className = "small problem"; note.textContent = error.message; }
      button.disabled = false;
    } }, state.own.length ? "" : el("h2", {}, "Make a quiz from your notes"),
      el("p", { class: "soft" }, "Works for any course. Each question must quote your notes and pass a second check, so you may get fewer than 5."),
      notesButton(loading), el("label", {}, "Topic", topicBox), button, note);
  }
  function drawLevels() {
    const topics = [...new Set(bank.questions.filter((q) => q.course === chosen).map((q) => q.topic))];
    levels.replaceChildren(el("h2", {}, "How well you know each topic"),
      el("div", { class: "list plain" }, topics.map((name) => {
        const tries = state.attempts.filter((a) => a.course === chosen && a.topic === name).length;
        const level = Math.round(mastery(state.attempts, name, chosen) * 100);
        return el("button", { class: "level", type: "button", title: tries ? `Estimated from ${tries} ${tries === 1 ? "answer" : "answers"}` : null, onclick: () => { start(name); window.scrollTo(0, 0); } },
          el("span", {}, name), el("span", { class: "meter" }, el("i", { style: `width:${tries ? level : 0}%` })), el("span", { class: "when" }, tries ? `${level}%` : "Not tried"));
      })));
  }
  start(known ? topic : undefined);
  return el("div", { class: "page" }, el("h1", {}, "Practice"),
    el("p", {}, "Quiz yourself on any course from your own notes, or try the ready-made sets. Wrong answers tell you what you mixed up."), tabs, area, levels);
}

// Marks an answer the way a lecturer would, in pen.
function pen(kind) {
  const holder = document.createElement("template");
  const path = kind === "ring" ? "M27 5C17 1 5 6 4 17c-1 10 9 15 18 13 9-2 14-10 11-18C31 6 23 3 14 6" : "M8 27C15 20 24 12 31 6";
  holder.innerHTML = `<svg class="pen" viewBox="0 0 38 34" aria-hidden="true"><path pathLength="1" d="${path}"/></svg>`;
  return holder.content.firstChild;
}

export function quiz(question, onNext, onAnswer, nextLabel = "Next question", corner = "") {
  const after = el("div", { class: "feedback", "aria-live": "polite" });
  const options = el("div", { class: "options" }, question.options.map((option, i) =>
    el("button", { type: "button", onclick: () => pick(i) }, el("b", {}, "ABCD"[i]), el("span", {}, option.text), el("span", { class: "small" }))));

  function pick(i) {
    const right = recordAnswer(state, question, i, dayKey()); save();
    [...options.children].forEach((button, n) => {
      button.disabled = true;
      if (n === question.answer) { button.classList.add("is-right"); button.firstChild.append(pen("ring")); button.lastChild.textContent = "Correct"; }
      else if (n === i) { button.classList.add("is-wrong"); button.firstChild.append(pen("stroke")); button.lastChild.textContent = "Your answer"; }
      else button.classList.add("is-other");
    });
    const next = el("button", { class: "main-button", type: "button", onclick: onNext }, nextLabel);
    after.append(
      el("h2", { class: right ? "good" : "bad" }, right ? "Correct" : "Here's what went wrong"),
      !right ? el("p", {}, question.options[i].mistake) : "", el("p", {}, question.explanation),
      question.evidence ? el("blockquote", { class: "source small" }, question.evidence, el("br"), el("span", { class: "soft" }, question.source)) : "",
      !right ? el("p", { class: "soft small" }, "Saved to Mistakes. It comes back tomorrow.") : "", next);
    onAnswer?.(right); next.focus({ preventScroll: true });
  }
  return el("div", { class: "quiz" }, el("div", { class: "quiz-top" }, el("p", { class: "small soft" }, question.topic), corner), el("p", { class: "ask-text" }, question.question), options, after);
}

export function mistakesPage(builtIn, refresh) {
  const bank = withOwn(builtIn);
  const page = el("div", { class: "page" });
  const find = (id) => bank.questions.find((q) => q.id === id);
  const when = (due) => { const d = daysBetween(dayKey(), due); return d <= 0 ? "Due now" : d === 1 ? "Tomorrow" : `In ${d} days`; };

  function review() {
    const id = dueMistakes(state, dayKey()).find(find);
    if (!id) return overview("That's everything for today.");
    page.replaceChildren(el("h1", {}, "Mistakes"), el("div", { class: "after" }, quiz(find(id), review, refresh, "Continue")));
  }
  function overview(message) {
    const all = Object.entries(state.mistakes).filter(([id]) => find(id)).sort((a, b) => a[1].due.localeCompare(b[1].due));
    const due = all.filter(([, m]) => m.due <= dayKey()).length;
    page.replaceChildren(el("h1", {}, "Mistakes"),
      el("p", {}, message || (all.length ? "Each one comes back after 1, 3, 7 and 16 days. Get it right every time and it leaves the book."
        : "Nothing here yet. Questions you get wrong in Practice are saved here and come back until you know them.")),
      due ? el("button", { class: "main-button after", type: "button", onclick: review }, due === 1 ? "Review 1 question" : `Review ${due} questions`) : "",
      all.length ? el("div", { class: "list" }, all.map(([id, m]) => el("div", {},
        el("div", {}, el("p", {}, find(id).question), el("p", { class: "small soft" }, `${find(id).course}, ${find(id).topic}`)),
        el("span", { class: "when" }, when(m.due))))) : el("a", { class: "text-button", href: "#practice" }, "Start practising"));
  }
  overview();
  return page;
}
