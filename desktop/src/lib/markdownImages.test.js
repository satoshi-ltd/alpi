import { describe, it, expect, beforeEach, vi } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { invoke } from "@tauri-apps/api/core";
import { _resetThumbCache, _thumbCacheStats, useRenderedMarkdown } from "./markdownImages.js";

const SRC = "![x](/tmp/markdown-images-retry.png)";

beforeEach(() => {
  _resetThumbCache();
  invoke.mockReset();
  invoke.mockResolvedValue(null);
});

describe("useRenderedMarkdown thumb cache", () => {
  it("retries a failed thumb on remount instead of caching the failure", async () => {
    invoke.mockRejectedValueOnce(new Error("transient"));
    const first = renderHook(() => useRenderedMarkdown(SRC));
    await waitFor(() => expect(invoke).toHaveBeenCalledTimes(1));
    expect(first.result.current).toContain('data-src="/tmp/markdown-images-retry.png"');
    expect(first.result.current).not.toContain('src="data:');
    first.unmount();

    invoke.mockResolvedValueOnce("data:image/png;base64,AAAA");
    const second = renderHook(() => useRenderedMarkdown(SRC));
    await waitFor(() =>
      expect(second.result.current).toContain('src="data:image/png;base64,AAAA"'),
    );
  });

  it("asks once for a thumb that failed while the text around it keeps growing", async () => {
    invoke.mockRejectedValue(new Error("unreadable"));
    const view = renderHook(({ source }) => useRenderedMarkdown(source), { initialProps: { source: SRC } });
    await waitFor(() => expect(invoke).toHaveBeenCalledTimes(1));
    for (let i = 0; i < 5; i += 1) view.rerender({ source: `${SRC} more ${i}` });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(invoke).toHaveBeenCalledTimes(1);
  });

  it("does not ask again for a failed image when another image of the message arrives", async () => {
    invoke.mockImplementation(async (_cmd, args) => {
      if (args.path.endsWith("bad.png")) throw new Error("unreadable");
      return "data:image/png;base64,AAAA";
    });
    const view = renderHook(() => useRenderedMarkdown("![a](/tmp/sib-bad.png)\n\n![b](/tmp/sib-good.png)"));
    await waitFor(() => expect(view.result.current).toContain('src="data:'));
    await new Promise((resolve) => setTimeout(resolve, 40));
    expect(invoke.mock.calls.filter(([, args]) => args.path.endsWith("bad.png"))).toHaveLength(1);
  });

  it("keeps every image of one message even when together they pass the cache size", async () => {
    const big = `data:image/png;base64,${"A".repeat(20 * 1024 * 1024)}`;
    invoke.mockResolvedValue(big);
    const view = renderHook(() => useRenderedMarkdown("![a](/tmp/one-a.png)\n\n![b](/tmp/one-b.png)\n\n![c](/tmp/one-c.png)"));
    await waitFor(() => expect(view.result.current.match(/src="data:/g)?.length).toBe(3));
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(invoke).toHaveBeenCalledTimes(3);
    view.unmount();
    renderHook(() => useRenderedMarkdown("![d](/tmp/one-d.png)"));
    await waitFor(() => expect(_thumbCacheStats().bytes).toBeLessThanOrEqual(48 * 1024 * 1024));
  });

  it("drops the least recently drawn images that nothing shows once the cache passes its size, and fetches one again when drawn", async () => {
    const big = `data:image/png;base64,${"A".repeat(20 * 1024 * 1024)}`;
    invoke.mockResolvedValue(big);
    for (const name of ["a", "b"]) {
      const gone = renderHook(() => useRenderedMarkdown(`![x](/tmp/thumb-${name}.png)`));
      await waitFor(() => expect(gone.result.current).toContain('src="data:'));
      gone.unmount();
    }
    const kept = renderHook(() => useRenderedMarkdown("![x](/tmp/thumb-c.png)"));
    await waitFor(() => expect(kept.result.current).toContain('src="data:'));
    expect(_thumbCacheStats().entries).toBe(2);
    expect(_thumbCacheStats().bytes).toBeLessThanOrEqual(48 * 1024 * 1024);

    invoke.mockClear();
    const again = renderHook(() => useRenderedMarkdown("![x](/tmp/thumb-a.png)"));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("attachment_thumb", expect.objectContaining({ path: "/tmp/thumb-a.png" })));
    await waitFor(() => expect(again.result.current).toContain('src="data:'));
  });
});
