import { describe, it, expect, vi } from "vitest";
import { renderMarkdown, renderMarkdownInline } from "./markdown.js";

describe("renderMarkdown tables", () => {
  it("renders a GFM table instead of stripping it to text", () => {
    const md = "| Día | RHR |\n| --- | --- |\n| Lun | 50 |";
    const html = renderMarkdown(md);
    expect(html).toContain('<div class="md-table">');
    expect(html).toContain("<table>");
    expect(html).toContain("<th>Día</th>");
    expect(html).toContain("<td>50</td>");
  });

  it("preserves column alignment", () => {
    const md = "| a | b |\n| :-- | --: |\n| 1 | 2 |";
    const html = renderMarkdown(md);
    expect(html).toContain('align="left"');
    expect(html).toContain('align="right"');
  });
});

describe("renderMarkdown code blocks", () => {
  it("wraps fenced code with a language header", () => {
    const html = renderMarkdown("```python\nprint('hi')\n```");
    expect(html).toContain('<div class="md-code">');
    expect(html).toContain('<span class="md-code-lang">python</span>');
    expect(html).toContain("md-code-copy");
    expect(html).toContain("print(");
  });

  it("labels a bare fence as text and escapes its content", () => {
    const html = renderMarkdown("```\n<b>x</b>\n```");
    expect(html).toContain(">text</span>");
    expect(html).toContain("&lt;b&gt;x&lt;/b&gt;");
  });

  it("keeps inline code as plain <code>", () => {
    const html = renderMarkdown("use `RMSSD` here");
    expect(html).toContain("<code>RMSSD</code>");
    expect(html).not.toContain("md-code");
  });
});

describe("renderMarkdown links", () => {
  it("keeps a web link as an anchor and drops a script href", async () => {
    const { renderMarkdown } = await import("./markdown.js");
    expect(renderMarkdown("see [the ad](https://example.com/a?b=1)")).toContain('<a href="https://example.com/a?b=1">the ad</a>');
    expect(renderMarkdown("[x](javascript:alert(1))")).not.toContain("javascript:");
    for (const href of ["/settings", "settings", "//evil.com/x", "tel:+34600", "sms:+34600", "tauri://localhost/x"]) {
      expect(renderMarkdown(`[x](${href})`)).not.toContain("href=");
    }
    expect(renderMarkdown("[m](mailto:a@b.c)")).toContain('href="mailto:a@b.c"');
  });
});

describe("renderMarkdown sanitization", () => {
  it("strips scripts and event handlers", () => {
    const html = renderMarkdown("<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>");
    expect(html).not.toContain("<script");
    expect(html).not.toContain("onerror");
  });
});

describe("renderMarkdown images", () => {
  it("renders a local image as a figure with data-src and a filename caption", () => {
    const html = renderMarkdown("![a serene room](/tmp/room-muse.png)");
    expect(html).toContain('<figure class="md-figure">');
    expect(html).toContain('data-src="/tmp/room-muse.png"');
    expect(html).toContain('alt="a serene room"');
    expect(html).not.toMatch(/\ssrc=/);
    expect(html).toContain('<figcaption class="md-figcaption">');
    expect(html).toContain("room-muse.png · a serene room");
    expect(html).toContain('class="md-figdl"');
    expect(html).not.toContain("data-dl");
  });

  it("uses the markdown title as the caption note when present", () => {
    const html = renderMarkdown('![alt](/tmp/recovery-7d.png "generado de COROS")');
    expect(html).toContain("recovery-7d.png · generado de COROS");
  });

  it("drops remote and protocol-relative image srcs (no figure, no img)", () => {
    for (const md of [
      "![x](https://evil.test/t.png)",
      "![x](//evil.test/t.png)",
      "![x](data:image/png;base64,AAAA)",
    ]) {
      const html = renderMarkdown(md);
      expect(html).not.toContain("<img");
      expect(html).not.toContain("md-figure");
    }
  });

  it("drops relative paths and non-image extensions", () => {
    expect(renderMarkdown("![x](room.png)")).not.toContain("<img");
    expect(renderMarkdown("![x](/tmp/notes.txt)")).not.toContain("<img");
  });

  it("does not inline svg (logos are linked, not rendered)", () => {
    expect(renderMarkdown("![logo](/tmp/logo.svg)")).not.toContain("md-figure");
  });
});


describe("code block copy affordance", () => {
  it("fenced code renders a copy button inside the header", async () => {
    const { renderMarkdown } = await import("./markdown.js");
    const html = renderMarkdown("```js\nconst a = 1;\n```");
    expect(html).toContain('class="md-code-copy"');
    expect(html).toContain('type="button"');
  });
});

describe("renderMarkdown cache", () => {
  it("does not keep a streaming prefix, so a long answer cannot push history out", async () => {
    const { marked } = await import("marked");
    const spy = vi.spyOn(marked, "parse");
    renderMarkdown("streaming prefix one", { keep: false });
    renderMarkdown("streaming prefix one", { keep: false });
    expect(spy).toHaveBeenCalledTimes(2);
    renderMarkdown("a finished message");
    renderMarkdown("a finished message");
    expect(spy).toHaveBeenCalledTimes(3);
    spy.mockRestore();
  });

  it("keeps a message that is still being read when newer ones fill the cache", async () => {
    const { marked } = await import("marked");
    renderMarkdown("the message on screen");
    for (let i = 0; i < 499; i += 1) renderMarkdown(`filler ${i}`);
    renderMarkdown("the message on screen");
    for (let i = 0; i < 10; i += 1) renderMarkdown(`newer ${i}`);
    const spy = vi.spyOn(marked, "parse");
    renderMarkdown("the message on screen");
    expect(spy).not.toHaveBeenCalled();
    spy.mockRestore();
  });
});

describe("renderMarkdown class names", () => {
  it("drops a class the renderer never emits, so a reply cannot borrow the app's styles", () => {
    const html = renderMarkdown('<a class="_backdrop_x" href="https://e.example">x</a>');
    expect(html).not.toContain("_backdrop_x");
    expect(html).not.toContain("class=");
    expect(html).toContain('href="https://e.example"');
  });

  it("keeps only the renderer's own tokens out of a mixed class list", () => {
    const html = renderMarkdown('<div class="md-table _modal_1 x">t</div>');
    expect(html).toContain('<div class="md-table">');
    expect(html).not.toContain("_modal_1");
  });

  it("keeps the inline renderer under the same rule", () => {
    expect(renderMarkdownInline('<span class="_toast_9">y</span>')).not.toContain("_toast_9");
  });

  it("drops data and aria attributes the app's chrome reacts to, keeping the renderer's own", () => {
    const html = renderMarkdown('<div data-drag data-tauri-drag-region data-mode="dark" aria-hidden="true">x</div>');
    expect(html).not.toMatch(/data-drag|data-tauri|data-mode|aria-hidden/);
    expect(renderMarkdown("![shot](/tmp/a.png)")).toContain('aria-label="Download image"');
  });
});
