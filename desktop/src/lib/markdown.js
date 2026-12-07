import { marked } from "marked";
import DOMPurify from "dompurify";
import { chartSvg, parseChart } from "../../../common/chartSpec.mjs";

marked.setOptions({
  gfm: true,
  breaks: true,
});

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Local absolute Unix paths only (macOS/Linux) → data-src; remote/data/relative dropped.
const LOCAL_IMG = /^\/(?!\/)[^\0]*\.(png|jpe?g|webp|gif)$/i;

function basename(p) {
  const s = String(p);
  const i = s.lastIndexOf("/");
  return i >= 0 ? s.slice(i + 1) : s;
}

// Tables get a wrapper (rounded border + scroll); code blocks a language header;
// images become a capped figure with a filename + note caption.
marked.use({
  renderer: {
    table(token) {
      const cell = (c, tag) =>
        `<${tag}${c.align ? ` align="${c.align}"` : ""}>${this.parser.parseInline(c.tokens)}</${tag}>`;
      const head = token.header.map((c) => cell(c, "th")).join("");
      const body = token.rows
        .map((row) => `<tr>${row.map((c) => cell(c, "td")).join("")}</tr>`)
        .join("");
      return `<div class="md-table"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
    },
    code({ text, lang }) {
      const label = (lang || "").trim().split(/\s+/)[0] || "text";
      const chart = label === "chart" ? parseChart(text) : null;
      if (chart) {
        charts.push(chart);
        return `<div class="md-chart-slot">${slotNonce}:${charts.length - 1}</div>`;
      }
      return (
        `<div class="md-code">` +
        `<div class="md-code-head"><span class="md-code-lang">${escapeHtml(label)}</span>` +
        `<button class="md-code-copy" type="button" title="Copy code">copy</button></div>` +
        `<pre><code>${escapeHtml(text)}</code></pre>` +
        `</div>`
      );
    },
    image({ href, title, text }) {
      if (!LOCAL_IMG.test(href || "")) return escapeHtml(text || "");
      const note = (title || text || "").trim();
      const cap = note
        ? `${escapeHtml(basename(href))} · ${escapeHtml(note)}`
        : escapeHtml(basename(href));
      return (
        `<figure class="md-figure">` +
        `<img src="${escapeHtml(href)}" alt="${escapeHtml(text || "")}">` +
        `<figcaption class="md-figcaption">` +
        `<span class="md-figcap">${cap}</span>` +
        `<button type="button" class="md-figdl" aria-label="Download image"></button>` +
        `</figcaption>` +
        `</figure>`
      );
    },
  },
});

const EXTERNAL_HREF = /^(https?:|mailto:)/i;

// Exactly the classes the renderer above emits; anything else could borrow the app's CSS-module names.
const RENDERER_CLASSES = new Set([
  "md-table", "md-chart-slot", "md-code", "md-code-head", "md-code-lang", "md-code-copy",
  "md-figure", "md-figcaption", "md-figcap", "md-figdl",
]);

function keepRendererClasses(node) {
  if (!node.hasAttribute("class")) return;
  const kept = (node.getAttribute("class") || "").split(/\s+/).filter((c) => RENDERER_CLASSES.has(c));
  if (kept.length) node.setAttribute("class", kept.join(" "));
  else node.removeAttribute("class");
}

DOMPurify.addHook("afterSanitizeAttributes", (node) => {
  if (node.nodeType === 1) keepRendererClasses(node);
  if (node.nodeName === "A") {
    if (!EXTERNAL_HREF.test(node.getAttribute("href") || "")) node.removeAttribute("href");
    return;
  }
  if (node.nodeName !== "IMG") return;
  const src = node.getAttribute("src") || "";
  node.removeAttribute("src");
  if (LOCAL_IMG.test(src)) node.setAttribute("data-src", src);
  else node.remove();
});

const PURIFY_OPTS = {
  ALLOWED_TAGS: [
    "p", "br",
    "strong", "b", "em", "i",
    "code", "pre",
    "h1", "h2", "h3", "h4",
    "ul", "ol", "li",
    "blockquote", "hr",
    "table", "thead", "tbody", "tr", "th", "td",
    "div", "span", "img", "figure", "figcaption", "button", "a",
  ],
  ALLOWED_ATTR: ["class", "align", "src", "alt", "data-src", "type", "aria-label", "href"],
  ALLOW_DATA_ATTR: false,
  ALLOW_ARIA_ATTR: false,
};

let charts = [];
let slotNonce = "";

// Charts are spliced in after sanitizing so model-written HTML can never draw SVG; the nonce stops forged slots.
function parseWithCharts(text) {
  charts = [];
  slotNonce = Math.random().toString(36).slice(2);
  const html = DOMPurify.sanitize(marked.parse(text), PURIFY_OPTS);
  const drawn = charts;
  return html.replace(new RegExp(`<div class="md-chart-slot">${slotNonce}:(\\d+)</div>`, "g"),
    (_, i) => `<figure class="md-chart">${chartSvg(drawn[Number(i)])}</figure>`);
}

const cache = new Map();
const CACHE_MAX = 500;

export function renderMarkdown(text, { keep = true } = {}) {
  if (!text) return "";
  const key = String(text);
  const hit = cache.get(key);
  if (hit !== undefined) {
    cache.delete(key);
    cache.set(key, hit);
    return hit;
  }
  const html = parseWithCharts(key);
  if (!keep) return html;
  if (cache.size >= CACHE_MAX) {
    const firstKey = cache.keys().next().value;
    cache.delete(firstKey);
  }
  cache.set(key, html);
  return html;
}

export function lexMarkdown(text) {
  return text ? marked.lexer(String(text)) : [];
}

export function renderMarkdownInline(text) {
  if (!text) return "";
  return DOMPurify.sanitize(marked.parseInline(String(text)), PURIFY_OPTS);
}
