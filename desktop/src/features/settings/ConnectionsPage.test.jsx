import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ConnectionsPage from "./ConnectionsPage.jsx";
import styles from "./ConnectionsPage.module.css";

const invoke = vi.fn();
const notify = vi.fn();
vi.mock("@tauri-apps/api/core", () => ({ invoke: (...args) => invoke(...args) }));
vi.mock("../../primitives/Notification.jsx", () => ({
  useNotify: () => notify,
}));

const summary = {
  totals: { paired: 1, connected: 1, sessions: 4, cost_14d: 0.42 },
  connections: [{
    id: "conn_javi",
    label: "Javi",
    status: "active",
    role: "member",
    profile_scope: ["atlas"],
    last_seen: Math.floor(Date.now() / 1000),
    sessions: 4,
    cost_14d: 0.42,
    usage_days: [{ iso: "2026-07-14", tokIn: 100, tokOut: 20, cost: 0.42 }],
    devices: [{ id: "dev_phone", name: "iPhone", client: "mobile", app_version: "0.2", last_seen: Math.floor(Date.now() / 1000) }],
  }],
};

describe("ConnectionsPage", () => {
  beforeEach(() => {
    invoke.mockReset();
    invoke.mockImplementation((command) => command === "connections_summary" ? Promise.resolve(summary) : Promise.resolve({ ok: true }));
  });

  it("renders the aggregate table and expands usage and devices", async () => {
    const { container } = render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);

    expect(await screen.findByText("Javi")).toBeInTheDocument();
    expect(container.querySelector(".ds-chat-header")).toBeInTheDocument();
    expect(screen.queryByText("pairing endpoint")).toBeNull();
    expect(screen.getByText("4", { selector: `.${styles.rowToggle} .${styles.metric}` })).toBeInTheDocument();
    expect(screen.queryByText(/^(LAST SEEN|SESSIONS|14-DAY)$/)).toBeNull();
    expect(screen.getByText("Last seen")).toBeInTheDocument();
    expect(screen.queryByText("Last activity")).toBeNull();
    expect(container.querySelector(".ds-chat-header [aria-haspopup]")).toBeNull();
    expect(screen.getByText("1 paired · 1 connected").className).toBe(styles.count);
    const total = container.querySelector(`.${styles.totalRow}`);
    expect([...total.children].map((cell) => cell.textContent)).toEqual(["Total", "", "4", "$0.42"]);
    expect([...total.children].slice(2).map((cell) => cell.className)).toEqual([styles.metric, styles.metric]);
    const css = readFileSync(join(import.meta.dirname, "ConnectionsPage.module.css"), "utf8");
    expect(css).toMatch(/\.rowToggle \{ width: 100%; min-height: 60px;/);
    expect(css).not.toMatch(/\.metric small/);
    fireEvent.click(screen.getByText("Javi"));

    expect(await screen.findByText("iPhone")).toBeInTheDocument();
    const seen = screen.getByText("iPhone").closest(`.${styles.deviceRow}`).lastElementChild.firstElementChild;
    expect(seen.textContent).not.toBe("");
    expect(seen.className).toBe(styles.deviceSeen);
    expect(readFileSync(join(import.meta.dirname, "ConnectionsPage.module.css"), "utf8")).toContain(".deviceSeen { color: var(--ink-3); font-size: var(--text-meta); }");
    expect(screen.getByText("14-day total $0.42 · 100 in / 20 out")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Audit log" })).toHaveLength(1);
  });

  it("totals the rows it lists, not the usage of connections deleted since", async () => {
    invoke.mockImplementation((command) => command === "connections_summary"
      ? Promise.resolve({ ...summary, totals: { ...summary.totals, sessions: 99, cost_14d: 9.99 } })
      : Promise.resolve({ ok: true }));
    const { container } = render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    const total = container.querySelector(`.${styles.totalRow}`);
    expect([...total.children].slice(2).map((cell) => cell.textContent)).toEqual(["4", "$0.42"]);
  });

  it("keeps host network setup out of connection administration", async () => {
    render(
      <ConnectionsPage
        profiles={[{ name: "default", advertise_host: "" }]}
        activeConnection={{ id: "local", kind: "local" }}
      />,
    );

    expect(await screen.findByText("Javi")).toBeInTheDocument();
    expect(screen.queryByText("Client access")).toBeNull();
    expect(screen.queryByText("WS / WSS routes")).toBeNull();
    expect(invoke).not.toHaveBeenCalledWith("network_status");
  });

  it("adds another device to the existing connection", async () => {
    invoke.mockImplementation((command) => {
      if (command === "connections_summary") return Promise.resolve(summary);
      if (command === "connections_add_device") return Promise.resolve({
        connection_id: "conn_javi", pairing_id: "pair_1", pairing_status: "pending",
        pairing_token: "grant", expires_at: 1_800_000_000,
        label: "Javi", pairing_name: "Atlas daemon", url: "wss://client.example.com",
      });
      if (command === "connections_pairing_status") return Promise.resolve({ status: "pending" });
      return Promise.resolve({ ok: true });
    });
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);
    fireEvent.click(await screen.findByText("Javi"));
    fireEvent.click(screen.getByText("Add device"));

    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_add_device", {
      targetId: "conn_javi", provisioner: false, connectionId: "local",
    }));
    expect(await screen.findByText("Pair a device with Javi")).toBeInTheDocument();
    expect(screen.getByText(/alpi:\/\/device/).textContent).toContain("name=Atlas+daemon");
    expect(screen.getByText(/alpi:\/\/device/).textContent).toContain("url=wss%3A%2F%2Fclient.example.com");
    expect(screen.getByText(/alpi:\/\/device/).textContent).toContain("pairing_token=grant");
    expect(screen.getByText("pending")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_cancel_pairing", {
      targetId: "conn_javi", pairingId: "pair_1", connectionId: "local",
    }));
  });

  it("confirms before revoking one device", async () => {
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);
    fireEvent.click(await screen.findByText("Javi"));
    fireEvent.click(screen.getByText("Revoke"));

    expect(screen.getByText("Revoke iPhone?")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(invoke).not.toHaveBeenCalledWith("connections_revoke_device", expect.anything());
    fireEvent.click(screen.getByText("Revoke device"));

    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_revoke_device", {
      targetId: "conn_javi",
      deviceId: "dev_phone",
      connectionId: "local",
    }));
  });

  it("updates a connection from selected profiles to all profiles", async () => {
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    expect(screen.queryByRole("checkbox", { name: "All profiles" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Edit connection" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "All profiles" }));
    fireEvent.click(screen.getByText("Save changes"));

    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_update", {
      targetId: "conn_javi",
      label: "Javi",
      role: "member",
      profiles: [],
      sessionScope: "connection",
      connectionId: "local",
    }));
  });

  it("says what the admin role grants when it is chosen, and nothing for a member", async () => {
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    fireEvent.click(screen.getByRole("button", { name: "Edit connection" }));
    expect(document.querySelector("[data-role-note]")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Role" }));
    fireEvent.click(await screen.findByText("Admin"));
    expect(document.querySelector("[data-role-note]").textContent).toMatch(/full control of the computer alpi runs on/);
  });

  it("leads a member connection with the profiles it reaches, then its role and devices", async () => {
    render(<ConnectionsPage profiles={[{ name: "atlas", accent: "#3899e2", shape: "bell" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    const access = screen.getByLabelText("atlas");
    expect(access.querySelector("[data-shape='bell']")).not.toBeNull();
    expect(access.nextElementSibling.textContent).toBe("member · 1 device");
  });

  it("names the scope plainly while the roster is still empty, never as removed", async () => {
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    const access = screen.getByRole("group", { name: "atlas" });
    expect(access.textContent).toBe("atlas");
    expect(access.querySelector("[title]")).toBeNull();
  });

  it("switches a connection to private per-device sessions from the edit modal", async () => {
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    fireEvent.click(screen.getByRole("button", { name: "Edit connection" }));
    fireEvent.click(screen.getByRole("button", { name: "Session scope" }));
    fireEvent.click(screen.getByText("Private to each device"));
    fireEvent.click(screen.getByText("Save changes"));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_update", expect.objectContaining({
      targetId: "conn_javi",
      sessionScope: "device",
    })));
  });

  it("mints a provisioning grant when the box beside Add device is ticked", async () => {
    invoke.mockImplementation((command) => {
      if (command === "connections_summary") return Promise.resolve(summary);
      if (command === "connections_add_device") return Promise.resolve({
        connection_id: "conn_javi", pairing_id: "pair_2", pairing_status: "pending", provisioner: true,
        pairing_token: "grant", expires_at: 1_800_000_000,
        label: "Javi", pairing_name: "Atlas daemon", url: "wss://client.example.com",
      });
      if (command === "connections_pairing_status") return Promise.resolve({ status: "pending" });
      return Promise.resolve({ ok: true });
    });
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    fireEvent.click(screen.getByText("Javi"));
    const box = await screen.findByRole("checkbox", { name: /may add and revoke devices/ });
    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "Add device" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_add_device", {
      targetId: "conn_javi",
      provisioner: true,
      connectionId: "local",
    }));
    expect(await screen.findByText(/may add and revoke its siblings/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /may add and revoke devices/ }).checked).toBe(false);
  });

  it("keeps row actions outside the expanded panel and dims other rows", async () => {
    invoke.mockImplementation((command) => command === "connections_summary" ? Promise.resolve({
      ...summary,
      connections: [
        ...summary.connections,
        { ...summary.connections[0], id: "conn_other", label: "Other" },
      ],
    }) : Promise.resolve({ ok: true }));
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);

    await screen.findByText("Javi");
    expect(screen.getAllByRole("button", { name: "Edit connection" })).toHaveLength(2);
    fireEvent.click(screen.getByText("Javi"));

    expect(screen.getByText("Other").closest(`.${styles.group}`)).toHaveClass(styles.mutedGroup);
    expect(screen.getByText("Javi").closest(`.${styles.group}`)).toHaveClass(styles.activeGroup);
  });

  it("marks only disabled connections and tones down their row", async () => {
    invoke.mockImplementation((command) => command === "connections_summary" ? Promise.resolve({
      ...summary,
      connections: [{ ...summary.connections[0], status: "disabled" }],
    }) : Promise.resolve({ ok: true }));
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);

    const disabled = await screen.findByText("disabled");
    expect(disabled).toBeInTheDocument();
    expect(screen.getByText("Javi").closest(`.${styles.row}`)).toHaveClass(styles.disabledRow);
    expect(screen.queryByText("active")).toBeNull();
  });

  it("sorts by activity and searches connection and device metadata", async () => {
    invoke.mockImplementation((command) => command === "connections_summary" ? Promise.resolve({
      ...summary,
      connections: [
        { ...summary.connections[0], last_seen: 10 },
        {
          ...summary.connections[0],
          id: "conn_recent",
          label: "Recent",
          last_seen: 20,
          devices: [{ ...summary.connections[0].devices[0], id: "dev_mac", name: "Studio Mac" }],
        },
      ],
    }) : Promise.resolve({ ok: true }));
    const { container } = render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);

    await screen.findByText("Recent");
    expect([...container.querySelectorAll(`.${styles.identity} strong`)].map((node) => node.textContent)).toEqual([
      "Recent",
      "Javi",
    ]);

    fireEvent.change(screen.getByRole("searchbox", { name: "Search connections" }), {
      target: { value: "Studio Mac" },
    });

    expect(screen.getByText("Recent")).toBeInTheDocument();
    expect(screen.queryByText("Javi")).toBeNull();
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
    expect(screen.getByText("1 of 2").className).toBe(styles.count);
    expect(container.querySelector(`.${styles.totalRow}`)).toBeNull();
    expect(readFileSync(join(import.meta.dirname, "ConnectionsPage.module.css"), "utf8")).toContain(".count { flex-shrink: 0; font-size: var(--text-meta); }");
  });

  it("confirms before disabling and enables directly", async () => {
    const disabledSummary = {
      ...summary,
      connections: [{ ...summary.connections[0], status: "disabled" }],
    };
    let currentSummary = summary;
    invoke.mockImplementation((command, args) => {
      if (command === "connections_summary") return Promise.resolve(currentSummary);
      if (command === "connections_set_status") {
        currentSummary = args.status === "disabled" ? disabledSummary : summary;
      }
      return Promise.resolve({ ok: true });
    });
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);

    fireEvent.click(await screen.findByRole("button", { name: "Disable connection" }));
    expect(screen.getByText("Disable Javi?")).toBeInTheDocument();
    expect(invoke).not.toHaveBeenCalledWith("connections_set_status", expect.anything());
    fireEvent.click(screen.getByText("Cancel"));
    expect(invoke).not.toHaveBeenCalledWith("connections_set_status", expect.anything());

    fireEvent.click(screen.getByRole("button", { name: "Disable connection" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Disable connection" }).at(-1));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_set_status", {
      targetId: "conn_javi",
      status: "disabled",
      connectionId: "local",
    }));

    await screen.findByText("disabled");
    fireEvent.click(screen.getByRole("button", { name: "Enable connection" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_set_status", {
      targetId: "conn_javi",
      status: "active",
      connectionId: "local",
    }));
  });

  it("presents the internal default profile as alpi in the hero title", async () => {
    render(<ConnectionsPage profiles={[{ name: "default", accent: "#abc123" }]} activeConnection={{ id: "local" }} />);
    expect(await screen.findByText("alpi", { selector: "h1" })).toBeInTheDocument();
  });

  it("reuses the existing device pairing modal for a new connection", async () => {
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);

    fireEvent.click(await screen.findByText("New connection"));

    expect(screen.getByText("Pair a new device")).toBeInTheDocument();
    expect(screen.getByText("Grant admin access")).toBeInTheDocument();
    expect(screen.getByText(/Full control of the computer alpi runs on/)).toBeInTheDocument();
    expect(screen.getByText("Generate pairing code")).toBeInTheDocument();
    expect(screen.queryByText("Create connection")).toBeNull();
  });

  it("waits for connections and activity with placeholder rows, never a word", async () => {
    invoke.mockImplementation(() => new Promise(() => {}));
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);
    expect((await screen.findByRole("status", { name: "Loading connections" })).querySelectorAll("[class*=listRow]")).toHaveLength(3);
    expect(document.body.textContent).not.toMatch(/Loading/);
  });

  it("waits for the audit log with placeholder rows, never a word", async () => {
    invoke.mockImplementation((command) => (command === "audit_list" ? new Promise(() => {}) : Promise.resolve(summary)));
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);
    fireEvent.click(await screen.findByRole("button", { name: "Audit log" }));
    expect((await screen.findByRole("status", { name: "Loading activity" })).querySelectorAll("[class*=listRow]")).toHaveLength(4);
    expect(document.body.textContent).not.toMatch(/Loading/);
  });

  it("shows bounded administrative activity without chat content", async () => {
    invoke.mockImplementation((command) => {
      if (command === "connections_summary") return Promise.resolve(summary);
      if (command === "audit_list") return Promise.resolve({
        entries: [{
          id: "audit_1",
          timestamp: "2026-08-08T10:00:00.000Z",
          connection_id: "conn_owner",
          connection_label: "Owner",
          device_id: "dev_mac",
          device_name: "MacBook Pro",
          method: "host.connections.revoke_device",
          target: { connection_id: "conn_javi", device_id: "dev_phone" },
          target_connection_label: "Javi",
          target_device_name: "iPhone",
          result: "success",
        }],
        next_cursor: "",
      });
      return Promise.resolve({ ok: true });
    });
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);

    const activityButton = await screen.findByRole("button", { name: "Audit log" });
    expect(activityButton.querySelector('path[d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"]')).not.toBeNull();
    fireEvent.click(activityButton);

    expect(await screen.findByRole("heading", { name: "Audit log" })).toBeInTheDocument();
    expect(screen.getByText("Administrative changes only · messages are never recorded here")).toBeInTheDocument();
    expect(await screen.findByText("Revoked device")).toBeInTheDocument();
    const when = screen.getByText("Revoked device").closest(`.${styles.auditRow}`).firstElementChild;
    expect(when.textContent).toBe(new Date("2026-08-08T10:00:00.000Z").toLocaleString([], { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }));
    expect(when.className).toBe(styles.auditWhen);
    expect(readFileSync(join(import.meta.dirname, "ConnectionsPage.module.css"), "utf8")).toContain(".auditWhen { color: var(--ink-3); font-size: var(--text-meta); }");
    expect(screen.getByText("MacBook Pro")).toBeInTheDocument();
    expect(screen.getByText(/iPhone/, { selector: "span" })).toBeInTheDocument();
    expect(invoke).toHaveBeenCalledWith("audit_list", {
      sourceConnectionId: "local",
      targetConnectionId: null,
      deviceId: null,
      result: null,
      cursor: null,
      limit: 100,
    });
  });

  it("does not present a remote self-label as the local host", async () => {
    invoke.mockImplementation((command) => {
      if (command === "connections_summary") return Promise.resolve(summary);
      if (command === "audit_list") return Promise.resolve({
        entries: [{
          id: "audit_spoof",
          timestamp: "2026-08-08T10:00:00.000Z",
          connection_id: "conn_remote",
          connection_label: "Local host",
          device_id: "dev_remote",
          device_name: "Local host",
          source: "remote",
          role: "member",
          method: "host.connections.register_device",
          target: {},
          result: "success",
        }],
        next_cursor: "",
      });
      return Promise.resolve({ ok: true });
    });
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);

    fireEvent.click(await screen.findByRole("button", { name: "Audit log" }));

    expect(await screen.findByText("dev_remote")).toBeInTheDocument();
    expect(screen.getByText("remote · member · conn_remote / dev_remote")).toBeInTheDocument();
    expect(screen.queryByText("Local host", { selector: "strong" })).toBeNull();
  });

  it("names a failed load and retries it instead of loading forever", async () => {
    let calls = 0;
    invoke.mockImplementation((command) => {
      if (command === "connections_summary") {
        calls += 1;
        return calls === 1 ? Promise.reject(new Error("socket closed")) : Promise.resolve(summary);
      }
      return Promise.resolve({ ok: true });
    });
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByRole("alert");
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't load connections");
    expect(screen.queryByText("Loading connections…")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await screen.findByText("Javi");
  });

  it("offers a refresh from the header and says when nothing is paired yet", async () => {
    let calls = 0;
    invoke.mockImplementation((command) => {
      if (command === "connections_summary") {
        calls += 1;
        return Promise.resolve({ connections: summary.connections.filter((row) => row.id === "host"), totals: {} });
      }
      return Promise.resolve({ ok: true });
    });
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText(/No paired apps yet/);
    fireEvent.click(screen.getByRole("button", { name: "Refresh connections" }));
    await waitFor(() => expect(calls).toBe(2));
  });
});

const editRow = (label) => fireEvent.click(within(screen.getByText(label).closest(`.${styles.row}`)).getByRole("button", { name: "Edit connection" }));

describe("ConnectionsPage · access ends", () => {
  const now = Math.floor(Date.now() / 1000);
  const withEnds = {
    ...summary,
    connections: [
      { id: "host", label: "Host", status: "active", role: "admin", profile_scope: [], expires_at: null, expired: false, devices: [], sessions: 0, cost_14d: 0, usage_days: [] },
      { ...summary.connections[0], expires_at: null, expired: false },
      { ...summary.connections[0], id: "conn_ana", label: "Ana", expires_at: now + 8 * 86400, expired: false },
      { ...summary.connections[0], id: "conn_old", label: "Audit", expires_at: now - 60, expired: true },
    ],
  };

  beforeEach(() => {
    invoke.mockReset();
    invoke.mockImplementation((command) => {
      if (command === "connections_summary") return Promise.resolve(withEnds);
      if (command === "devices_generate") return Promise.resolve({ connection_id: "conn_new", pairing_id: "p1", pairing_token: "g", pairing_status: "pending", url: "ws://h:1", label: "Guest" });
      if (command === "connections_pairing_status") return Promise.resolve({ status: "pending" });
      return Promise.resolve({ ok: true });
    });
  });

  it("shows how long each connection lasts and dims an ended one", async () => {
    const { container } = render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Ana");
    expect(container.querySelector('[data-end="quiet"]').textContent).toMatch(/^ends in \d+ days$/);
    const ended = container.querySelector('[data-end="ended"]');
    expect(ended.textContent).toMatch(/^ended /);
    expect(ended.closest(`.${styles.row}`).className).toContain(styles.disabledRow);
    expect(screen.getByText("Javi").closest(`.${styles.row}`).querySelector("[data-end]")).toBeNull();
  });

  it("sends the chosen end when a connection is created", async () => {
    render(<ConnectionsPage profiles={[]} activeConnection={{ id: "local" }} />);
    fireEvent.click(await screen.findByText("New connection"));
    fireEvent.change(screen.getByPlaceholderText(/MacBook Pro/), { target: { value: "Guest" } });
    fireEvent.click(screen.getByRole("button", { name: "Access ends" }));
    fireEvent.click(screen.getByText("In 7 days"));
    expect(screen.getByText(/stops working at the end of that day/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Generate pairing code"));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("devices_generate", expect.objectContaining({ label: "Guest", expiresAt: expect.any(Number) })));
    const sent = invoke.mock.calls.find(([command]) => command === "devices_generate")[1].expiresAt;
    const end = new Date(sent * 1000);
    expect([end.getHours(), end.getMinutes()]).toEqual([23, 59]);
  });

  it("brings an ended connection back from the edit modal with a new end", async () => {
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Audit");
    editRow("Audit");
    expect(screen.getByText(/bring every device back/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Access ends" }));
    fireEvent.click(screen.getByText("In 30 days"));
    fireEvent.click(screen.getByText("Save changes"));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_set_end", expect.objectContaining({ targetId: "conn_old", expiresAt: expect.any(Number) })));
  });

  it("removes an end with Never and leaves an untouched end alone", async () => {
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Ana");
    editRow("Ana");
    fireEvent.click(screen.getByText("Save changes"));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_update", expect.objectContaining({ targetId: "conn_ana" })));
    expect(invoke.mock.calls.some(([command]) => command === "connections_set_end")).toBe(false);

    editRow("Ana");
    fireEvent.click(screen.getByRole("button", { name: "Access ends" }));
    fireEvent.click(screen.getByText("Never"));
    fireEvent.click(screen.getByText("Save changes"));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("connections_set_end", expect.objectContaining({ targetId: "conn_ana", expiresAt: null })));
  });

  it("offers no end to a daemon whose rows do not carry it", async () => {
    invoke.mockImplementation((command) => command === "connections_summary" ? Promise.resolve(summary) : Promise.resolve({ ok: true }));
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    fireEvent.click(screen.getByRole("button", { name: "Edit connection" }));
    expect(screen.queryByRole("button", { name: "Access ends" })).toBeNull();
    fireEvent.click(screen.getByText("Cancel"));
    fireEvent.click(screen.getByText("New connection"));
    expect(screen.queryByRole("button", { name: "Access ends" })).toBeNull();
  });
});

describe("ConnectionsPage · access ends failures", () => {
  it("refreshes the list and names the half that failed when the end cannot be saved", async () => {
    const now = Math.floor(Date.now() / 1000);
    const rows = { ...summary, connections: [{ ...summary.connections[0], expires_at: now + 86400 * 5, expired: false }] };
    let summaries = 0;
    invoke.mockReset();
    invoke.mockImplementation((command) => {
      if (command === "connections_summary") { summaries += 1; return Promise.resolve(rows); }
      if (command === "connections_set_end") return Promise.reject(new Error("socket closed"));
      return Promise.resolve({ ok: true });
    });
    render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    const before = summaries;
    fireEvent.click(screen.getByRole("button", { name: "Edit connection" }));
    fireEvent.click(screen.getByRole("button", { name: "Access ends" }));
    fireEvent.click(screen.getByText("Never"));
    fireEvent.click(screen.getByText("Save changes"));
    await waitFor(() => expect(summaries).toBeGreaterThan(before));
    expect(notify).toHaveBeenCalledWith(expect.objectContaining({ title: "Saved, but couldn’t change the end" }));
  });

  it("dims a row the daemon reports as ended even if the local clock disagrees", async () => {
    const now = Math.floor(Date.now() / 1000);
    invoke.mockReset();
    invoke.mockImplementation((command) => command === "connections_summary"
      ? Promise.resolve({ ...summary, connections: [{ ...summary.connections[0], expires_at: now + 3600 * 30, expired: true }] })
      : Promise.resolve({ ok: true }));
    const { container } = render(<ConnectionsPage profiles={[{ name: "atlas" }]} activeConnection={{ id: "local" }} />);
    await screen.findByText("Javi");
    expect(container.querySelector('[data-end="ended"]')).not.toBeNull();
  });
});
