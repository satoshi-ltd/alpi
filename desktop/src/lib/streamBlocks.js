import { lexMarkdown } from "./markdown.js";

export const EMPTY_STREAM = Object.freeze({ source: "", consumed: 0, blocks: [], tail: "", settledDefs: "", defs: "" });

const REFERENCE = /\]\[|\[[^\]\n]+\](?![(:])/;
const BLANKISH_LINE = /^[ \t]+$/gm;

export function withDefinitions(block, defs) {
  return defs && REFERENCE.test(block) ? `${defs}\n${block}` : block;
}

// marked lexes a normalised text: the same normal form here keeps every token's raw equal to its slice of the source.
function normalised(text) {
  let source = typeof text === "string" ? text : "";
  if (source.includes("\r")) source = source.replace(/\r\n?/g, "\n");
  return source.replace(BLANKISH_LINE, "");
}

// Only complete lines are lexed and every token before the last is final: a settled block never changes as the answer grows.
export function advanceStream(prev, text) {
  const source = normalised(text);
  const base = prev && source.length >= prev.consumed && source.startsWith(prev.source.slice(0, prev.consumed)) ? prev : EMPTY_STREAM;
  if (base.source === source) return base;
  if (base.source && source.startsWith(base.source) && !source.slice(base.source.length).includes("\n")) {
    return { ...base, source, tail: source.slice(base.consumed) };
  }
  const rest = source.slice(base.consumed);
  const tokens = lexMarkdown(rest.slice(0, rest.lastIndexOf("\n") + 1));
  let last = tokens.length - 1;
  while (last >= 0 && tokens[last].type === "space") last -= 1;
  const blocks = base.blocks.slice();
  let defs = base.settledDefs;
  let settled = 0;
  let open = "";
  let aligned = true;
  for (let i = 0; i < last && aligned; i += 1) {
    const token = tokens[i];
    aligned = rest.startsWith(token.raw, settled + open.length);
    if (!aligned) break;
    if (token.type !== "space" && open.trim()) {
      blocks.push(open);
      settled += open.length;
      open = "";
    }
    open += token.raw;
    if (token.type === "def") defs += `${token.raw.trimEnd()}\n`;
  }
  if (aligned && open.trim() && last >= 0 && rest.startsWith(tokens[last].raw, settled + open.length)) {
    blocks.push(open);
    settled += open.length;
  }
  const pending = aligned ? tokens.slice(Math.max(last, 0)).filter((token) => token.type === "def").map((token) => token.raw.trimEnd()).join("\n") : "";
  return {
    source, consumed: base.consumed + settled, blocks, tail: rest.slice(settled),
    settledDefs: defs, defs: pending ? `${defs}${pending}\n` : defs,
  };
}

export function splitStreamBlocks(text) {
  const { blocks, tail, defs } = advanceStream(EMPTY_STREAM, text);
  return { blocks, tail, defs };
}
