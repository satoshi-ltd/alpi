import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import ConnPill from "./ConnPill.jsx";

describe("ConnPill", () => {
  it("shows only the host when online, because the dot already says online", () => {
    render(
      <ConnPill kind="remote" name="office" host="1.2.3.4:7423" status="online" />,
    );
    expect(screen.getByText("1.2.3.4:7423")).toBeInTheDocument();
    expect(screen.queryByText(/online/)).toBeNull();
  });

  it("still names the state for assistive technology", () => {
    render(<ConnPill kind="local" name="this device" status="online" />);
    expect(screen.getByRole("button", { name: "this device, online" })).toBeInTheDocument();
  });

  it("includes the visible host in the accessible name", () => {
    render(<ConnPill kind="remote" name="office" host="1.2.3.4:7423" status="online" />);
    expect(screen.getByRole("button", { name: "office, online, 1.2.3.4:7423" })).toBeInTheDocument();
  });

  it("does not pulse the dot while offline", () => {
    const { container } = render(<ConnPill kind="remote" name="office" host="h" status="offline" />);
    expect(container.querySelector(".pulse-dot")).toBeNull();
  });

  it("still pulses the dot while connecting", () => {
    const { container } = render(<ConnPill kind="remote" name="office" host="h" status="probing" />);
    expect(container.querySelector(".pulse-dot")).not.toBeNull();
  });

  it("keeps orange for a wait the owner can end: connecting is grey, a rate limit is not", () => {
    const dot = (status) => render(<ConnPill kind="remote" name="office" host="h" status={status} />).container.innerHTML;
    expect(dot("probing")).toContain("var(--ink-3)");
    expect(dot("probing")).not.toContain("--c-warning");
    expect(dot("rate-limited")).toContain("var(--c-warning)");
  });

  it("swaps the caption for connecting… while probing", () => {
    render(
      <ConnPill kind="remote" name="office" host="1.2.3.4:7423" status="probing" />,
    );
    expect(screen.getByText("connecting…")).toBeInTheDocument();
    expect(screen.queryByText("1.2.3.4:7423")).not.toBeInTheDocument();
  });

  it("names the temporary throttle without offering a re-pair", () => {
    render(<ConnPill kind="remote" name="office" host="1.2.3.4:7423" status="rate-limited" />);
    expect(screen.getByText("rate limited · retrying in a minute")).toBeInTheDocument();
    expect(screen.queryByText("offline")).not.toBeInTheDocument();
  });

  it("keeps one quiet offline word when offline", () => {
    render(<ConnPill kind="remote" name="office" host="1.2.3.4:7423" status="offline" />);
    expect(screen.getByText("offline")).toBeInTheDocument();
  });

  it("shows a stable disabled state without retry copy", () => {
    render(<ConnPill kind="remote" name="office" host="1.2.3.4:7423" status="disabled" />);
    expect(screen.getByText("disabled")).toBeInTheDocument();
    expect(screen.queryByText("offline")).not.toBeInTheDocument();
  });

  it("says ended for a connection past its end", () => {
    render(<ConnPill kind="remote" name="office" host="1.2.3.4:7423" status="disabled" ended />);
    expect(screen.getByRole("button").getAttribute("aria-label")).toBe("office, ended, 1.2.3.4:7423");
    expect(document.body.innerHTML).toContain("Connection ended");
    expect(document.body.innerHTML).not.toContain("Connection disabled by host");
  });
});

describe("ConnPill labelled by a visible or hidden caption", () => {
  it("names the pill by the caption it is tied to, then its value", () => {
    const { getByRole } = render(
      <>
        <span id="conn-cap">Connection</span>
        <ConnPill name="This computer" host="host.sock" status="online" labelledBy="conn-cap" />
      </>,
    );
    const button = getByRole("button", { name: "Connection This computer, online, host.sock" });
    expect(button.getAttribute("aria-labelledby").split(" ")[0]).toBe("conn-cap");
    expect(button.hasAttribute("aria-label")).toBe(false);
  });
});
