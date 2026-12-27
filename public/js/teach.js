import { el, post, tool } from "./dom.js";
import { notesButton } from "./notes.js";
import { chosenNotes, save, state } from "./store.js";

// state.teach is { topic, talk: [{ role, content }], report } or null.
export function teachPage(loading) {
  const page = el("div", { class: "page" });
  const draw = () => page.replaceChildren(...(state.teach ? lesson() : opening()));

  function opening() {
    const topic = el("input", { class: "field", required: true, maxlength: 200, placeholder: "Any topic, from any course" });
    return [el("h1", {}, "Teach it back"),
      el("p", {}, "Explain a topic to a classmate who missed the lecture. They'll keep asking until your gaps show. Then you'll see what you skipped or got wrong."),
      el("form", { class: "maker after", onsubmit: (event) => {
        event.preventDefault(); if (!topic.value.trim()) return;
        state.teach = { topic: topic.value.trim(), talk: [], report: null }; save(); draw();
      } }, el("label", {}, "What will you teach?", topic), notesButton(loading), el("button", { class: "main-button", type: "submit" }, "Start teaching"))];
  }

  function lesson() {
    const { topic, talk, report } = state.teach;
    const said = talk.map((m) => el("div", { class: m.role === "user" ? "said" : "asked" },
      el("p", { class: "small soft" }, m.role === "user" ? "You" : "Your classmate"), el("p", { class: "words" }, m.content)));
    const again = report
      ? el("button", { class: "main-button", type: "button", onclick: () => { state.teach = null; save(); draw(); } }, "Teach something else")
      : tool("mistakes", "Start over", () => { state.teach = null; save(); draw(); }, "risky");
    const head = el("h1", {}, topic);
    if (report) return [head, feedback(report), el("div", { class: "actions" }, again),
      el("details", { class: "working" }, el("summary", {}, "Show the conversation"), el("div", { class: "talk" }, said))];

    const box = el("textarea", { class: "field", rows: 5, maxlength: 6000, "aria-label": "Your explanation", placeholder: talk.length ? "Answer your classmate" : "Start from the beginning, in your own words" });
    const note = el("p", { class: "small soft", role: "status" });
    const reply = el("button", { class: "main-button", type: "submit" }, talk.length ? "Reply" : "Explain");
    const finish = el("button", { class: "text-button", type: "button", onclick: () => send(true) }, "Finish and see my gaps");
    finish.hidden = !talk.length;

    async function send(done) {
      const words = box.value.trim();
      if (!words && !done) return;
      const next = words ? [...state.teach.talk, { role: "user", content: words }] : state.teach.talk;
      const lessonNow = state.teach;
      [reply, finish, box, again].forEach((x) => (x.disabled = true));
      note.className = "small soft"; note.textContent = done ? "Going through what you said…" : "Your classmate is thinking…";
      try {
        const found = await post("/api/teach", { topic, talk: next.slice(-30), finish: done, ...chosenNotes(await loading()) });
        if (state.teach !== lessonNow) return;
        state.teach = done ? { topic, talk: next, report: found.report }
          : { topic, talk: [...next, { role: "assistant", content: found.question }], report: null };
        save(); draw();
        if (done) window.scrollTo(0, 0);
        else { page.querySelector("textarea").focus({ preventScroll: true }); page.querySelector(".asked:last-of-type")?.scrollIntoView({ block: "center" }); }
      } catch (error) {
        note.className = "small problem"; note.textContent = error.message;
        [reply, finish, box, again].forEach((x) => (x.disabled = false));
      }
    }
    return [head, el("p", {}, talk.length ? "Your classmate won't tell you if you're wrong. Finish when you're ready." : "Imagine they know nothing about it."),
      el("div", { class: "talk", "aria-live": "polite" }, said),
      el("form", { class: "maker", onsubmit: (event) => { event.preventDefault(); send(false); } }, box, el("div", { class: "actions" }, reply, finish, again), note)];
  }

  function feedback(report) {
    const list = (title, tone, items) => items.length ? el("section", {}, el("h2", { class: tone }, title), el("ul", {}, items.map((i) => el("li", {}, i)))) : "";
    const nothing = !report.wrong.length && !report.missing.length;
    return el("div", { class: "report" },
      report.wrong.length ? el("section", {}, el("h2", { class: "bad" }, "Got wrong"), el("ul", {}, report.wrong.map((w) =>
        el("li", {}, el("span", { class: "soft" }, `You said: ${w.said}`), el("br"), w.correct)))) : "",
      list("Left out", "", report.missing), list("Explained well", "good", report.clear),
      nothing ? el("p", {}, "No gaps found. Try a harder topic.") : "",
      report.next ? el("section", {}, el("h2", {}, "Next"), el("p", {}, report.next)) : "",
      el("p", { class: "small soft" }, "This feedback comes from AI and can be wrong. Check anything surprising in your notes."));
  }
  draw();
  return page;
}
