import { el, getJSON, tool } from "./dom.js";
import { addFile, files, save, state } from "./store.js";

export const mineId = (name) => `Your uploads / ${name}`;

// Reads one file and keeps it in this browser. Returns a message to show.
// The sample notes step aside once a student has notes of their own.
export async function addNotes(file, samples) {
  if (file.size > 4_000_000) throw new Error(`${file.name} is over 4 MB. Split it or compress it first.`);
  const body = new FormData(); body.append("file", file);
  const read = await getJSON("/api/files", { method: "POST", body });
  if (!files.size) state.off = [...new Set([...state.off, ...samples])];
  await addFile({ name: read.name, passages: read.passages });
  state.off = state.off.filter((id) => id !== mineId(read.name)); save();
  return read.cut ? `${file.name} is long, so only the first part was added.` : `${file.name} added.`;
}

// An "Add notes" button for pages other than Ask, with the files in use below it.
export function notesButton(loading) {
  const note = el("p", { class: "small soft", role: "status" });
  const using = async () => {
    const status = await loading();
    const on = [...[...files.keys()].filter((n) => !state.off.includes(mineId(n))), ...status.files.filter((id) => !state.off.includes(id))];
    if (on.length && on.every((id) => status.files.includes(id))) return "Using the sample notes. Add your own to replace them.";
    return on.length ? `Using ${on.join(", ")}` : "No notes ticked yet.";
  };
  const show = (text, bad) => { note.className = bad ? "small problem" : "small soft"; note.textContent = text; };
  const picker = el("input", { type: "file", accept: ".pdf,.docx,.md,.txt", multiple: true, hidden: true, onchange: async () => {
    const chosen = [...picker.files]; picker.value = "";
    try {
      const { files: samples } = await loading();
      for (const file of chosen) { show(`Reading ${file.name}…`); await addNotes(file, samples); }
      show(await using());
    } catch (error) { show(error.message, true); }
  } });
  using().then((text) => show(text), () => {});
  return el("div", { class: "uses" }, tool("notes", "Add notes", () => picker.click()), note, picker);
}
