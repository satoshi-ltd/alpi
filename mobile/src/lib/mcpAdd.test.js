import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { mcpAddedToast } from "../../../common/mcpAdd.mjs";

const read = (path) => readFileSync(resolve(__dirname, "../..", path), "utf8");

describe("mcpAddedToast", () => {
  it("says the server was added when the daemon reports nothing", () => {
    for (const result of [undefined, null, {}, { ok: true, warnings: [] }, { warnings: "x" }]) {
      expect(mcpAddedToast("fs", result)).toEqual({ title: "MCP server added", hint: "fs", kind: "success" });
    }
  });

  it("says the lookup did not run when the daemon answers a warning", () => {
    const toast = mcpAddedToast("fs", { ok: true, warnings: ["⚠ OSV unreachable; could not verify x (npm)"] });
    expect(toast).toMatchObject({ title: "fs added without the malware check", kind: "info" });
  });

  it("is what the add screen shows with the daemon's answer", () => {
    const source = read("app/profile/[id]/mcp/new.jsx");
    expect(source).toMatch(/const added = await call\('host\.mcp\.add'/);
    expect(source).toContain("toast(mcpAddedToast(trimmedName, added))");
  });
});

describe("where the daemon keeps a secret", () => {
  it("is never described as encrypted: the profile .env is a plain owner-only file", () => {
    for (const path of [
      "app/profile/[id]/mcp/new.jsx",
      "app/profile/[id]/providers/index.jsx",
      "app/profile/[id]/providers/[key].jsx",
      "src/features/sheets/CreateProfileSheet.jsx",
    ]) {
      expect(read(path), path).not.toMatch(/encrypted/i);
    }
  });
});
