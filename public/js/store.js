// Everything about the student stays in this browser.

const KEY = "unirag";
const empty = () => ({ attempts: [], mistakes: {}, exams: [], thread: [], off: [], own: [], teach: null });

function load() {
  try { return { ...empty(), ...JSON.parse(localStorage.getItem(KEY) || "{}") }; }
  catch { return empty(); }
}
export const state = load();
export function save() {
  try { localStorage.setItem(KEY, JSON.stringify(state)); }
  catch { /* private mode or full: carry on for this visit */ }
}

// The notes to send with a request: everything the student hasn't unticked.
export const chosenNotes = (status) => ({
  files: status.files.filter((id) => !state.off.includes(id)),
  uploads: [...files.values()].filter((f) => !state.off.includes(`Your uploads / ${f.name}`)),
});

// Uploaded notes are bigger, so they go in IndexedDB.
export const files = new Map();
let database;
function open() {
  database ??= new Promise((done, fail) => {
    const request = indexedDB.open(KEY, 1);
    request.onupgradeneeded = () => request.result.createObjectStore("files", { keyPath: "name" });
    request.onsuccess = () => done(request.result);
    request.onerror = () => fail(request.error);
  });
  return database;
}
async function run(mode, action) {
  try {
    const store = (await open()).transaction("files", mode).objectStore("files");
    const request = action(store);
    return await new Promise((done, fail) => {
      request.onsuccess = () => done(request.result);
      request.onerror = () => fail(request.error);
    });
  } catch { return null; }
}
export async function loadFiles() {
  for (const file of (await run("readonly", (s) => s.getAll())) || []) files.set(file.name, file);
}
export function addFile(file) { files.set(file.name, file); return run("readwrite", (s) => s.put(file)); }
export function removeFile(name) { files.delete(name); return run("readwrite", (s) => s.delete(name)); }
