import { marked } from "/vendor/marked.esm.js";
import DOMPurify from "/vendor/purify.js";
import katex from "/vendor/katex.js";
import { icon } from "./icons.js";

// el("p", { class: "soft" }, "text", child). Text is always safe: never HTML.
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === false || value == null) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c != null && c !== false));
  return node;
}

// A quiet button with an icon, for everything beside the main action.
export const tool = (shape, label, onclick, extra = "") =>
  el("button", { type: "button", class: `tool ${extra}`, onclick }, icon(shape), el("span", {}, label));

const MATHS = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)/g;

// Markdown and maths from the model, cleaned before it touches the page.
export function prose(text) {
  const maths = [];
  const held = text.replace(MATHS, (_, block, block2, inline, inline2) => {
    const display = block ?? block2;
    maths.push(katex.renderToString(display ?? inline ?? inline2, { displayMode: display != null, throwOnError: false }));
    return `@@M${maths.length - 1}@@`;
  });
  const html = marked.parse(held)
    .replace(/@@M(\d+)@@/g, (_, i) => maths[i] ?? "")
    .replace(/\[S(\d+)\]/g, '<button type="button" class="cite" data-source="S$1" aria-label="Show source $1">$1</button>');
  const node = el("div", { class: "prose" });
  node.innerHTML = DOMPurify.sanitize(html, { ADD_ATTR: ["data-source"], FORBID_TAGS: ["img", "style", "form", "input"] });
  for (const link of node.querySelectorAll("a")) { link.target = "_blank"; link.rel = "noopener noreferrer"; }
  return node;
}

export const post = (url, body) =>
  getJSON(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export async function getJSON(url, options) {
  let reply;
  try { reply = await fetch(url, options); }
  catch { throw new Error("You seem to be offline. Check your connection and try again."); }
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Try again.");
  return data;
}
