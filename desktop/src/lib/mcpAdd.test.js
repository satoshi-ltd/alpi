import { describe, it, expect } from "vitest";
import { mcpAddedToast } from "../../../common/mcpAdd.mjs";

describe("mcpAddedToast", () => {
  it("says the server was added when the daemon reports nothing", () => {
    for (const result of [undefined, null, {}, { ok: true, warnings: [] }, { warnings: "x" }, { warnings: [null, " "] }]) {
      expect(mcpAddedToast("fs", result)).toEqual({ title: "MCP server added", hint: "fs", kind: "success" });
    }
  });

  it("says the lookup did not run when the daemon answers a warning", () => {
    const toast = mcpAddedToast("fs", { ok: true, warnings: ["⚠ OSV unreachable; could not verify x (npm)"] });
    expect(toast.kind).toBe("info");
    expect(toast.title).toBe("fs added without the malware check");
    expect(toast.hint).toBe("The lookup could not be reached. To check it later, remove it and add it again with its env values.");
  });
});
