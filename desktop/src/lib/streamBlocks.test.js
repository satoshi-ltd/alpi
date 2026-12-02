import { describe, expect, it, vi } from "vitest";
import { marked } from "marked";
import { renderMarkdown } from "./markdown.js";
import { EMPTY_STREAM, advanceStream, splitStreamBlocks, withDefinitions } from "./streamBlocks.js";

const whole = ({ blocks, tail }) => blocks.join("") + tail;
const streamed = (text, step = 7) => {
  let state = EMPTY_STREAM;
  for (let i = step; i < text.length + step; i += step) state = advanceStream(state, text.slice(0, i));
  return state;
};
const html = (state) => [...state.blocks, state.tail].map((part) => renderMarkdown(withDefinitions(part, state.defs), { keep: false })).join("");
const plain = (markup) => markup.replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim();

describe("splitStreamBlocks", () => {
  it("settles every block that a later one follows and keeps the last as the tail", () => {
    const text = "# Title\n\nFirst paragraph\nstill first.\n\nSecond one.\n\nThird, still stream";
    const out = splitStreamBlocks(text);
    expect(out.blocks).toEqual(["# Title\n\n", "First paragraph\nstill first.\n\n"]);
    expect(out.tail).toBe("Second one.\n\nThird, still stream");
    expect(splitStreamBlocks(`${text}\n`).blocks).toHaveLength(3);
    expect(whole(out)).toBe(text);
  });

  it("never cuts inside a code fence, a list, a quote or a table", () => {
    for (const body of [
      "```js\nconst a = 1;\n\n~~~\nplain\n\nconst b = 2;\n```",
      "```inline``` text on one line\n\n```\ncode\n\nmore\n```",
      "1. one\n\n2. two\n\n   more of two\n\n3. three",
      "- step\n  ```sh\n  ls\n\n  pwd\n  ```\n- next",
      "> quoted\n>\n> more",
      "| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |",
    ]) {
      const out = splitStreamBlocks(`Lead\n\n${body}\n`);
      expect(whole(out), body).toBe(`Lead\n\n${body}\n`);
      expect(out.blocks, body).toEqual(expect.arrayContaining(["Lead\n\n"]));
      expect(html(streamed(`Lead\n\n${body}\n\nEnd`)), body).toBe(renderMarkdown(`Lead\n\n${body}\n\nEnd`, { keep: false }));
    }
  });

  it("returns the text as one tail when nothing has settled, and handles empty input", () => {
    expect(splitStreamBlocks("just one line")).toMatchObject({ blocks: [], tail: "just one line" });
    expect(splitStreamBlocks("")).toMatchObject({ blocks: [], tail: "" });
    expect(splitStreamBlocks(null)).toMatchObject({ blocks: [], tail: "" });
  });
});

describe("advanceStream", () => {
  it("never changes a settled block as the text grows, one character at a time", () => {
    const text = "One.\n\nTwo is longer.\n\n```\ncode\n\nmore\n```\n\nThree.\n\n- x\n- y\n\nFour.\n\n| a |\n|---|\n| 1 |\n\nEnd";
    let state = EMPTY_STREAM;
    for (let i = 1; i <= text.length; i += 1) {
      const next = advanceStream(state, text.slice(0, i));
      expect(whole(next)).toBe(text.slice(0, i));
      expect(next.blocks.slice(0, state.blocks.length)).toEqual(state.blocks);
      state = next;
    }
    expect(advanceStream(state, `${text}\n`).blocks.length).toBeGreaterThanOrEqual(6);
  });

  it("draws the same document as a whole render: chart, table, loose list and reference-style links", () => {
    const doc = [
      "# Report", "See [the docs][1] and [the spec][spec] for more.",
      "- first\n\n- second\n\n- third",
      "| day | value |\n| --- | --- |\n| Mon | 5 |\n| Tue | 7 |",
      "```chart\n{\"type\":\"bar\",\"x\":[\"x\",\"y\",\"z\"],\"series\":[{\"name\":\"a\",\"values\":[1,2,3]}]}\n```",
      "Closing paragraph with **bold**.",
      "[1]: https://example.com/docs\n[spec]: https://example.com/spec",
    ].join("\n\n") + "\n";
    const state = streamed(doc);
    expect(renderMarkdown(doc, { keep: false })).toContain('<figure class="md-chart">');
    expect(html(state)).toContain('<figure class="md-chart">');
    expect(plain(html(state))).toBe(plain(renderMarkdown(doc, { keep: false })));
    expect(html(state)).toContain('href="https://example.com/docs"');
    expect(html(state)).toContain('href="https://example.com/spec"');
    expect(html(state)).toContain("<table>");
    expect(html(state).match(/<li>/g)).toHaveLength(3);
  });

  it("starts over when the text is replaced instead of extended", () => {
    const first = streamed("Alpha.\n\nBeta.\n\nGamma");
    const replaced = advanceStream(first, "Other text.\n\nSecond");
    expect(replaced.blocks).toEqual([]);
    expect(replaced.tail).toBe("Other text.\n\nSecond");
    expect(advanceStream(replaced, "Other text.\n\nSecond")).toBe(replaced);
  });

  it("keeps a loose numbered list in one piece wherever a flush happens to end", () => {
    const doc = "Steps:\n\n1. **One** do this\n\n2. **Two** do that\n\n3. Three\n\nEnd\n";
    const expected = renderMarkdown(doc, { keep: false });
    for (let cut = 1; cut < doc.length; cut += 1) {
      const state = advanceStream(advanceStream(EMPTY_STREAM, doc.slice(0, cut)), doc);
      expect(html(state), `cut at ${cut}`).toBe(expected);
    }
    expect(streamed(doc, 1).blocks.join("")).toContain("3. Three");
  });

  it("settles blocks at the same pace for CRLF text and for lines that hold only spaces or tabs", () => {
    const paragraph = "Lorem ipsum dolor sit amet, consectetur adipiscing elit.";
    for (const eol of ["\r\n\r\n", "\n\t\n", "\n  \n"]) {
      const doc = Array.from({ length: 300 }, () => paragraph).join(eol) + eol;
      const spy = vi.spyOn(marked, "lexer");
      const state = streamed(doc, 20);
      const lexed = spy.mock.calls.reduce((sum, [text]) => sum + text.length, 0);
      spy.mockRestore();
      expect(state.blocks.length, JSON.stringify(eol)).toBeGreaterThan(290);
      expect(lexed, JSON.stringify(eol)).toBeLessThan(doc.length * 3);
    }
  });

  it("never draws a link definition inside an open code fence", () => {
    const state = streamed("[1]: https://example.com/1\n\nSee [x][1].\n\n```js\narr[i] = 1;\n", 5);
    expect(html(state)).not.toContain("example.com/1</code>");
    expect(html(state)).toContain('href="https://example.com/1"');
    expect(plain(html(state))).toContain("arr[i] = 1;");
  });

  it("lexes about once, not once per flush, across a 200 KB answer streamed in 20-character deltas", () => {
    const paragraph = "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore.\n\n";
    const doc = paragraph.repeat(Math.ceil(200_000 / paragraph.length));
    const spy = vi.spyOn(marked, "lexer");
    let state = EMPTY_STREAM;
    for (let i = 20; i < doc.length + 20; i += 20) state = advanceStream(state, doc.slice(0, i));
    const lexed = spy.mock.calls.reduce((sum, [text]) => sum + text.length, 0);
    spy.mockRestore();
    expect(lexed).toBeLessThan(doc.length * 3);
    expect(whole(state)).toBe(doc);
    expect(state.blocks.length).toBeGreaterThan(1900);
    expect(state.tail.length).toBeLessThan(paragraph.length * 3);
  });
});
