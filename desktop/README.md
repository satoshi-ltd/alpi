# alpi desktop

The Tauri app connects to a local daemon or to a paired remote daemon.
Select a connection and a profile to chat, resume a session, review activity,
answer requests, manage schedules and work with other profiles in a workgroup.
Closing the main window hides it in the tray. Use Quit to end the app.

## Connect

- On macOS or Linux, choose **Install and start alpi** in the welcome screen
  or follow the [installation guide](../docs/INSTALL.md). An existing local
  daemon accepts same-user requests on its Unix socket without pairing.
- For a remote daemon, set up a route and a connection on that machine,
  then pair this device. See [Deployments](../docs/DEPLOYMENTS.md).
  The Windows desktop build also works as a remote client.

## Develop

Use stable Rust, Node 24 and the pnpm version pinned in `package.json`.
From this directory, run

```sh
pnpm install --frozen-lockfile
pnpm tauri dev
```

The development command starts Vite and Tauri. Ctrl+C in that terminal
stops the development process. The daemon has its own lifecycle.

## Find the code

- `src/` contains the React views, hooks and CSS Modules. Shared client
  logic and visual tokens live in [common/](../common/).
- `src-tauri/src/lib.rs` exposes the app commands. `host_client.rs` carries
  `host.*` requests over the local socket or a remote WebSocket. Keep
  blocking work off the main thread.
- Profile data comes from the daemon. A local file change can trigger a
  refresh. Only the daemon talks ALP to peers.

Run `python3 scripts/validate.py` from the repository root before release.
For a focused check here, run `pnpm test`, `pnpm build` and
`cargo test --manifest-path src-tauri/Cargo.toml`.

See the [client contracts](../docs/ARCHITECTURE.md#contracts-clients-and-consumers-rely-on),
[design kit](../design/README.md) and [release guide](RELEASING.md).
