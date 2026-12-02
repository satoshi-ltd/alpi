import { describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";

import StreamingMarkdown from "./StreamingMarkdown.jsx";

describe("StreamingMarkdown", () => {
  it("marks only the newest chunk, never text that was already on screen", () => {
    const { container, rerender } = render(<StreamingMarkdown source="Hello" />);
    rerender(<StreamingMarkdown source="Hello world" />);
    const chunks = [...container.querySelectorAll("[data-chunk]")].map((n) => n.textContent);
    expect(chunks.join("")).toBe(" world");
    expect(container.textContent.trim()).toBe("Hello world");
  });

  it("never re-marks earlier text when a render brings nothing new", () => {
    const { container, rerender } = render(<StreamingMarkdown source="Hi" />);
    rerender(<StreamingMarkdown source="Hi there" />);
    rerender(<StreamingMarkdown source="Hi there" />);
    const marked = [...container.querySelectorAll("[data-chunk]")].map((n) => n.textContent).join("");
    expect(marked).not.toContain("Hi");
  });

  it("still fades the new words when a re-parse shortens earlier text", () => {
    const { container, rerender } = render(<StreamingMarkdown source="a **bold" />);
    rerender(<StreamingMarkdown source="a **bold** and more" />);
    const marked = [...container.querySelectorAll("[data-chunk]")].map((n) => n.textContent).join("");
    expect(marked).toContain("and more");
  });

  it("draws the same text as a plain render, whatever the answer holds", () => {
    const source = "# Title\n\nFirst **bold** paragraph.\n\n- one\n- two\n\n```js\nconst a = 1;\n\nconst b = 2;\n```\n\nLast words";
    const { container } = render(<StreamingMarkdown source={source} />);
    expect(container.querySelector("h1").textContent).toBe("Title");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("pre code").textContent).toContain("const b = 2;");
    expect(container.textContent).toContain("Last words");
    expect(container.firstChild.className).toContain("alpi-md");
  });

  it("leaves a finished block's DOM alone while the answer keeps streaming", () => {
    const first = "First paragraph.\n\nSecond paragraph.\n\nThird";
    const { container, rerender } = render(<StreamingMarkdown source={first} />);
    const settled = container.querySelector("p");
    expect(settled.textContent).toBe("First paragraph.");
    rerender(<StreamingMarkdown source={`${first} keeps growing`} />);
    rerender(<StreamingMarkdown source={`${first} keeps growing\n\nFourth`} />);
    expect(container.querySelector("p")).toBe(settled);
    expect([...container.querySelectorAll("p")].map((p) => p.textContent)).toEqual([
      "First paragraph.", "Second paragraph.", "Third keeps growing", "Fourth",
    ]);
  });

  it("fades only the new words when a block settles and leaves the streaming tail", () => {
    const { container, rerender } = render(<StreamingMarkdown source={"One.\n\nTwo is here"} />);
    rerender(<StreamingMarkdown source={"One.\n\nTwo is here\n\nThree"} />);
    rerender(<StreamingMarkdown source={"One.\n\nTwo is here\n\nThree\n\nFour"} />);
    const marked = [...container.querySelectorAll("[data-chunk]")].map((n) => n.textContent).join("");
    expect(marked).toContain("Four");
    expect(marked).not.toContain("Two is here");
    expect(marked).not.toContain("One.");
  });

  it("resolves a reference-style link once its definition streams in", () => {
    const start = "See [the docs][1] for more.\n\nMore text here.\n\n";
    const { container, rerender } = render(<StreamingMarkdown source={start} />);
    expect(container.querySelector("a")).toBeNull();
    rerender(<StreamingMarkdown source={`${start}[1]: https://example.com/docs\n\nEnd`} />);
    expect(container.querySelector("a").getAttribute("href")).toBe("https://example.com/docs");
    expect(container.textContent).not.toContain("[1]");
  });

  it("starts clean when the text is replaced by another answer", () => {
    const { container, rerender } = render(<StreamingMarkdown source={"Old one.\n\nOld two.\n\nOld three"} />);
    rerender(<StreamingMarkdown source="Brand new" />);
    expect(container.textContent.trim()).toBe("Brand new");
  });

  it("keeps nothing of a stream in the markdown cache", async () => {
    const { marked } = await import("marked");
    const { renderMarkdown } = await import("../lib/markdown.js");
    const { rerender } = render(<StreamingMarkdown source={"Cache one.\n\nCache two.\n\nCache three"} />);
    rerender(<StreamingMarkdown source={"Cache one.\n\nCache two.\n\nCache three.\n\nCache four"} />);
    const spy = vi.spyOn(marked, "parse");
    renderMarkdown("Cache one.\n\n");
    renderMarkdown("Cache three");
    expect(spy).toHaveBeenCalledTimes(2);
    spy.mockRestore();
  });
});
