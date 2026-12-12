import { describe, expect, it } from "vitest";

import { BORN_MS, forgetBorn, isBorn, markBorn } from "../../../common/bornProfiles.mjs";

describe("born profiles", () => {
  it("remembers a created profile for a few seconds only", () => {
    forgetBorn();
    markBorn("abby", 1000);
    expect(isBorn("abby", 1000)).toBe(true);
    expect(isBorn("abby", 1000 + BORN_MS - 1)).toBe(true);
    expect(isBorn("abby", 1000 + BORN_MS)).toBe(false);
  });

  it("knows only the profiles that were created", () => {
    forgetBorn();
    markBorn("abby", 1000);
    expect(isBorn("doc", 1000)).toBe(false);
    expect(isBorn(undefined, 1000)).toBe(false);
  });

  it("drops the ones that expired when another is created", () => {
    forgetBorn();
    markBorn("abby", 0);
    markBorn("doc", BORN_MS + 1);
    expect(isBorn("abby", BORN_MS + 1)).toBe(false);
    expect(isBorn("doc", BORN_MS + 1)).toBe(true);
  });

  it("forgets everything on demand", () => {
    markBorn("abby", 1000);
    forgetBorn();
    expect(isBorn("abby", 1000)).toBe(false);
  });
});
