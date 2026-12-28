# Tools answer pack

## Answer directly

- Prefer the native tool over shelling out: `read_file` over `terminal cat`,
  `knowledge`/`search` over `terminal grep`, `write_file` / `edit_file` over
  `terminal sed/perl -i`.
- The workspace is the default root for relative paths, not a sandbox.
  Use `alpi setup` → Workspace to change it. Even absolute paths must pass sensitive-path checks and the profile's file-tool read and write limits. Never bypass these with a shell.
- `edit_file` refuses an edit that would make a parsing `.py`/`.json`/`.yaml`/`.toml`
  file unparseable; a file that already failed to parse can be edited. A missed
  `old_string` comes back with the closest line and its number.
- `read_file` numbers lines from 1 and `offset` is that number. A read that
  does not cover the whole file ends with `[lines a–b of N; continue with
  offset=…]`. Given a folder, it returns the folder's entries (200 at most).
- A tool result over its size cap keeps its first four fifths and its last fifth
  around a line `… [N chars elided by tool budget] …`: the middle is gone, so ask
  again more narrowly for what it held.
- `delegate` and `research` sub-agents are given today's date. A `delegate` or
  `research` batch whose tasks all failed comes back as a failed call, with each
  failure listed.
- Content `search` filters each matched file through the same sensitive-path
  denylist as `read_file`; credential-store filenames may be discoverable in
  filename mode, but their contents are never returned.
- `search` reads hidden files and folders (`.github/`, dotfiles) and skips noise
  folders, `.git` included, unless `include_noise=true`. Rooted at the home
  folder or above, hidden folders are not entered: name the folder to look inside one. In content mode
  `context=N` adds N lines around each match (`path-line-text`) and
  `files_only=true` lists `path:count` per file. A result cut at `limit` ends
  with how many matches or files were left out.
- A tool that has nothing to work with is not offered: `email` without a
  configured account, `peer` without a pinned peer, and the workgroup tools
  (`workgroup_post`, `workgroup_file`, `workgroup_search`, `index_workgroups`)
  in a profile that is in no workgroup. A call to one answers `tool
  unavailable: <name> (<reason>)`; tell the user what to set up (`alpi setup →
  Email`, `alpi peers add`, create or join a workgroup). It appears within a
  minute of the setup. `alpi doctor` lists these as information, not warnings.
- Tool availability is dynamic: unavailable tools are hidden from the schema;
  `tools.deny` hides and refuses tools per profile; a denied action also takes
  the parameters only it reads out of the schema (`knowledge`, `skill`). A probe tests what fails at
  call time, not a proxy: `browser` requires Chromium's system libraries, not
  just an importable `playwright`.
- Attachments are turn input unless explicitly learned. Output attachments are
  tool-produced files surfaced separately from the final text.
- Use `alpi_knowledge` first for questions about alpi itself.
- Tool arguments are one JSON object, with nested objects and arrays sent as
  structures, never as JSON-encoded strings. `arguments for <tool> are …; the
  call did not run` means nothing executed: resend the complete call. When it
  adds that the output-token limit cut the call off, the same payload will be
  cut again — make the call smaller if the tool allows it, otherwise report the
  limit instead of retrying. Never probe or pad a call to test the transport;
  the error says what was wrong with the arguments.

## Registered tool families

| Family | Tools | Use |
|---|---|---|
| Knowledge wiki | `knowledge` | Synthesized Markdown pages under `<workspace>/knowledge/`; SQLite is only the derived search index. |
| Session recall | `session_search`, `session_read`, `recall_sessions`, `index_sessions` | Lexical then semantic search over past local chat sessions; `session_read` lists recent sessions and opens a windowed turn slice (around a phrase or index) with no LLM call. |
| Workgroup recall | `workgroup_search`, `index_workgroups` | Semantic search over hub-owned workgroup transcripts. |
| Files | `read_file`, `write_file`, `edit_file`, `delete_file`, `search` | Direct filesystem work; deletion is workspace-only. Overwriting with `write_file` keeps the file's mode, owner and hard links (a script stays executable) and refuses a read-only file; a failed write is an error result that names the cause. |
| Documents | `attach_file`, `pdf` | Attach a file you made; `pdf` makes a PDF from Markdown in `out/` and attaches it. |
| Terminal | `terminal` | Shell commands when no native tool fits. Approval + guards apply. |
| Web/browser | `web_search`, `web_fetch`, `web_extract`, `browser`, `research` | Web information; `research` is read-only sub-agent work. |
| Memory | `memory`, `todo` | Durable profile memory and per-turn task tracking. `todo(action="add", items=[…])` adds a whole plan in one call; `content` adds one task; a line break starts another task. The first task starts by itself and `complete` starts the next pending one, so `start` is only for working on another task than the one in progress (the one in progress goes back to pending). A list holds at most 50 tasks of 500 characters; an `add` past that is refused whole. |
| Skills/state | `skill`, `db` | Create/run reusable skills; skill-local SQLite state (`db` is withheld from peers without `tools.allow`; member devices keep it). |
| Communication | `notify`, `email`, `schedule`, `peer`, `workgroup`, `ask_user` | Push to the owner's apps, reach third parties by email, schedules, ALP peers/workgroups, clarification UI. |
| Media | `read_image`, `tts`, `stt` | Vision, speech synthesis, speech transcription. |
| Delegation | `delegate` | Write-capable focused sub-agent. |
| Self-knowledge | `alpi_knowledge` | Packaged docs about alpi. |

`search` is the registered name from `alpi/tools/search.py`. If conversation
text calls it "search_files" or "workspace grep", still use the schema name the
model actually sees.

## Selection rules

- **Current attached file**: do not index or search just to read an attachment
  from the current turn. The engine has already supplied it to the model. If the
  user says "learn this", call `knowledge(action="ingest")`.
- **Durable company/project knowledge**: use
  `knowledge(action="ingest")` for explicit learning from a source file or
  attachment, then `knowledge(action="search")` for later recall. The raw
  source is not copied; synthesized Markdown under `<workspace>/knowledge/` is
  the source of truth.
- **Past chat memory**: `session_search` first for exact words; `session_read`
  to open the exact turn window of a found session; `recall_sessions` when the
  wording is fuzzy/semantic. Indexing is opt-in via `index_sessions`.
- **Workgroup history**: use `workgroup_search` only on hub-owned workgroups.
  It is profile-local, scoped per workgroup, and opt-in via `index_workgroups`.
- **Risky shell command**: use `terminal` only when needed. Caution commands
  may prompt for approval; dangerous commands are refused, including any that
  names a credential path (alpi `.env`/`secrets`, `~/.ssh`, `~/.aws`) however it
  is spelled, and running downloaded code. A path built inside a script is not seen.
- **Long shell command**: start it with `terminal(action="background")` and block
  on it with `action="wait"`, which returns the new output and the exit code when
  it ends or after `timeout` seconds; do not poll `status`. `action="list"` shows your background jobs (pid, running or exit code, elapsed). Commands run under bash where the host has it
  (`sh` otherwise; the environment block says which). A foreground command
  that passes its `timeout` (120 s by default) is stopped and returns what it
  printed until then (the last 8,000 bytes). `action="kill"` (only for a pid `background` returned; any other pid is refused) stops the command
  and its process group while the command itself is still running. For one whose
  shell already ended but left processes behind (`server &`), `wait` and `status`
  list them and `kill` with the job's pid stops them; after a daemon restart that
  list is gone and they have to be stopped with a shell `kill <pid>`.
  `action="output"` with `offset` reads a log from that byte. Commands get no
  stdin: one that asks a question reads end-of-file.
- **Discrete user choice**: use `ask_user` for 2-4 realistic options; do not use
  it as a pre-confirmation for terminal approvals.
- **Reusable procedure**: make or update a skill with `skill`, not ad-hoc files
  under `skills/`.
- **Alert the owner**: use `notify(text, title?, summary?, type?)` to push to the
  user's own paired apps — a reminder, an alert, a finished result. Write a short
  `title`, a one- or two-sentence `summary` and the detail in `text` (see the
  notifications reference). `type` is `info` (default) | `warning` | `error`;
  warning and error pin the notification under To fix until it is read, so
  set them only when the owner has to act. Works in chat, skills, and scheduled jobs. If the user asks to be
  notified / pinged / reminded — even mid-chat — that request IS an order to
  call `notify`; don't just answer in text. Only skip it when you'd be firing it
  purely to duplicate an answer the user is already reading and never asked to
  be pushed.
- **Reach a third party**: use the `email` tool
  (`list/search/read/send/reply/forward/move/delete`) over IMAP/Gmail to send
  to someone other than the owner. Email is on-demand only — nothing polls the
  inbox. A profile can hold N accounts (any mix of IMAP and Gmail); the
  `account` param picks one by address or id, or by type (`gmail`, `imap`) or domain when only one account fits (defaults to the only account when
  there is one). Sending email is NOT notifying the owner, and it has no `type`
  axis. To reach the owner, use `notify`.
- **Scheduled delivery**: a job pushes to the owner's apps when `notify: true`
  (default silent). To also reach a third party, the job's prompt calls the
  `email` tool explicitly — it is an action, not a schedule field.
- **Naming a job**: give every job a short `title` and a one-sentence
  `description` of what it does (English, at most 160 characters, one line);
  the apps list jobs by them and show the cron only as a fact.

## Attachments

Inbound per-turn attachments:

- Any file type is accepted. Known types are read inline: images
  (`png/jpeg/webp`), PDF, and text/source files (`txt/md/csv/json/yaml/html`,
  plus common code suffixes). Anything else attaches as an OPAQUE file — not
  shown inline; you get its name/mime/size and a temp path, and open it
  yourself with a tool or skill if you need its contents.
- The engine validates magic bytes, text-vs-binary, per-file caps, turn caps,
  and count caps before the model sees them.
- PDFs: digital text is extracted (bounded by the text-char cap, no page cap).
  A scanned PDF falls back on a vision model to page images, and on a text-only
  model to on-device OCR text — no knowledge tool needed for a one-off summary.
- Images on a text-only model are not OCR'd; the model gets a note that it
  can't see the image (switch to a vision model to read it).
- Session history stores bytes-free metadata. A best-effort local path may be
  kept for client thumbnails, but it is not durable storage and may be
  unfetchable from another device.
- Remote clients stage files through `host.attachments.stage`; the daemon then
  owns a temporary local path for the turn.

`read_image` is the explicit tool path for inspecting an image by file path or
URL. Its optional `tools.read_image.model` override also powers browser
screenshot analysis; empty means the profile model. The override never reroutes
the inline image attachments above, which remain inputs to the main turn.

Output attachments (MM.2):

- A scripted tool/skill can return JSON with an absolute `out` path. The engine
  validates the produced file under allowed roots, checks mime/magic/size, and
  stores bytes-free `output_attachments` on the turn.
- Rich clients render images inline and other files as chips; text-only
  surfaces get the shared textual attachment list.
- Do not rely on a markdown `![](/path)` as the source of truth. The attachment
  channel is authoritative.
- Supported output kinds: `image`, `pdf`, `text`, `sheet`, `doc`, `deck`, `file`
  (Office files must be real ZIP-based `xlsx/docx/pptx`).
- A PDF the user asks for: write the document in Markdown and call
  `pdf(markdown=…)` (or `pdf(path=<a .md you wrote>)`). It writes a new file in
  `out/` and attaches it to the reply (the apps and the console show it; a
  scheduled run delivers only text; to email it, pass the file to `email` as an
  attachment). Say in one line what you attached; do not paste the document into
  the reply as well. Supported: headings, bold/italic, `~~strikethrough~~`, inline code, lists, quotes,
  tables (long ones continue on the next page with their header), code blocks,
  `---`, `http(s)`/`mailto` links, ```` ```chart ```` blocks (drawn as tables) and
  `<!-- pagebreak -->` on its own line to start a new page (one page per section,
  per profile…). `title` sets the footer; `name` the file name. Images are not
  embedded yet (their alt text shows). Characters outside the Latin and
  Cyrillic alphabets print as `?` (Greek beyond a few symbols such as μ and Ω,
  Chinese, Arabic…); symbol emoji are dropped. Limits: 150,000 characters of
  Markdown, 300 pages, 20,000 cells per table or chart, 20 MiB.
- A report someone only wants to read can stay a reply: the apps export any
  reply to a styled PDF too (see `notifications`).

## Knowledge wiki

- Knowledge pages live under `<workspace>/knowledge/`; Markdown is the source of
  truth and `<home>/knowledge.sqlite` is a rebuildable derived index.
- `knowledge_search(query, k=5)` (the same as `knowledge(action="search", …)`, which still runs; `path` without `query` opens a page) returns synthesized pages for
  compiled durable concepts/projects/people/sources. Each result's `updated_at`
  (`YYYY-MM-DD`, empty when the page's date is not ISO) is the page's frontmatter
  date: when the page was last written, or the source's date when a sync or an
  import sets it (pages ingested or maintained here get the write time). When an
  answer rests on an old page, say its date. One bundle is indexed at a
  time: a `path` the index was not built for yields no results and a hint naming
  the indexed bundle, never another bundle's pages. Send `action` and `query`,
  adding `k` or `path` only if needed; the ingest flags are not for search. A
  call without `query` whose `path` is a page of the indexed bundle (a result's `path`)
  returns that page as `{path, content}`: that is how to open a result. Any
  other call without `query` is refused with `Empty query` and the form to
  resend, even when the terms went into another argument: resend them in `query`.
- `knowledge(action="ingest", source_path?|name?, topic?, ocr?)` reads a source
  file or current-turn attachment, synthesizes Markdown pages, updates
  `index.md` and `log.md`, lints, and refreshes the derived index. It does not
  save a raw copy of the source document.
- `knowledge(action="maintain", source_path?, topic?, apply=true, ocr=false)` is
  the explicit LLM-wiki workflow for reorganizing or updating durable pages. The
  synthesizer sees the current full body of each related page; an existing page
  is rewritten only when it received that body in full (`truncated: true` marks a
  body cut by the size caps), otherwise it lands in `skipped` with the reason and
  the file stays untouched. `pages` lists `bytes_before` / `bytes_after` per
  written page: a shrink is visible, tell the user instead of staying quiet.
  Nothing is written unless every proposed page validates, so a rejected proposal
  leaves the bundle exactly as it was and does not create one that was not there.
  A proposed folder that differs only in case from one that exists lands in the
  existing one, even when that structure is about to be created; two pages aiming at
  the same file, or at `index.md` / `log.md` under any spelling or folder, are refused.
- Links resolve relative to the page holding them; that is the only form alpi
  writes. The graph also reads `[[wikilinks]]`, CommonMark reference links and
  angle-bracketed or percent-encoded destinations, and ignores links inside code,
  whether fenced (including inside a blockquote or a list), indented or in a span. The no-orphans rule is alpi's own, not Markdown's, and
  `type` collides with Hugo's reserved layout key — the two usual reasons an
  imported vault fails `lint`.
- `knowledge(action="lint", path?)` validates required `index.md` / `log.md`,
  minimal YAML frontmatter, relative Markdown links, and orphan pages. A page that
  resolves outside the bundle (a symlink pointing away) is one finding on that
  page, not an aborted run.
- `knowledge(action="index", path?, force?)` indexes valid pages into separate
  `okf_*` tables with sqlite-vec embeddings plus SQLite FTS. Called without a
  `path` it also creates the required `index.md` / `log.md` and links any page
  nothing points at, so a page written with `write_file` still lints clean,
  unless the base is outside the profile's `tools.write_paths`: then it only
  builds the search index. Any
  explicit `path` is indexed read-only. Link destinations are percent-encoded and
  titles escaped, and the graph reads bare, angle-bracketed and encoded forms.
  Indexing skips pages whose text fingerprint is unchanged (touching or re-saving a page
  costs no embedding) and refreshes tags/type/date changes in place.
  Indexing another bundle is refused unless `force=true`, and the rebuild runs in
  one transaction, so a failure leaves the previous index searchable.
- Text, HTML, PDF, DOCX, EPUB, and images are supported for ingest. Scanned
  PDF/image OCR requires `ocr=true`. The synthesiser reads the first 12,000
  characters of a source; the ingest/maintain result carries
  `source_budget {available, used, truncated}`, so tell the user when
  `truncated` is true. A DOCX keeps its tables (one line per row, cells joined
  by ` | `) in document order.

## Session and workgroup recall

- `session_search` is lexical; `recall_sessions` is semantic. `index_sessions`
  indexes only local `sessions/*.json`, excludes the active session, and never
  injects recall automatically. `session_read` is the browse layer: once a
  session id or phrase is known it opens the surrounding turn window (paged via
  `start`) — no embedding, no LLM call.
- Deleting a session via host sessions deletion purges semantic recall rows;
  reindex orphan-sweeps removed sessions.
- `index_workgroups` indexes decrypted hub-owned transcripts, key-history aware;
  posts that cannot decrypt are skipped. Search is scoped to one workgroup.
- Removing a workgroup purges its workgroup-search rows; reindex orphan-sweeps
  removed workgroups.

## Skills and scripted tools

- Use `skill(action="view")` before editing an existing skill.
- Use `skill(action="add_file")` / `patch` / `set_meta`, not generic write
  tools, so validation and the security scanner run.
- `scripts/run.py` for a scripted skill runs with `sys.executable` from the
  host alpi process. Terminal `python3` resolves from PATH and may differ.
- Skill scripts run with `cwd=<skill_dir>` and receive env such as `ALPI_HOME`,
  `ALPI_SKILL_DIR`, `ALPI_SKILL_NAME`, `ALPI_VARIABLES` (what the app sent with
  the message); profile `.env` and active skill env keys
  are scoped through the runtime, not global process mutation.
- Skill secrets live in `<skill>/secrets/` or profile `.env`, never in
  `SKILL.md`, references, scripts, docs, or assets.

## Troubleshooting

- Tool is missing from schema: check `tools.deny`, skill/tool availability,
  missing bins/env/config, or `alpi doctor`.
- `unknown tool: X. Available tools: …`: the list is this turn's own schema (denies, tool lists and fences
  applied), so pick a name from it; a name missing there is not offered to this profile in this turn.
- `browser` missing on Linux: Chromium's system libraries are absent — `alpi
  doctor` names them, and the repair is `uvx --from playwright==<installed version>
  playwright install-deps chromium-headless-shell` (via `uvx`, because `uv tool install`
  puts no `playwright` on `PATH`). The tool is withheld rather than offered
  and failing at launch, so no browser download starts either. The Docker
  image installs those libraries at build time.
- `web_search` refuses with "budget for this turn is spent": the per-turn
  ceiling (`tools.web_search.max_per_turn`, default 25) was hit. Answer from
  what you have or read a known URL; do not loop.
- `web_search` fails with "no engine returned results": it already asked every
  engine not cooling down, once each (only the one due back first when all are),
  and the error names what each did (`timeout`, `rate-limited`, `error`,
  `cooling down`, `empty`). Timeouts and errors across engines mean this
  machine's IP is being limited, usually for minutes. Do not reformulate and
  search again; switch to `web_fetch` / `web_extract` on a known URL, `browser`,
  or say search is unavailable.
- `web_search` returns "no results" with every engine `empty`: broaden a narrow
  query once; for an ordinary query, read a known URL instead of repeating it.
- Model keeps using a denied tool: executor still refuses denied names even if a
  stale context mentions them.
- Search returns stale/no results: run the matching indexer
  (`knowledge(action="index")`, `index_sessions`, `index_workgroups`) and check
  embedder/root mismatch errors.
- Remote file preview missing: session attachment paths are best-effort; output
  attachment fetch is scoped to profile home/workspace/temp roots.
- Long tool loops: `tools.max_steps_per_turn` always bounds model iterations;
  the default is 100 for every provider and budget configuration.
- `[engine] The last N calls to <tool> with the same arguments failed with the
  same error`: change the arguments the error names or take another route; after
  five identical failures that call is refused for the rest of the turn (`<tool>
  is exhausted for this turn with these arguments`) while other arguments still
  run, and five more failures in a row of the tool refuse it whole.
- `[engine] The last N calls to <tool> failed with the same error although the
  arguments changed`: read what the error names before another variation; if
  it is not about the arguments (a missing token, a permission, a
  precondition), fix that or report the blocker.
- `<tool> did not finish within Ns`: the per-call deadline (`tools.call_timeout_s`)
  passed; the call may still have taken effect, so check before repeating it.
- `tool action denied for this profile: knowledge:ingest … allowed: search`:
  the profile denies that action in `tools.deny`; use an allowed one.
- `tool action denied for this profile: skill:create. tools.deny … denies
  write_file …` (or `… tools.write_paths or tools.read_paths … limits the folders`):
  this profile cannot author skills; do the job with the tools you have, and for
  a report or a PDF write it as your reply (the apps export it).
- `cannot write <path>: this profile writes only inside <folders>
  (tools.write_paths in config.yaml)`: write the file inside one of those
  folders, with the absolute path the error gives; never try another tool to
  reach the refused place.
- `cannot read <path>: this profile reads only inside <folders>
  (tools.read_paths in config.yaml)`: the file is out of this profile's reach
  on purpose; say so and never look for another way to it.

## Related topics

`architecture` (engine/host contracts) · `skills` (skill lifecycle) ·
`config` (denylist, sandbox, approvals) · `security` (guards/sandbox) ·
`alp` (peer/workgroup tool context)

## Targeted file edits

- `edit_file` requires one exact match. Write `old_string` and `new_string` with plain `\n`: a match crosses whatever line ending the file uses (`\r\n`, `\r` or `\n`) and the new text is written with the ending of the lines around it, so Windows and mixed files keep theirs; a blank line in `old_string` must be a blank line in the file. It validates supported formats, then replaces the file atomically and keeps its owner and permissions; if staging the new content fails (full disk, quota), the original stays intact and the error says why. The replaced file is a new file under the same name: a program that already had it open, or a container that mounts that single file, sees the edit only after reopening it. A file that cannot be replaced that way (other hard links, extended attributes or ACLs, a single-file container mount, a directory that takes no new files, an owner alpi cannot keep) is written in place instead. A directory, a binary file or a file alpi may not write is refused with the reason. It does not make a `.bak` file.

## Interactive browser

`browser` drives a headless Chromium whose session and cookies persist across turns. The session is this profile's own: other profiles on the same daemon have theirs, with separate tabs, cookies and downloads, and `close` or `logout` end only yours. Cookies are saved whenever they change, so a login survives a daemon restart (what a site keeps only in its local storage is saved on `close` and when the daemon stops normally); if the browser process died, the next action starts it again (sometimes after one action that fails saying so), with open pages gone and cookies kept; a saved session that cannot be loaded is set aside as `browser/state.json.unreadable` and the profile starts signed out; one saved before each profile had its own session is set aside as `browser/state.json.shared` and never loaded, because its sign-ins may belong to another profile, so after that update every profile signs in once more; `logout` deletes all three files and fails, naming the file, when one could not be deleted; the saved session file (`browser/state.json`) cannot be read or written with the file tools. Use `web_fetch` for static pages and `browser` when the page needs clicks, forms or JavaScript.

Every action returns the **view**: an accessibility tree in which each element that can be acted on carries a ref such as `[ref=e12]` or `[ref=f2e12]`. Pass that `ref` to `click`, `hover`, `type`, `select` or `upload` to act on exactly that element. A ref is valid only while it appears in the latest view; one that left the page is refused at once with the current view, and so is any target when a new tab became active after the view was taken. `role` + `name` (or `text` for click and hover) still work, but when several elements match, the call fails and clicks nothing: repeat with the ref it lists, or get it with `find`.

A page that fits 12,000 characters is shown whole. A longer one shows only what is on screen, under `view: screen 2 of 9`: `scroll` moves one screen (they overlap), and `find` searches the whole page, iframes included, returning up to 40 matches with refs and link URLs. Link URLs appear only in `find`. One very long line (a JSON document, a log) is cut; read that kind of page with `web_fetch`.

Other actions: `press` (keyboard key), `back`, `wait` (until a text appears, 15 s at most — for content a page renders on a timer; a navigation or request an action starts is already waited for), `tab` (switch to a tab by the number the view lists; a tab the page opens becomes active by itself), `screenshot`, `close`, `logout`.

What the page does on its own is reported above the view. A `confirm`, `prompt` or `alert` is dismissed unless the action carries `dialog: "accept"`. A download that follows a click or a key press (even seconds later: it is reported by the next action, so `wait` or `snapshot` to collect it) or a `navigate` to the file is saved to the workspace's `.browser-downloads/` and its path given; one above 50 MB, unfinished after 60 s, started by the page before any click or in another tab, or on a turn that may not call `write_file`, is not saved and the view says why. When a page an action started loading has not answered in 10 s the result says so and carries no view: use `wait` or `snapshot`. `upload` takes a `path` under the same rules as `read_file`.

## Interactive browser evidence

Use `browser(action="trace_start")` before navigating to a workflow's start. All following browser actions record network evidence in that same authenticated context. Finish with `browser(action="trace_stop", role="heading", name="<exact observed confirmation>")`; omit the confirmation selector to save a partial trace. The returned path is a workspace JSON report, not a raw HAR. It checkpoints after actions, caps requests/actions/bodies, removes cookies, headers, query values and form values (path segments made only of letters are kept, so do not put secrets in them), preserves selected financial/state fields, and correlates other JSON values through per-trace keyed references. Response bodies with unknown or excessive lengths are explicitly omitted. A complete result needs successful navigation/actions, no pending, failed or 4xx/5xx document/API requests, no trace truncation or write error, and a visible confirmation. It does not prove server-side validation. `close` saves any active trace as incomplete. Ordinary browser network and workspace restrictions remain in force.
