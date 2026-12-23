# design/ — agent instructions

The design kit is the visual reference for desktop and mobile, generated from the repository's own tokens, components and
screens. It is not a document: it shows what ships and what is proposed. The root `AGENTS.md` carries the code-time rules;
this file is the whole contract of the kit.

## Generator

- `python3 design/build.py` rewrites every `design/*.html`, `boards.css`, `favicon.svg` and the canvas artboards under
  `design/canvas/project/`, and writes `common/agentMarks.mjs` and `common/workgroupMark.mjs`, the mark data both clients import,
  from `design/src/marks_export.py`. It needs `node` on PATH to read the shared icons in `common/`. With `--out DIR` it writes
  only the kit into `DIR` and leaves `common/` alone.
- `design/src/` is the source, one module per family of boards: `build.py` (page shell and nav), `gen.py` (canvas index, mobile screens),
  `system_boards.py`, `desktop_boards.py`, `desktop_overlays.py`, `desktop_tray.py` (the tray popover and the tray icon views, the icons read from the shipped PNGs under `desktop/src-tauri/icons/tray/`), `conversation_boards.py`, `mobile_overlays.py`,
  `brand_boards.py` (the Brand tab), `appearance_parts.py` (the appearance picker of both clients with its line-up), `approval_parts.py` (the approval form live and paused, its inline card and the settings list, one place for every view that shows them), `panel_kit.py` (the drawing helpers of the profile window and phone panels, one place for the views and the proposals),
  `profile_panel_studies.py` (the Desktop and Mobile panel views, drawn from the shipped panels), `mobile_state_studies.py` (the empty, error and offline states of the phone), `onboarding_studies.py` and `first_run_parts.py` (the first-run views of both clients, the welcome, pairing, paired and first-profile screens), `mobile_attention_studies.py` (the drawings of the schedule job pages, the roster band, the chat menu, the settings jump and the fold's two-pane schedule and notifications, drawn from the mobile components), `proposals.py` (the Proposals page frame), `proposal_boards.py` (the proposal boards, each mobile row drawable in a fixed light and dark palette; a large board draws in its own module beside it and leaves with its board), `site_stage.py` (the two calm app moments the marketing site shows on its stage).
- The marks: `agent_marks.py` (the twelve profile shapes and Twin, alpi’s mark: outlines, eyes and their expressions, the eight states, sizes, palette and the macOS app icon tile), `volume_marks.py` (the same marks turned in 3D: one turn per state with the eyes’ parallax, a held angle at rest and a smaller one at row size, and the turn projected as fixed geometry for the app icon, menu bar and favicon), `workgroup_marks.py` (the soft honeycomb of a workgroup, its pipeline states and turns), `marks.py` (what the views call: a profile’s mark from its shape and state, Twin in the theme’s ink for the default profile and the busy wait, the honeycomb, the sample cast and `name_tone`) and `marks_export.py` (the two generated `common/` modules). Never edit a generated file by hand.
- `python3 design/stage.py` renders `site_stage.py` in light and dark with a headless Chromium (Brave or Chrome, or `CHROME`) into
  `site/assets/stage-{desktop,phone}-{light,dark}.png`; run it once per desktop or mobile release. The build never runs it.
- `design/drift.py` runs the build and exits 1 naming every file it had to regenerate; `scripts/validate.py` runs it as the
  `design` step. `scripts/` holds no design file.
- `design/README.md` is the human note; this file owns the contract.

## Tabs

- `Brand` (the identity as it ships), `System` (tokens and components of both clients), `Desktop`, `Mobile`, `Proposals`, in that order. The marketing site is not a tab: it is a web page you open in a browser, and a proposal for it is a board on Proposals with `client: site`.
- The Fold (the foldable-phone layout) is rendered inside Mobile, not on a tab of its own.
- A new interface adds its tab before Proposals.
- `Brand` describes the identity as it ships, one board per area, in `design/src/brand_boards.py`: Twin and its states, the wordmark and its
  lockups, the app icon, menu bar and favicon, the twelve shapes with the palette and the legacy-id map, the eyes and the eight states, the
  turn per state and the size scale, names in the UI with `nameTone`, the workgroups’ soft honeycomb, and the gate. Everything is drawn from
  the mark modules above, so the tab, the views and `common/agentMarks.mjs` cannot disagree. A new direction is first a board on Proposals;
  when it ships it is one change: the code, the views regenerated and its board deleted or rewritten as a description.
- **Brand gate, on every mark:** (1) one closed silhouette of tangent-continuous curves: no corners, nothing floating, no
  holes but the eyes cut out of the one-ink icon, menu-bar template and favicon; (2) one flat fill on the body: no outline, gradient, shadow or second colour but the eyes; (3) two eyes filled in the paper tone of the theme, white in light and black in dark, at 3:1 or more on the body
  (in light a pale accent's body is drawn deeper by `markTone` in `common/markTone.mjs`), inside the body in every pose
  of every state from 16 px; (4) equal area and a shared optical centre across the twelve, so no profile shouts in a row of 20 px;
  (5) upright at rest: a held angle is a turn in 3D, never a flat tilt, and the app icon is static and may show the held turn;
  (6) readable at 16 px: the silhouette and both eyes survive the menu bar and the smallest row; (7) every state has a still form,
  motion only from 20 px and never under reduce motion; (8) never a copy of a known character, mascot or logo, and nothing that reads
  as a hate symbol; (9) alpi is always neutral ink, cream in dark, never an accent, and a profile is always one of the 144 shape × accent
  pairs. `tests/test_design_kit.py` computes every rule it can from `common/agentMarks.mjs`; rule 8 is the reviewer’s.
- There is no Open work page: `docs/ROADMAP.md` already is the list of what is left.

## Proposals

The Proposals page holds purely visual ideas, only while they are proposals; it shows an empty state when there are none.
Each idea is one board, an entry of `PROPOSALS` in `design/src/proposal_boards.py`, with these fields:

- `id` — stable, never reused; the ROADMAP task takes the same ID.
- `client` — `desktop`, `mobile`, `site`, or `mobile · desktop` for a feature both clients share.
- `area` — the feature, screen or field it touches. A board is one functionality, shown on every client that has it.
- `title` — what the board proposes.
- `why` — the evidence and the recommendation.
- `mobile` and `desktop` — each a pair `(now, proposed)` of functions drawing what exists and the proposal with the kit's own classes; `proposed` is `None` when that client already does it right, and the board says so.
- `accept` — what proves it done.
- `h` — the board height in pixels.

## Lifecycle

One place per state:

- **Idea:** a board only, never a Proposed entry in the ROADMAP.
- **Approved:** the creator moves it into Queue as one `ui` entry with the same ID, whose accept is the board.
- **Shipped:** the board and the ROADMAP entry are deleted together, the changelog and the ARCHITECTURE section record it,
  and `design/` is regenerated.

Tasks with no visual component (behaviour, data, infrastructure) live only in the ROADMAP and get no board.

### Split rule

A task that mixes logic and a screen is split. The screen is board `UI-<TASKID>`; the logic stays under its own ID with the
line "the interface follows board UI-<TASKID>" in its accept. A board ID never equals a non-`ui` task ID.

## Views in sync

The views (System and every interface tab) show what ships; Proposals shows what is proposed. Any change to what desktop or
mobile shows or how it behaves updates every affected board in the same change, regenerated and rendered in light and dark.
Shipping a proposal is one change: the code, the views regenerated to show the new design, the board deleted, its `ui` line
deleted, and the changelog and ARCHITECTURE updated. A board left standing after its change shipped, or a view that still
draws the old look, fails the adversarial review before the commit.

## Favicon

Every page carries the project's icon: `design/favicon.svg` is a copy of `site/assets/alpi-favicon.svg` made by the
generator, and every page, including the canvas artboards, links it by a relative path, so the kit stays self-contained.

## Canvas mirror

`design/canvas/project/` holds one `<Page>-<Board>.dc.html` artboard per board plus `canvas.json`, the artboards behind the
shared claude.ai canvas. The pages in `design/` are the source and the canvas is the mirror; the same build refreshes both,
and a stale or orphaned artboard fails the tests.

## Tests

- `tests/test_design_kit.py` builds the kit into a temporary directory and fails until `design/` is regenerated. It enforces:
  every page carries the shipped tokens and the version banner; the nav is exactly Brand, System, Desktop, Mobile, Proposals and no
  Open work page exists; the Brand tab holds its nine boards in order, with Twin, the twelve shapes, every shipped accent and the legacy-id map; no page draws the retired fold polygons or the old mark, and every Twin in the views is in the theme’s ink; every mark passes the Brand gate; `common/agentMarks.mjs` and `common/workgroupMark.mjs` equal what `marks_export.py` writes; the committed files equal what the generator writes and the canvas holds the same artboards;
  every page and artboard links the favicon copy inside `design/`; boards follow the theme except the literal swatches;
  every ROADMAP task of type `ui` has a board with its ID, names the board in its accept, and a board without a task is a
  valid pending proposal carrying its parts; board IDs are unique and a split task names its `UI-<TASKID>` board; the
  parser counts raw markers against parsed ones; `design/AGENTS.md` exists and `scripts/` holds no design file.
- Design drift is `design/drift.py` (it also watches the two generated `common/` modules), covered by `tests/test_release_scripts.py` and the kit test, and `python3 scripts/validate.py` runs it
  with the kit test whenever a path under `design/`, `common/`, the client sources or the kit test changes.

## Particulars of alpi

- Colour, type, space and radius come from `common/tokens.mjs` and `desktop/src/styles/tokens.css`; the System page draws
  them and shows `desktop <version> · mobile <version>` read from the two `package.json` files.
- `design/` releases no product: a design-only commit does not bump a version, and rides with the first client commit when
  a task also changes a client.
- Boards are drawn in the light palette and the build rewrites those literals to the kit's tokens so the theme switch
  reaches them; only the swatches of `System-Tokens.dc.html` stay literal.
- Mobile boards show the phone's own grammar; a fold shows the same mobile components in two panes (list 280 pt and the page beside it from 760 pt of pane).
- `CLAUDE.md`, here and at the root, is a local pointer listed in `.gitignore` and never committed; tests read it only where it exists.
