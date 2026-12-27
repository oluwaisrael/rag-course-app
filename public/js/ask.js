import { el, prose, tool } from "./dom.js";
import { icon } from "./icons.js";
import { addNotes, mineId } from "./notes.js";
import { chosenNotes, files, removeFile, save, state } from "./store.js";

const STARTERS = [
  "Summarise my notes into the points most likely to come out in an exam",
  "Explain supply and demand like I'm new to it, with a Lagos example",
  "Integrate x² from 0 to 3 and show every step",
];
const DID = { search_notes: "Searched your notes", calculate: "Calculated", search_wikipedia: "Checked Wikipedia" };
let busy = false;

const OFFLINE = "The tutor isn't connected yet. Practice, Mistakes and Exams all work now.";

// Shown at once. The list of course files arrives when the server answers.
export function askPage(loading) {
  let status = { ai: true, files: [] };
  const page = el("div", { class: "ask" });
  const thread = el("div", { class: "thread", "aria-live": "polite" });
  const box = el("textarea", { rows: 1, maxlength: 4000, "aria-label": "Your question", placeholder: "Ask anything from your course" });
  const send = el("button", { class: "main-button", type: "submit" }, "Ask");
  const picker = el("input", { type: "file", accept: ".pdf,.docx,.md,.txt", multiple: true, hidden: true });
  const camera = el("input", { type: "file", accept: "image/*", hidden: true });
  const preview = el("div", { class: "photo", hidden: true });
  let photo = null;
  const note = el("p", { class: "small soft", role: "status" });
  const notes = el("div", { class: "notes", hidden: true });
  const toggle = tool("book", "", () => {
    notes.hidden = !notes.hidden; toggle.setAttribute("aria-expanded", String(!notes.hidden));
  });
  toggle.setAttribute("aria-expanded", "false");
  const starters = el("div", { class: "starters" }, STARTERS.map((text) =>
    el("button", { type: "button", onclick: () => { box.value = text; grow(); box.focus(); } }, text)));
  const fresh = tool("fresh", "New chat", () => { if (busy) return; state.thread = []; save(); draw(); box.focus(); }, "brief");
  fresh.setAttribute("aria-label", "New chat");

  const form = el("form", { class: "composer", onsubmit: (event) => { event.preventDefault(); ask(); } },
    preview, box, el("div", { class: "row" }, tool("notes", "Notes", () => picker.click(), "brief"),
      tool("photo", "Photo", () => camera.click(), "brief"), toggle, fresh, send),
    notes, picker, camera);
  const [addNote, addPhoto] = form.querySelectorAll(".row .tool");
  addNote.setAttribute("aria-label", "Add notes"); addPhoto.setAttribute("aria-label", "Add photo");

  const grow = () => { box.style.height = "auto"; box.style.height = `${box.scrollHeight}px`; };
  box.addEventListener("input", grow);
  box.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); ask(); }
  });
  picker.addEventListener("change", async () => {
    const chosen = [...picker.files]; picker.value = "";
    for (const file of chosen) await upload(file);
  });

  camera.addEventListener("change", async () => {
    const [file] = camera.files; camera.value = "";
    if (!file) return;
    try { setPhoto(await shrink(file)); note.textContent = ""; }
    catch { note.className = "small problem"; note.textContent = "That photo can't be opened. Try a JPG or PNG."; }
  });
  function setPhoto(data) {
    photo = data; preview.hidden = !data; preview.replaceChildren();
    if (!data) return;
    preview.append(el("img", { src: `data:image/jpeg;base64,${data}`, alt: "Your photo" }),
      tool("close", "Remove photo", () => setPhoto(null)));
    box.placeholder = "Question (optional)";
  }

  async function upload(file) {
    note.className = "small soft"; note.textContent = `Reading ${file.name}…`;
    try {
      note.textContent = await addNotes(file, (await loading).files);
    } catch (error) { note.className = "small problem"; note.textContent = error.message; }
    drawNotes();
  }

  function drawNotes() {
    const row = (id, label, remove) => el("label", {},
      el("input", { type: "checkbox", checked: !state.off.includes(id), onchange: (event) => {
        state.off = state.off.filter((x) => x !== id); if (!event.target.checked) state.off.push(id);
        save(); drawNotes(); notes.querySelector(`[data-id="${CSS.escape(id)}"]`)?.focus();
      }, "data-id": id }), el("span", {}, label), remove);
    const mine = [...files.keys()].map((name) => row(mineId(name), name,
      el("button", { type: "button", class: "remove", onclick: async () => { await removeFile(name); drawNotes(); } }, "Remove")));
    notes.replaceChildren(...mine, ...status.files.map((id) => row(id, `Sample: ${id}`)));
    const ids = [...[...files.keys()].map(mineId), ...status.files];
    const on = ids.filter((id) => !state.off.includes(id)).length;
    toggle.hidden = !ids.length;
    toggle.lastChild.textContent = `Using ${on}`; toggle.setAttribute("aria-label", `Using ${on} of ${ids.length} notes. Choose which`);
  }

  function turn(question, answer) {
    return el("article", { class: "turn" }, el("h2", {}, question), answer);
  }

  function draw() {
    const isEmpty = !state.thread.length;
    page.classList.toggle("empty", isEmpty); fresh.hidden = isEmpty;
    thread.replaceChildren(...(isEmpty ? [el("h1", {}, "Oya, what are we revising?")]
      : state.thread.map((t) => turn(t.question, answerBlock(t)))));
    starters.hidden = !isEmpty;
  }

  async function ask() {
    const question = box.value.trim() || (photo ? "Mark my working" : "");
    if (!question || busy) return;
    busy = true; send.disabled = true; note.textContent = "";
    await loading.catch(() => {});
    if (!status.ai) { note.className = "small problem"; note.textContent = OFFLINE; busy = send.disabled = false; return; }
    const sent = photo;
    box.value = ""; box.placeholder = "Ask anything from your course"; setPhoto(null); grow();
    const live = el("div", { class: "live" }, el("p", {}, "Thinking"));
    if (!state.thread.length) { thread.replaceChildren(); page.classList.remove("empty"); starters.hidden = true; }
    const article = turn(question, live);
    thread.append(article); article.scrollIntoView({ block: "start" });
    const steps = [];
    try {
      const reply = await request(question, sent, (step) => {
        if (step) steps.push(step); else steps.length = 0; // null means it started again
        live.replaceChildren(...steps.map((s) => el("p", {}, `${DID[s.tool] || s.tool}: ${s.input.split("\n")[0].slice(0, 90)}`)), el("p", {}, "Thinking"));
      });
      const done = { question, steps, ...reply };
      state.thread = [...state.thread, done].slice(-20); save();
      fresh.hidden = false;
      live.replaceWith(answerBlock(done));
    } catch (error) {
      live.replaceWith(el("p", { class: "problem" }, error.message));
      if (!box.value) { box.value = question; if (sent) setPhoto(sent); grow(); }
    } finally { busy = false; send.disabled = false; }
  }

  async function request(question, sent, onStep) {
    const history = state.thread.slice(-2).flatMap((t) => [
      { role: "user", content: t.question }, { role: "assistant", content: t.answer.slice(0, 20000) }]);
    let reply;
    try {
      reply = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, photo: sent, history, ...chosenNotes(status) }) });
    } catch { throw new Error("You seem to be offline. Check your connection and try again."); }
    if (!reply.ok) {
      const data = await reply.json().catch(() => ({}));
      throw new Error(typeof data.detail === "string" ? data.detail : "The question couldn't be sent. Untick some notes and try again.");
    }
    const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
    let waiting = "";
    for (;;) {
      const { value, done } = await reader.read();
      waiting += value || "";
      const lines = waiting.split("\n"); waiting = lines.pop();
      for (const text of lines.filter(Boolean)) {
        const event = JSON.parse(text);
        if (event.error) throw new Error(event.error);
        if (event.answer) return event;
        onStep(event.restart ? null : event.step);
      }
      if (done) throw new Error("The connection dropped before the answer arrived. Try again.");
    }
  }

  page.append(thread, el("div", { class: "dock" }, form, note), starters);
  draw(); drawNotes();
  loading.then((found) => { status = found; drawNotes(); if (!status.ai) note.textContent = OFFLINE; })
    .catch((error) => { note.className = "small problem"; note.textContent = error.message; });
  return page;
}

// Phone photos are huge. 1600px is plenty to read handwriting and saves data.
async function shrink(file) {
  const picture = await createImageBitmap(file, { imageOrientation: "from-image" });
  const canvas = document.createElement("canvas");
  for (let longest = 1600, quality = 0.85; ; longest *= 0.8, quality = 0.7) {
    const scale = Math.min(1, longest / Math.max(picture.width, picture.height));
    canvas.width = Math.round(picture.width * scale); canvas.height = Math.round(picture.height * scale);
    canvas.getContext("2d").drawImage(picture, 0, 0, canvas.width, canvas.height);
    const data = canvas.toDataURL("image/jpeg", quality).split(",")[1];
    if (data.length < 1_900_000) return data;
  }
}

function answerBlock(turn) {
  const text = prose(turn.answer);
  const shown = el("div");
  text.addEventListener("click", (event) => {
    const chip = event.target.closest(".cite"); if (!chip) return;
    const source = turn.sources.find((s) => s.label === chip.dataset.source); if (!source) return;
    const wasOpen = chip.getAttribute("aria-expanded") === "true";
    text.querySelectorAll(".cite").forEach((c) => c.setAttribute("aria-expanded", "false"));
    shown.replaceChildren();
    if (wasOpen) return;
    chip.setAttribute("aria-expanded", "true");
    shown.append(el("aside", { class: "source" }, el("h3", {}, source.title), el("p", { class: "small" }, source.text),
      source.url && /^https:\/\//.test(source.url) && el("a", { class: "small", href: source.url, target: "_blank", rel: "noopener noreferrer" }, "Open on Wikipedia")));
  });
  const wiki = turn.sources.some((s) => s.kind === "wikipedia");
  const sure = Number.isInteger(turn.confidence) && `The AI rated itself ${turn.confidence}% sure. That score hasn't been tested yet, so don't rely on it.`;
  const copy = tool("copy", "Copy", async () => {
    try { await navigator.clipboard.writeText(turn.answer.replace(/\s?\[S\d+\]/g, "")); } catch { return; }
    copy.replaceChildren(icon("done"), el("span", {}, "Copied"));
    setTimeout(() => copy.replaceChildren(icon("copy"), el("span", {}, "Copy")), 1600);
  });
  const steps = turn.steps.length === 1 ? "1 step" : `${turn.steps.length} steps`;
  return el("div", {}, text, shown,
    wiki && el("p", { class: "small soft after" }, "Part of this came from Wikipedia, not your notes."),
    el("div", { class: "under" }, el("details", { class: "working" },
      el("summary", {}, turn.steps.length ? `See how it got this (${steps})` : "See how it got this"),
      turn.steps.length ? "" : el("p", {}, "Answered from general knowledge, without your notes or the calculator."), sure && el("p", {}, sure),
      el("ol", {}, turn.steps.map((s) => el("li", {}, DID[s.tool] || s.tool, el("pre", {}, s.input),
        s.output.error ? el("p", { class: "problem" }, `Didn't work: ${s.output.error}`)
          : s.output.output ? el("pre", {}, s.output.output)
          : el("p", {}, s.output.results?.length ? `Found ${s.output.results.length} passages` : "Found nothing"))))), copy));
}
