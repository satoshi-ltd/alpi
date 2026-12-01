import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(async () => null) }));
vi.mock("../../../primitives/Notification.jsx", () => ({ useNotify: () => () => {} }));

import { SandboxField } from "./boundaries.jsx";

describe("SandboxField network row", () => {
  it("says the network rule needs the sandbox and offers no dead button while it is off", () => {
    render(<SandboxField profile={{ name: "doc", sandbox: false, sandbox_allow_network: false }} />);
    expect(screen.getByText("needs the sandbox")).toBeInTheDocument();
    expect(screen.queryByText("n/a")).toBeNull();
    expect(screen.queryByRole("button", { name: "Allow" })).toBeNull();
  });

  it("offers Allow or Deny once the sandbox is on", () => {
    const { unmount } = render(<SandboxField profile={{ name: "doc", sandbox: true, sandbox_allow_network: false }} />);
    expect(screen.getByText("denied")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Allow" })).toBeEnabled();
    unmount();
    render(<SandboxField profile={{ name: "doc", sandbox: true, sandbox_allow_network: true }} />);
    expect(screen.getByRole("button", { name: "Deny" })).toBeEnabled();
  });
});
