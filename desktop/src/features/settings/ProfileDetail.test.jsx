import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { nameTone } from "../../../../common/name.mjs";
import { palettes } from "../../../../common/tokens.mjs";
import { SETTINGS_SECTIONS } from "../../../../common/settingsMap.mjs";

const { stableDetail, refreshProfileDetail, invoke, notify } = vi.hoisted(() => ({
  invoke: vi.fn(async () => null),
  notify: vi.fn(),
  stableDetail: {},
  refreshProfileDetail: vi.fn(),
}));

vi.mock("@tauri-apps/api/core", () => ({ invoke }));
vi.mock("../../hooks/useProfileDetail.js", () => ({
  useProfileDetail: () => ({
    detail: stableDetail,
    loading: false,
    refresh: refreshProfileDetail,
  }),
}));

vi.mock("../../hooks/useUsage.js", () => ({
  useUsageDaily: () => ({ days: [], loading: false }),
}));

vi.mock("../../primitives/Notification.jsx", () => ({
  useNotify: () => notify,
}));

vi.mock("./Usage.jsx", () => ({ default: () => null }));
vi.mock("./fields/boundaries.jsx", () => ({
  BudgetField: () => null,
  SandboxField: () => null,
  WorkspaceField: () => null,
}));
vi.mock("./fields/agent.jsx", () => ({
  AddProviderField: () => null,
  McpField: () => null,
  ModelField: () => null,
  ReasoningEffortField: ({ value, levels }) => <span data-testid="effort-value" data-levels={(levels || []).join(",")}>{value}</span>,
  TierField: () => null,
  TierEffortField: ({ name }) => <span data-testid={`tier-effort-${name}`} />,
  VisionModelField: () => <span>vision field</span>,
  VoiceField: () => null,
}));
const workgroupsProbe = vi.hoisted(() => ({ count: 0 }));
vi.mock("./fields/alp.jsx", async () => {
  const { useEffect } = await import("react");
  return {
    PeersField: () => null,
    PipelineLimitField: () => <span>pipeline limit</span>,
    TcpPortField: () => <span data-testid="alp-port-field" />,
    WorkgroupsField: ({ onCountChange }) => {
      const count = workgroupsProbe.count;
      useEffect(() => { onCountChange?.(count); }, [count, onCountChange]);
      return <span>workgroups probe</span>;
    },
  };
});
vi.mock("./fields/services.jsx", () => ({
  EmailCell: () => null,
}));
vi.mock("./fields/devices.jsx", () => ({ DevicesField: () => null }));
vi.mock("./fields/DaemonField.jsx", () => ({
  DaemonField: ({ connectionId, selfUpdate }) => (
    <span data-testid="daemon-connection" data-self-update={String(selfUpdate)}>{connectionId}</span>
  ),
}));
vi.mock("./fields/network.jsx", () => ({
  NetworkAddressField: () => <span>client address</span>,
  PairingNameField: () => <span>client name</span>,
  PrivateRouteField: () => <span>private route</span>,
  PublicRouteField: () => <span>public route</span>,
}));
vi.mock("./fields/maintenance.jsx", () => ({
  DeleteProfileAction: () => null,
  StorageField: () => null,
  _clearStorageCache: () => {},
}));

import ProfileDetail from "./ProfileDetail.jsx";
import { _resetProfileEdits } from "../../lib/optimisticProfiles.js";

beforeEach(() => _resetProfileEdits());

describe("ProfileDetail sections", () => {
  const profile = { name: "doc", sandbox: false, counts: { skills: 5 } };
  const page = (props = {}) => render(<ProfileDetail profile={profile} profiles={[]} activeConnection={{ id: "local", kind: "local" }} {...props} />);
  const rail = () => within(screen.getByRole("navigation", { name: "Settings sections" })).getAllByRole("button").map((b) => b.textContent);
  const search = (value) => fireEvent.change(screen.getByRole("searchbox", { name: "Search settings" }), { target: { value } });

  it("are the five of the shared map, in its order", () => {
    page();
    expect(rail()).toEqual(["Overview", "Abilities", "Safety", "Peers", "Machine"]);
    expect(rail()).toEqual(SETTINGS_SECTIONS.map((s) => s.label));
  });

  it.each([["ALP", "Peers"], ["Brain", "Abilities"], ["memory", "Abilities"], ["Service", "Machine"], ["Storage", "Machine"], ["Danger", "Machine"]])("are still found by the old name %s", async (old, section) => {
    page({ onOpenPanel: vi.fn() });
    search(old);
    await waitFor(() => expect(rail()).toEqual([section]));
  });

  it("open the profile window from Skills, Memories, Tools and Schedule", () => {
    const onOpenPanel = vi.fn();
    page({ onOpenPanel });
    for (const label of ["Skills", "Memories", "Tools", "Schedule"]) fireEvent.click(screen.getByRole("button", { name: `Open ${label}` }));
    expect(onOpenPanel.mock.calls.map(([id]) => id)).toEqual(["skills", "memory", "tools", "schedule"]);
  });

  it("pause the profile at once from Overview, and return when the daemon refuses", async () => {
    const paused = () => screen.getByRole("switch", { name: "Paused" });
    const saves = () => invoke.mock.calls.filter(([m]) => m === "set_config_field");
    invoke.mockClear();
    notify.mockClear();
    page();
    fireEvent.click(paused());
    expect(paused()).toHaveAttribute("aria-checked", "true");
    expect(saves()).toEqual([["set_config_field", { profile: "doc", key: "paused", value: "true", connectionId: "local" }]]);
    await waitFor(() => expect(paused()).not.toHaveAttribute("aria-busy"));
    expect(paused()).toHaveAttribute("aria-checked", "true");
    invoke.mockImplementation(async (m) => { if (m === "set_config_field") throw new Error("no"); return null; });
    fireEvent.click(paused());
    expect(paused()).toHaveAttribute("aria-checked", "false");
    await waitFor(() => expect(paused()).toHaveAttribute("aria-checked", "true"));
    expect(notify).toHaveBeenCalledTimes(1);
    invoke.mockReset().mockResolvedValue(null);
  });

  it("offer no window rows to someone who cannot open the window", () => {
    page();
    expect(screen.queryByRole("button", { name: "Open Skills" })).toBeNull();
  });
});

describe("ProfileDetail", () => {
  it("opens the same details popover as the chat header: labelled Model, full id and Cost today", () => {
    const { container } = render(
      <ProfileDetail
        profile={{
          name: "pulse",
          accent: "#10b981",
          model: "openrouter/deepseek/deepseek-v4-flash-latest",
          budget_daily_usd: 10,
          budget_used_usd: 0.26,
        }}
        profiles={[]}
        activeConnection={{ id: "remote" }}
      />,
    );

    const details = container.querySelector("[role=dialog][aria-label$=\" details\"]");
    expect(details).toHaveTextContent("Model");
    expect(details).toHaveTextContent("deepseek-v4-flash-latest");
    expect(details.querySelector("[data-model-id]")).toBeNull();
    expect(details).toHaveTextContent("ProviderOpenRouter");
    expect(details).not.toHaveTextContent("openrouter/deepseek");
    expect(details).toHaveTextContent("Cost today");
    expect(container.querySelector(".ds-meter")).toHaveTextContent("$0.26/$10.00");
    expect(details).not.toHaveTextContent("Context");
    expect(container.querySelector(".ds-meter [role='progressbar']")).toHaveAttribute("aria-valuenow", "3");
  });

  it("shows the settings sync progress bar under the header", () => {
    render(
      <ProfileDetail
        profile={{ name: "pulse", accent: "#10b981", budget: 2 }}
        profiles={[]}
        activeConnection={{ id: "remote" }}
        connectionSyncing
      />,
    );

    const bar = screen.getByRole("progressbar", { name: "Fetching latest settings" });
    expect(bar.style.getPropertyValue("--c-light")).toBe(nameTone("#10b981", palettes.light.bgPane));
  });

  it("offers the theme control on the default profile only", () => {
    const view = render(
      <ProfileDetail profile={{ name: "default" }} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />,
    );
    expect(screen.getByText("Theme")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Theme" })).toBeInTheDocument();
    view.rerender(
      <ProfileDetail profile={{ name: "pulse" }} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />,
    );
    expect(screen.queryByRole("group", { name: "Theme" })).toBeNull();
  });

  it("keeps the daemon and the addresses devices use in Machine", () => {
    const view = render(
      <ProfileDetail
        profile={{ name: "default" }}
        profiles={[]}
        activeConnection={{ id: "local", kind: "local" }}
      />,
    );

    const machine = document.getElementById("settings-machine");
    expect(within(machine).getByText("client address")).toBeInTheDocument();
    expect(screen.getByText("client name")).toBeInTheDocument();
    expect(screen.getByText("private route")).toBeInTheDocument();
    expect(screen.getByText("public route")).toBeInTheDocument();
    expect(screen.getByTestId("daemon-connection")).toHaveTextContent("local");

    view.rerender(
      <ProfileDetail
        profile={{ name: "default" }}
        profiles={[]}
        activeConnection={{ id: "remote", kind: "remote", role: "admin" }}
      />,
    );
    expect(screen.queryByText("private route")).toBeNull();
    expect(screen.getByTestId("daemon-connection")).toHaveTextContent("remote");
  });
});

describe("ProfileDetail — daemon update", () => {
  it.each([
    [{ self_update: false }, "false"],
    [{ self_update: true }, "true"],
    [{}, "true"],
  ])("passes %j to the daemon field as selfUpdate=%s", (flags, expected) => {
    render(
      <ProfileDetail
        profile={{ name: "default" }}
        profiles={[]}
        activeConnection={{ id: "remote", kind: "remote", role: "admin", ...flags }}
      />,
    );

    expect(screen.getByTestId("daemon-connection")).toHaveAttribute("data-self-update", expected);
  });
});

describe("ProfileDetail — routing tiers gating", () => {
  it("shows tier rows only when the daemon reports tiers in profile.detail", () => {
    Object.assign(stableDetail, {
      models: ["openrouter/main"],
      tiers: {
        fast: { model: "", effort: "", reasoning_supported: false },
        deep: { model: "", effort: "", reasoning_supported: false },
      },
    });
    const first = render(
      <ProfileDetail
        profile={{ name: "pulse" }}
        profiles={[]}
        activeConnection={{ id: "remote" }}
      />,
    );
    expect(screen.getByText("Providers")).toBeInTheDocument();
    expect(screen.getByText("Fast model")).toBeInTheDocument();
    expect(screen.getByText("Deep model")).toBeInTheDocument();
    first.unmount();

    // Old daemon: detail has models but no tiers key — rows must not render.
    delete stableDetail.tiers;
    render(
      <ProfileDetail
        profile={{ name: "pulse" }}
        profiles={[]}
        activeConnection={{ id: "remote" }}
      />,
    );
    expect(screen.queryByText("Fast model")).toBeNull();
    delete stableDetail.models;
  });
});

describe("ProfileDetail — reasoning rows", () => {
  it("gives the profile's effort and each tier's effort a labelled row of their own", () => {
    Object.assign(stableDetail, {
      models: ["openrouter/main", "openrouter/flash"],
      model_reasoning_supported: true,
      tiers: {
        fast: { model: "openrouter/flash", effort: "high", reasoning_supported: true },
        deep: { model: "openrouter/main", effort: "", reasoning_supported: false },
      },
    });
    render(<ProfileDetail profile={{ name: "pulse", model: "openrouter/main" }} profiles={[]} activeConnection={{ id: "remote" }} />);
    expect(screen.getByText("Reasoning")).toBeInTheDocument();
    expect(screen.queryByText("How hard the model thinks before answering.")).toBeNull();
    expect(screen.getByText("Side tasks and delegation.")).toBeInTheDocument();
    expect(screen.getByText("Escalation and deep research.")).toBeInTheDocument();
    expect(screen.getByText("Fast reasoning")).toBeInTheDocument();
    expect(screen.getByTestId("tier-effort-fast")).toBeInTheDocument();
    expect(screen.queryByText("Deep reasoning")).toBeNull();
    expect(screen.queryByTestId("tier-effort-deep")).toBeNull();
    delete stableDetail.models;
    delete stableDetail.model_reasoning_supported;
    delete stableDetail.tiers;
  });
});

describe("ProfileDetail — reasoning rows on daemons that cannot use them", () => {
  it("hides the Reasoning row without reasoning support and a tier's effort row without a tier model", () => {
    Object.assign(stableDetail, {
      models: ["openrouter/main"],
      tiers: {
        fast: { model: "", effort: "", reasoning_supported: true },
        deep: { model: "", effort: "", reasoning_supported: false },
      },
    });
    render(<ProfileDetail profile={{ name: "pulse", model: "openrouter/main" }} profiles={[]} activeConnection={{ id: "remote" }} />);
    expect(screen.getByText("Fast model")).toBeInTheDocument();
    expect(screen.queryByText("Reasoning")).toBeNull();
    expect(screen.queryByText("Fast reasoning")).toBeNull();
    expect(screen.queryByTestId("tier-effort-fast")).toBeNull();
    delete stableDetail.models;
    delete stableDetail.tiers;
  });
});

describe("ProfileDetail — a set tier without models", () => {
  it("keeps the tier rows so the override can go back to Profile model", () => {
    Object.assign(stableDetail, {
      models: [],
      tiers: {
        fast: { model: "openrouter/flash", effort: "", reasoning_supported: false },
        deep: { model: "", effort: "", reasoning_supported: false },
      },
    });
    render(<ProfileDetail profile={{ name: "pulse" }} profiles={[]} activeConnection={{ id: "remote" }} />);
    expect(screen.getByText("Fast model")).toBeInTheDocument();
    delete stableDetail.tiers;
    delete stableDetail.models;
  });
});

describe("ProfileDetail — vision model gating", () => {
  it("shows the row only when the daemon reports the read_image setting", () => {
    Object.assign(stableDetail, { models: ["openrouter/main"], vision_model: "" });
    const first = render(
      <ProfileDetail
        profile={{ name: "pulse" }}
        profiles={[]}
        activeConnection={{ id: "remote" }}
      />,
    );
    expect(screen.getByText("Vision model")).toBeInTheDocument();
    expect(screen.getByText("vision field")).toBeInTheDocument();
    first.unmount();

    delete stableDetail.vision_model;
    render(
      <ProfileDetail
        profile={{ name: "pulse" }}
        profiles={[]}
        activeConnection={{ id: "remote" }}
      />,
    );
    expect(screen.queryByText("Vision model")).toBeNull();
    delete stableDetail.models;
  });

  it("keeps a configured override clearable after its provider disappears", () => {
    Object.assign(stableDetail, {
      models: [],
      vision_model: "openrouter/deepseek/deepseek-v4-flash-vision-exp",
    });
    render(
      <ProfileDetail
        profile={{ name: "pulse" }}
        profiles={[]}
        activeConnection={{ id: "remote" }}
      />,
    );
    expect(screen.getByText("Vision model")).toBeInTheDocument();
    expect(screen.getByText("vision field")).toBeInTheDocument();
    delete stableDetail.models;
    delete stableDetail.vision_model;
  });
});

describe("ProfileDetail — no fallback row", () => {
  it("draws no Fallbacks row, even for an older daemon that still sends the list", () => {
    Object.assign(stableDetail, { models: ["openrouter/main"], fallback_models: ["openai/gpt-x"] });
    render(<ProfileDetail profile={{ name: "pulse" }} profiles={[]} activeConnection={{ id: "remote" }} />);
    expect(screen.queryByText("Fallbacks")).toBeNull();
    delete stableDetail.models;
    delete stableDetail.fallback_models;
  });
});

describe("ProfileDetail — workgroups row", () => {
  it("stays mounted while hidden so the loader can report a late count", () => {
    workgroupsProbe.count = 0;
    const { rerender } = render(
      <ProfileDetail profile={{ name: "mira", accent: "#10b981" }} profiles={[]} activeConnection={{ id: "local" }} />,
    );
    expect(screen.getByText("workgroups probe")).not.toBeVisible();
    expect(screen.getByText("Workgroups")).not.toBeVisible();

    workgroupsProbe.count = 3;
    rerender(
      <ProfileDetail profile={{ name: "mira", accent: "#10b981" }} profiles={[]} activeConnection={{ id: "local" }} refreshTick={1} />,
    );
    expect(screen.getByText("workgroups probe")).toBeVisible();
    expect(screen.getByText("Workgroups")).toBeInTheDocument();
  });
});


describe("ProfileDetail — concurrency gating", () => {
  it("hides the concurrency row when the daemon does not report the cap", () => {
    render(<ProfileDetail profile={{ name: "mira", accent: "#10b981" }} profiles={[]} activeConnection={{ id: "local" }} />);
    expect(screen.queryByText("Concurrency")).toBeNull();
    expect(screen.queryByText("pipeline limit")).toBeNull();
  });

  it("shows it once the daemon exposes max_active_workgroups", () => {
    render(
      <ProfileDetail
        profile={{ name: "mira", accent: "#10b981", max_active_workgroups: 5, max_active_workgroups_origin: "default" }}
        profiles={[]}
        activeConnection={{ id: "local" }}
      />,
    );
    expect(screen.getByText("Concurrency")).toBeInTheDocument();
    expect(screen.getByText("pipeline limit")).toBeInTheDocument();
  });
});

describe("ProfileDetail unsaved state", () => {
  it("writes a pending edit to the connection it was made on, even after the view moved to another daemon", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    const { waitFor } = await import("@testing-library/react");
    invoke.mockImplementation(async (cmd) => (cmd === "draft_identity" ? "drafted bio" : null));
    const profile = { name: "doc", model: "a/b" };
    const view = render(<ProfileDetail profile={profile} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />);
    fireEvent.change(screen.getByPlaceholderText("public identity — visible to peers"), { target: { value: "typed" } });
    fireEvent.click(screen.getByRole("button", { name: "Draft" }));
    await waitFor(() => expect(screen.getByPlaceholderText("public identity — visible to peers").value).toBe("drafted bio"));
    view.rerender(<ProfileDetail profile={profile} profiles={[]} activeConnection={{ id: "remote", kind: "remote", role: "admin" }} />);
    view.unmount();
    const writes = invoke.mock.calls.filter(([cmd]) => cmd === "set_config_field");
    expect(writes).toHaveLength(1);
    expect(writes[0][1]).toMatchObject({ profile: "doc", value: "drafted bio", connectionId: "local" });
    invoke.mockReset();
  });

  it("reports an unsaved identity draft and saves a pending debounced field on unmount", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    const { hasDirtySettings } = await import("../../lib/settingsDirty.js");
    const { waitFor } = await import("@testing-library/react");
    invoke.mockImplementation(async (cmd) => (cmd === "draft_identity" ? "drafted bio" : null));
    const view = render(
      <ProfileDetail profile={{ name: "doc", model: "a/b" }} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />,
    );
    expect(hasDirtySettings()).toBe(false);
    fireEvent.change(screen.getByPlaceholderText("public identity — visible to peers"), { target: { value: "typed" } });
    expect(hasDirtySettings()).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Draft" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("draft_identity", { profile: "doc" }));
    await waitFor(() => expect(screen.getByPlaceholderText("public identity — visible to peers").value).toBe("drafted bio"));
    expect(invoke).not.toHaveBeenCalledWith("set_config_field", expect.anything());
    view.unmount();
    expect(invoke).toHaveBeenCalledWith("set_config_field", expect.objectContaining({ profile: "doc", value: "drafted bio", connectionId: "local" }));
    expect(hasDirtySettings()).toBe(false);
    invoke.mockReset();
  });
});

describe("ProfileDetail appearance", () => {
  const profile = { name: "doc", model: "a/b", accent: "#3899e2", shape: "bell" };
  const mount = () =>
    render(<ProfileDetail profile={profile} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />);

  it("opens the picker with the connection's profiles in sidebar order, pinned first", () => {
    const team = [{ name: "abby", model: "a/b", shape: "drop", accent: "#df4b9d" }, profile, { name: "otto", model: "a/b", shape: "bell", accent: "#3ac9f3" }];
    render(<ProfileDetail profile={profile} profiles={team} pinnedProfiles={["otto"]} activeConnection={{ id: "local", kind: "local" }} />);
    fireEvent.click(screen.getByRole("button", { name: "blue bell" }));
    expect(screen.getByRole("img", { name: "With your other profiles: otto, abby, doc (this one)" })).toBeInTheDocument();
    expect(screen.getByText("otto").parentElement).toHaveTextContent("Easy to mix up with otto: same shape, close colour.");
  });

  it("shows the profile's current shape and colour", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    invoke.mockImplementation(async () => null);
    mount();
    expect(screen.getByText("Appearance")).toBeInTheDocument();
    expect(screen.queryByText("accent")).toBeNull();
    expect(screen.getByRole("button", { name: "blue bell" })).toBeInTheDocument();
    invoke.mockReset();
  });

  it("shows the default profile's Twin brand mark as read-only text, with no picker", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    invoke.mockImplementation(async () => null);
    const { container } = render(
      <ProfileDetail profile={{ name: "default", shape: "twin", accent: null }} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />,
    );
    expect(screen.getByText("Twin · brand mark")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /round|bell|twin/i })).toBeNull();
    const twin = container.querySelector("[data-mark='alpi-twin']");
    expect(twin).not.toBeNull();
    expect(twin.querySelector("path[data-body]").getAttribute("fill")).toBe("var(--accent)");
    invoke.mockReset();
  });

  it("reads only the shape field and draws a profile that carries only a fold as the round", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    invoke.mockImplementation(async () => null);
    render(<ProfileDetail profile={{ name: "doc", accent: "#3899e2", fold: "shield" }} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />);
    expect(screen.getByRole("button", { name: "blue round" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "blue bell" })).toBeNull();
    invoke.mockReset();
  });

  it("falls back to the round shape when the daemon reports no shape", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    invoke.mockImplementation(async () => null);
    render(<ProfileDetail profile={{ name: "doc", accent: "#3899e2" }} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />);
    expect(screen.getByRole("button", { name: "blue round" })).toBeInTheDocument();
    invoke.mockReset();
  });

  it("saves a picked shape to tui.shape by name and leaves the accent unwritten", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    const { waitFor } = await import("@testing-library/react");
    invoke.mockImplementation(async () => null);
    mount();
    fireEvent.click(screen.getByRole("button", { name: "blue bell" }));
    fireEvent.click(screen.getByRole("button", { name: "heart" }));
    expect(screen.getByRole("button", { name: "blue heart" })).toBeInTheDocument();
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("set_config_field", { profile: "doc", key: "tui.shape", value: "heart", connectionId: "local" }));
    expect(invoke).not.toHaveBeenCalledWith("set_config_field", expect.objectContaining({ key: "tui.accent" }));
    invoke.mockReset();
  });

  it("saves a picked colour to tui.accent and leaves the shape unwritten", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    const { waitFor } = await import("@testing-library/react");
    invoke.mockImplementation(async () => null);
    mount();
    fireEvent.click(screen.getByRole("button", { name: "blue bell" }));
    fireEvent.click(screen.getByRole("button", { name: "rose #f36a8a" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("set_config_field", { profile: "doc", key: "tui.accent", value: "#f36a8a", connectionId: "local" }));
    expect(invoke).not.toHaveBeenCalledWith("set_config_field", expect.objectContaining({ key: "tui.shape" }));
    invoke.mockReset();
  });

  it("saves the reset to round by name", async () => {
    const { invoke } = await import("@tauri-apps/api/core");
    const { waitFor } = await import("@testing-library/react");
    invoke.mockImplementation(async () => null);
    mount();
    fireEvent.click(screen.getByRole("button", { name: "blue bell" }));
    fireEvent.click(screen.getByRole("button", { name: "Reset to round" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("set_config_field", { profile: "doc", key: "tui.shape", value: "round", connectionId: "local" }));
    invoke.mockReset();
  });

  it("starts the effort draft from the freshly reloaded summary, not a stale detail", () => {
    stableDetail.model_reasoning_effort = "low";
    stableDetail.model_reasoning_supported = true;
    render(
      <ProfileDetail
        profile={{ name: "doc", model: "a/x", model_reasoning_effort: "high" }}
        profiles={[]}
        activeConnection={{ id: "local", kind: "local" }}
      />,
    );
    expect(screen.getByTestId("effort-value")).toHaveTextContent("high");
    delete stableDetail.model_reasoning_effort;
    delete stableDetail.model_reasoning_supported;
  });
});

describe("ProfileDetail — effort levels", () => {
  it("hands the effort field the levels the daemon accepts", () => {
    stableDetail.model_reasoning_supported = true;
    stableDetail.reasoning_efforts = ["low", "medium", "high", "xhigh", "max"];
    render(
      <ProfileDetail
        profile={{ name: "doc", model: "a/x", model_reasoning_effort: "max" }}
        profiles={[]}
        activeConnection={{ id: "local", kind: "local" }}
      />,
    );
    expect(screen.getByTestId("effort-value")).toHaveAttribute("data-levels", "low,medium,high,xhigh,max");
    delete stableDetail.model_reasoning_supported;
    delete stableDetail.reasoning_efforts;
  });
});

describe("ProfileDetail — ALP port", () => {
  it("offers the ALP port only on the local connection", () => {
    const view = render(<ProfileDetail profile={{ name: "pulse" }} profiles={[]} activeConnection={{ id: "local", kind: "local" }} />);
    expect(screen.getByTestId("alp-port-field")).toBeInTheDocument();
    view.rerender(<ProfileDetail profile={{ name: "pulse" }} profiles={[]} activeConnection={{ id: "remote", kind: "remote", role: "admin" }} />);
    expect(screen.queryByTestId("alp-port-field")).toBeNull();
  });
});
