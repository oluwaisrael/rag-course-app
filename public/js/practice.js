import { el, post } from "./dom.js";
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
  const levels = el("div");

  function start(only) {
    tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.course === chosen)));
    if (chosen === OWN && !state.own.length) { area.replaceChildren(maker()); levels.replaceChildren(); return; }
    const pool = bank.questions.filter((q) => q.course === chosen && (!only || q.topic === only));
    let last;
    const next = () => { last = nextQuestion(pool, state.attempts, last?.id); area.replaceChildren(quiz(last, next, () => { refresh(); drawLevels(); }), ...(chosen === OWN ? [remove(last), el("div", { class: "more" }, maker())] : [])); };
    next(); drawLevels();
  }
  function remove(question) {
    return el("button", { class: "text-button small after", type: "button", onclick: () => {
      state.own = state.own.filter((q) => q.id !== question.id); delete state.mistakes[question.id];
      save(); refresh(); bank = withOwn(builtIn); start();
    } }, "Delete this question");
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
        state.own = [...fresh, ...state.own].slice(0, MOST_OWN); // newest first save();
        bank = withOwn(builtIn); start(); window.scrollTo(0, 0);
      } catch (error) { note.className = "small problem"; note.textContent = error.message; }
      button.disabled = false;
    } }, el("h2", {}, state.own.length ? "Make more questions" : "Make a quiz from your notes"),
      el("p", { class: "soft" }, "Works for any course. Each question must quote your notes and pass a second check, so you may get fewer than 5."),
      notesButton(loading), el("label", {}, "Topic", topicBox), button, note);
  }
  function drawLevels() {
    const topics = [...new Set(bank.questions.filter((q) => q.course === chosen).map((q) => q.topic))];
    levels.replaceChildren(el("h2", { class: "after" }, "How well you know each topic"),
      el("div", { class: "list" }, topics.map((name) => {
        const tries = state.attempts.filter((a) => a.course === chosen && a.topic === name).length;
        return el("div", {}, el("button", { class: "text-button", type: "button", onclick: () => { start(name); window.scrollTo(0, 0); } }, name),
          el("span", { class: "when" }, tries ? `About ${Math.round(mastery(state.attempts, name, chosen) * 100)}% from ${tries} ${tries === 1 ? "answer" : "answers"}` : "Not tried yet"));
      })));
  }
  start(known ? topic : undefined);
  levels.style.marginTop = "56px";
  return el("div", { class: "page" }, el("h1", {}, "Practice"),
    el("p", {}, "Quiz yourself on any course from your own notes, or try the ready-made sets. Wrong answers tell you what you mixed up."), tabs, area, levels);
}

export function quiz(question, onNext, onAnswer, nextLabel = "Next question") {
  const after = el("div", { class: "feedback", "aria-live": "polite" });
  const options = el("div", { class: "options" }, question.options.map((option, i) =>
    el("button", { type: "button", onclick: () => pick(i) }, el("b", {}, "ABCD"[i]), el("span", {}, option.text), el("span", { class: "small" }))));

  function pick(i) {
    const right = recordAnswer(state, question, i, dayKey()); save();
    [...options.children].forEach((button, n) => {
      button.disabled = true;
      if (n === question.answer) { button.classList.add("is-right"); button.lastChild.textContent = "Correct"; }
      else if (n === i) { button.classList.add("is-wrong"); button.lastChild.textContent = "Your answer"; }
    });
    const next = el("button", { class: "main-button", type: "button", onclick: onNext }, nextLabel);
    after.append(
      el("h2", { class: right ? "good" : "bad" }, right ? "Correct" : "Here's what went wrong"),
      !right ? el("p", {}, question.options[i].mistake) : "", el("p", {}, question.explanation),
      question.evidence ? el("blockquote", { class: "source small" }, question.evidence, el("br"), el("span", { class: "soft" }, question.source)) : "",
      !right ? el("p", { class: "soft small" }, "Saved to Mistakes. It comes back tomorrow.") : "", next);
    onAnswer?.(right); next.focus({ preventScroll: true });
  }
  return el("div", { class: "quiz" }, el("p", { class: "small soft" }, question.topic), el("p", { class: "ask-text" }, question.question), options, after);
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
