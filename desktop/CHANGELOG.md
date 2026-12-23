# Desktop changelog

Release history for the Tauri desktop client. Tracked separately
from the alpi (CLI) [CHANGELOG.md](../CHANGELOG.md) — the two
products ship on their own cadence with their own version
schemes:

- alpi (CLI)  → ``vX.Y.Z`` (PyPI + GitHub release)
- desktop app → ``desktop-vX.Y.Z`` (GitHub release only)

The desktop app is a host-plane client of a local ``alpi``
daemon. Each release pins a minimum compatible alpi version.

## v0.10.46 — 2026-12-23 — pick a look beside your other profiles

- The appearance picker shows the shape and colour you are choosing in its place among the profiles of the connection, in sidebar order.
- One sentence names the profile it would be easy to mix up with, or the one whose look it repeats. You can still pick it.
- Needs alpi ≥ 0.20.16.

## v0.10.45 — 2026-12-23 — the same five settings sections as the phone

- A profile's settings are Overview, Abilities, Safety, Peers and Machine, in the same order on the phone. Search still finds ALP, MCP, Brain and Service.
- Skills, Memories, Tools and Schedule are rows in Abilities that open the profile window; Paused is now in Overview.
- The sandbox, its network and auto-read are switches that move at once and return if the daemon refuses.
- Needs alpi ≥ 0.20.16.

## v0.10.44 — 2026-12-23 — needs you means one thing

- Needs you, in orange, now always means someone waits for your answer: an approval, a question or a blocked workgroup.
- What broke and nobody waits for is under To fix, in red: failed jobs and workgroups, skills that do not load, full memory and error notifications.
- A failed job stays in Activity, the sidebar and the tray until it runs well or is paused, instead of leaving after a day.
- Needs alpi ≥ 0.20.16 to list every failed job beside the next runs.

## v0.10.43 — 2026-12-23 — an approval says what it allows, and a job's request waits

- An approval shows the command's folder and why alpi asks, and keeps Allow once apart from no longer asking for that kind of command in that profile.
- A scheduled job's request no longer opens over your work: it waits in Activity and the tray, and closing it or Decide later leaves it waiting.
- A profile's settings list what runs without asking, each with Ask again.
- Needs alpi ≥ 0.20.15 for that list and for Until alpi restarts.

## v0.10.42 — 2026-12-16 — an unchecked MCP server says so

- Adding an MCP server now tells you when the daemon could not reach the malware lookup: the server is added, and the toast says it went in without the check instead of a plain "added".
- On Windows the tray's Open Alpi item shows the shortcut that really opens the app (the Windows key with Shift+A). It used to show Ctrl+Shift+A, which did nothing.
- Pairing with a code for a connection that is past its end says the connection has ended, not that the link was already used.
- The unchecked-server message needs alpi v0.20.13 or newer; with an older daemon nothing changes.

## v0.10.41 — 2026-12-16 — shortcuts use your platform's key

- On macOS only ⌘ triggers app shortcuts. Ctrl+K, Ctrl+N, Ctrl+F and the rest edit text in the composer again instead of opening the palette, a new session or the search.
- On Windows and Linux shortcuts answer Ctrl, and every label, tooltip and the shortcuts sheet says Ctrl+K or Ctrl+Shift+N instead of showing ⌘.
- Sending with Ctrl+Enter and zooming with Ctrl and +, - or 0 keep working on every platform.
- Works with any alpi version the app already supports.

## v0.10.40 — 2026-12-16 — an ended connection says so

- When a connection is past its end, the banner, the connection pill and its tooltip say the connection ended and that an admin can give it a new end. Before, they said it was disabled and asked to have it enabled, which was not the cure.
- A connection an admin disabled keeps its wording.
- Needs alpi v0.20.10 or newer to tell the two apart; with an older daemon nothing changes.

## v0.10.39 — 2026-12-13 — GPT-6.3 Astra

- The model card shows GPT-6.3 Astra and the other newest models with their window, inputs and price.
- Needs alpi v0.20.11 for GPT-6.3 Astra in the curated list; older daemons keep offering GPT-6.2 Astra.

## v0.10.38 — 2026-12-12 — the composer lights in the agent's colour

- The composer's edge lights in the profile's colour: a light travels round it while a turn runs, it breathes while you dictate and it holds steady, in the warning colour, while the agent waits for you; with reduced motion it holds still.
- A paused profile's mark wakes up when you resume it, the outline filling in and the eyes opening, and a profile you just created is born the same way.
- In light mode, posts, marker cards and the usage chart tint with a lifted version of the profile's colour, so pale colours stay luminous instead of muddy.
- Activity when idle, an empty Notifications inbox and a profile's Schedules show the agent's mark in a calm pose instead of a blank.
- The workflow strip separates phases with the icon set's chevron, a finished phase no longer paints green, a waiting phase goes quiet and a blocked one gets a red ring, so no state depends on hue alone.
- Needs the same alpi as v0.10.37; nothing here needs a newer daemon.

## v0.10.37 — 2026-12-09 — a connection can end on a date

- New connection and Edit connection carry Access ends: never, or 1, 7, 30 or 90 days, each showing the date it lands on. Edit also keeps the current end or removes it with Never, for connections made before too.
- The Connections list says how long each connection lasts ("ends in 7 days", the last day in the warning tone) and dims an ended one, which reads "ended 2 Dec"; giving it a new end brings its devices back without pairing again.
- Needs alpi ≥ 0.20.10; with an older daemon the field is hidden.

## v0.10.36 — 2026-12-08 — turn tools and skills off from the app

- In a profile's Tools and Skills windows, an admin connection turns a tool or a skill off and back on with Disable and Enable in the header, the way Schedules pauses a job; an off row reads off, a tool a config pattern denies stays read-only and names the entry, and turning off something risky or a skill that jobs use asks first.
- The Tools window lists the Knowledge category in its place, and "Delete workgroup…" in the sidebar menu opens the delete confirmation; a workgroup this daemon only joined no longer offers it.
- An agent reply can no longer borrow the app's own styles or window controls through raw HTML, so text a page or an email slipped into a reply cannot cover the window with a link.
- After a dropped events connection the app catches up on everything the daemon still holds (500 events instead of 200), and when the daemon says even that missed something it reloads its lists, inbox, pending requests and the open chat once.
- Needs alpi ≥ 0.20.8 for the switches and ≥ 0.20 for the reload signal; with an older daemon the windows stay read-only and the catch-up behaves as before.

## v0.10.35 — 2026-12-04 — profile settings without Fallbacks

- The Fallbacks row is gone from a profile's settings: alpi no longer switches a turn to another model when the main one fails; it shows the error.
- Needs alpi ≥ 0.19.66 for the mic; everything else as before.

## v0.10.34 — 2026-12-04 — the recording stays in view while it turns into text

- After Stop, the wave you recorded stays where it was, dimmed, while a band of light sweeps across it; Send steps away and the spinner takes Stop's place. After five seconds a quiet line says how long the recording is, so a slow daemon never looks stuck.
- The transcript lands with its new words briefly highlighted and the caret after them, so you see exactly what was added.
- Needs alpi ≥ 0.19.66 for the mic.

## v0.10.33 — 2026-12-03 — dictate into the composer, and a model card beside the picker

- A mic beside Send records your voice and the daemon turns it into text in the field, ready to edit and never sent on its own. While it records, the pill shows Cancel, a level wave and Stop; Escape cancels and the last 30 seconds of the five-minute cap count down.
- The model picker drops its leading glyph, fits its width to the models, keeps Manage usage in the ChatGPT plan header, and opens a card beside the row you point at or arrow onto with its provider, model, context window, input modes and price.
- State changes move instead of cutting: icons morph (copy to check, send to stop), the selection glides between rows and tabs, re-sorted rows slide to their place, values cross over, and switching profile rolls the header. Everything is calmer than before and still under reduced motion.
- Needs alpi ≥ 0.19.66 for the mic (older daemons simply hide it); everything else needs ≥ 0.19.47.

## v0.10.32 — 2026-12-03 — toasts that say what happened, and an app that moves on springs

- Toasts are one system shared with the phone: a one-line title that says what happened, an optional hint, at most one action, a repeat counts up instead of stacking, and up to three pile in the corner and fan out on hover or keyboard focus. Screen readers hear each new one.
- A run fired from the schedule window says "<job> finished" with View when it ends, a failed job action names what failed, and a failed scheduled job replayed after a reconnect still raises the system notification.
- Everything you can press sinks while held and springs back; menus unfold from their control, and windows, menus, popovers and toasts rise and settle on one shared set of springs, with shadows that grow as they lift. Nothing moves under reduced motion.
- The approval dialog shows the asking profile's mark waiting in needs, turning done as the dialog leaves after an allow; the question dialog now names who asks, with its mark.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57, and mentions route from the start of the message only from 0.19.60.

## v0.10.31 — 2026-12-02 — About points at alpi-agent.com

- The About window names `alpi-agent.com`, and the package's homepage is `https://alpi-agent.com`.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57, and mentions route from the start of the message only from 0.19.60.

## v0.10.30 — 2026-12-02 — a streaming answer no longer redraws the app, and long sessions open at their end

- While an answer streams, only the conversation is drawn again: the sidebar, the composer and the command palette stay as they are. Reading a reply aloud redraws that reply, not every turn of the session.
- A long session opens with its last 60 turns and asks for earlier ones as you scroll up; searching the transcript loads the rest first and keeps your place as they arrive. The app keeps the eight sessions used last in memory, and frees the images of messages no longer on screen once they pass 48 MB.
- With a remote daemon active, changes to this computer's `~/.alpi` no longer reload its roster, and a local workgroup no longer marks a remote one of the same name as active.
- Peers are probed when you open the `@` list, not when a chat opens, so unreachable peers stop holding the slots a remote conversation needs to load. An image that cannot be read is asked for once, not on every update of the answer around it.
- When a daemon refuses the event stream the app waits longer between attempts (up to 10 s) instead of retrying every 2 s, and the memory and schedule windows reload once per burst of events.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57, and mentions route from the start of the message only from 0.19.60.

## v0.10.29 — 2026-12-02 — a peer's card only for a peer's own answer

- An answer is shown as a peer's card only when it is that peer's reply word for word: a message you sent with `@peer`, or a relay profile. When the profile consulted a peer and then wrote its own answer, the answer is the profile's, with the consultation in its work line.
- In a chat the peer list opens only when `@` starts the message, which is the only place where a mention sends the message to a peer; the attach tooltip says so. Workgroups keep mentions anywhere.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57, and mentions route from the start of the message only from 0.19.60.

## v0.10.28 — 2026-12-02 — long answers stream without slowing down

- A streaming answer redraws only the block still being written; finished paragraphs, lists and code blocks are drawn once and left alone. Before, the whole answer was re-parsed and rebuilt twenty times a second, which made typing stutter late in a long answer.
- Streaming text stays out of the markdown cache, so a long answer no longer pushes the open conversation's history out of it.
- A turn streaming on this computer no longer reloads the profile list every few seconds, and a reload that brings no change to a profile no longer redraws its row.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57.

## v0.10.27 — 2026-12-01 — a running turn keeps its trace when you come back to it

- Coming back to a chat whose turn is still running (after changing connection, or after the stream dropped) shows the turn exactly as if you had never left: its steps, its reasoning and the reply streaming in, instead of a "Still working…" line.
- The turn shows as working from the first instant, Stop works on it, and a dropped stream reopens where it left off.
- Needs alpi ≥ 0.19.47; the live trace needs ≥ 0.19.57 (an older daemon is polled about once a second, as before).

## v0.10.26 — 2026-12-01 — reasoning effort is one slider everywhere

- Settings set Reasoning, Fast reasoning and Deep reasoning with the same slider as the composer's model menu, in the profile's colour, instead of a dropdown: drag, click or use the arrow keys, and Use default clears it.
- Needs alpi ≥ 0.19.47; Extra high and Max need ≥ 0.19.56.

## v0.10.25 — 2026-12-01 — model settings on their own rows, and every panel on one edge

- Reasoning effort has its own row under Model, and each tier its own Fast reasoning and Deep reasoning row, instead of a second picker that wrapped under the model with no label; screen readers name each one ("Fast reasoning: Low") and the menus fit their shorter captions.
- The composer's model menu sets reasoning effort with a slider: the level's name above, one stop per level, the track filled in the profile's colour, Use default to clear it; drag, click or use the arrow keys.
- Settings keep a value and its action on one line (Home's Reveal, Public key's Copy) and stack Public route's Edit and Remove under the route; Fast, Deep and Vision say what they are for, Fallbacks drops the stray "none", and Network says it needs the sandbox instead of "n/a".
- Panels, menus and the command palette line their title, search, rows and footer up on one edge, and a panel or Notifications with nothing to list shows one empty state across the window instead of an empty list beside "Select a skill."; a session's profile and age sit on the right, context menus show shortcuts as keys, a tooltip no longer covers its open menu, the mouse leaves no focus ring, and the default profile reads "alpi".
- Needs alpi ≥ 0.19.47; Extra high and Max need ≥ 0.19.56.

## v0.10.24 — 2026-12-01 — Extra high and Max reasoning effort

- The effort pickers (the profile's model, the Fast and Deep tiers, and the composer's model menu) list the levels the daemon accepts, Extra high and Max included; Max is captioned "deepest; slow and costly".
- The composer's model menu shows its effort row and the chip shows the effort: they read the profile's detail, which the roster summary never carried, so they did not appear before.
- A profile set to a level the old list lacked shows that level by name instead of "Default".
- With a daemon older than 0.19.56 the pickers keep Default, Low, Medium and High, so a pick never reaches a daemon that would drop it.
- Needs alpi ≥ 0.19.47; Extra high and Max need ≥ 0.19.56.

## v0.10.23 — 2026-12-01 — an unset model reads "Profile model"

- Fast, Deep and Vision model show "Profile model" in their picker when they follow the profile's model, instead of an empty picker with a note beside it.
- The picker's first option is "Profile model", with the model it resolves to; choosing it is how you go back, so the Clear button is gone.
- Needs alpi ≥ 0.19.47.

## v0.10.22 — 2026-11-27 — ChatGPT plan: confirmation and usage where you pick the model

- The first time a sign-in turns plan use on, "You're using your ChatGPT plan" stays on screen until you dismiss it, with Manage usage beside it. Later sign-ins only name the account.
- The model picker shows "Using ChatGPT plan · Manage usage" under its list while the chosen model runs on the plan.
- Closing New profile ends the ChatGPT sign-in it started, or keeps it from starting: the profile is created and you sign in from its Providers. Before, the app could jump to Settings minutes later with a failure message. A profile that finishes being created after you reopened the dialog no longer closes it.
- Needs alpi ≥ 0.19.47.

## v0.10.21 — 2026-11-27 — sign in with ChatGPT, and Groq in Providers

- Providers and New profile offer **ChatGPT plan** next to OpenAI: Continue with ChatGPT opens your browser, and the profile then runs on your ChatGPT plan instead of an API key. It works with a daemon on this machine or on another one, and the wait can be cancelled. Once signed in, the form shows the account, Manage usage and Sign out.
- Providers offers Groq: add its key from the app, and its models appear in the model picker. Before, the key could only be set from the console.
- Labels in dialogs and settings read the same way everywhere, in sentence case ("Name", "Saved recipes", "TCP port"); they used to mix capitals and lower case.
- The model picker offers GPT-6.1 Terra and groups plan models under "ChatGPT plan"; on a plan profile, Budget says that plan turns are not counted.
- Needs alpi ≥ 0.19.47.

## v0.10.20 — 2026-11-26 — the Active filter says what it holds

- The Workgroups filter that lists what is working together with what needs you is now called Active. It was called Working, the same word as the group of workgroups that are actually working, so its count read as if all of them were.
- Needs alpi ≥ 0.19.23.

## v0.10.19 — 2026-11-25 — workgroups by state, connections across the pane

- Workgroups has no details popover behind its title anymore. Each filter carries its own count (All, Working, Queued, Paused), and a filter with nothing in it is dimmed. The "N of M" counter is gone.
- In All, workgroups are listed under Needs you, Working, Queued, Idle and Paused, each with its count. An idle row shows its last note instead of repeating "Idle".
- A queued or working status is shown whole: "Queued · #12" and "Working · build · @pixel" no longer get cut at the pixel. The note beside it gives way first, and a status longer than its column ends in an ellipsis with the full text on hover.
- The Workgroups and Connections headers run across the whole pane like every other page, and the table sits in a centred column below them.
- Connections names each column once, so rows are shorter. The toolbar reads how many connections are paired and connected, the table ends in a total of sessions and 14-day spend, and the title has no details popover.
- Needs alpi ≥ 0.19.23.

## v0.10.18 — 2026-11-25 — unread, said once

- A workgroup no longer turns bold in the sidebar when something is posted in it. With many workgroups working on their own, every row was bold; their order and the time beside each already say which moved last. A pinned workgroup is no longer announced as unread either.
- A profile with a reply you have not opened keeps its name in bold; the time beside it stays at its normal weight.
- Needs alpi ≥ 0.19.23.

## v0.10.17 — 2026-11-25 — numbers under their headings

- In the Workgroups list the member count sits under its heading again: right-aligned and at the small size of the columns beside it. Since 0.10.0 it stood at the left of its column, in large text. The spend returns to the same soft ink.
- The "N of M" count beside the search field of Workgroups and of Connections, and the When column of the Connections audit log, are back at their small size; the When column is soft again.
- In Notifications the connection name and the time of each row are back at the small size of the name beside them.
- When each device of a connection was last seen, and the turn count of each session in the Sessions menu, are small and soft; since 0.10.0 they stood as large as the name beside them.
- Needs alpi ≥ 0.19.23.

## v0.10.16 — 2026-11-19 — Settings from the menu, and the ALP port where it applies

- Choosing Settings… or ⌘, while the window is hidden or minimized brings it back on Settings, even if it was left there; it closes Settings only when the window is already in front.
- The ALP port field shows only for this computer's daemon: a remote daemon refuses it, and its availability check could only test this machine.
- Needs alpi ≥ 0.19.23 to set a tier on a profile whose tier was written by hand as a single model name.

## v0.10.15 — 2026-11-19 — a steadier first-run hint test

- No visible change: the check that a first message reached the daemon no longer outlives the window that sent it.
- Needs alpi ≥ 0.19.20.

## v0.10.14 — 2026-11-19 — the admin role says what it grants

- Granting admin when pairing, or choosing Admin for a connection, now says that it has full control of the computer alpi runs on (it can add MCP servers and approve commands), so admin is kept for your own devices.
- Needs alpi ≥ 0.19.20 to be asked for the password when an email account's servers change.

## v0.10.13 — 2026-11-19 — details as wide as they need

- The details popovers under a profile or workgroup name open only as wide as their content, instead of always wide; a very long model name or workgroup status stops at a cap and ends with an ellipsis.
- Needs alpi ≥ 0.19.18.

## v0.10.12 — 2026-11-19 — clearer details and a quieter working line

- A sentence alpi writes before using a tool, such as "Sweeping Bitbucket now", shows as the current step of the work line instead of looking like the answer; once the tool starts it stays among the steps, and only the last message is the reply.
- The profile details under the name are wider, every label stays on one line, and a Provider row (OpenRouter, Anthropic, OpenAI…) replaces the raw model id.
- Needs alpi ≥ 0.19.18 for the working-line change; with an older daemon the sentence still shows as before.

## v0.10.11 — 2026-11-19 — unsaved settings and the keyboard

- Pairing another computer, or forgetting the connection in use, from the connection switcher while Settings has unsaved changes now asks you to save or discard them first, as a plain connection switch already did. The changes used to be lost without a word. The pairing link you typed stays in the field.
- Closing the command palette, a menu, a dropdown or a popover gives the keyboard back to where it was when you opened it from the keyboard, such as the message box after ⌘K. Since 0.10.1 focus was dropped while the closing animation ran, so typing went nowhere until a click.
- Needs alpi ≥ 0.19.0: earlier daemons do not send the profile marks, so every profile draws the same.

## v0.10.10 — 2026-11-18 — the role follows the connection

- Switching between connections where you hold different roles updates what you may do at once. The app kept the previous connection's role for a while, so it showed admin controls on a member connection (or hid them on an admin one) and asked the daemon for things it refused.
- On a member connection, the peers a profile knows can be picked with @ in the composer. They were all shown as pending and could not be chosen.
- The app no longer asks a member's daemon whether each peer is reachable when a chat opens. Only an admin may ask that, so the daemon refused it and logged a warning each time.
- Needs alpi ≥ 0.17.0.

## v0.10.9 — 2026-11-17 — who reaches what

- Connections lead each row with the profiles it can reach, as their marks and names in their own colours (the first three, then +N), or All profiles.
- Connections and its audit log sit in one centred column with their header.
- A working workgroup lights its honeycomb in the colour of the profile doing the current phase.
- The workgroups list uses the same compact header as every other page; its counts sit behind the title.
- Needs alpi ≥ 0.17.0.

## v0.10.8 — 2026-11-17 — a blank chat that introduces the profile

- A new chat shows the profile's bio under "Start a new thread", up to three lines, with the whole text on hover.
- A Continue button reopens the profile's latest chat, titled by its first message (or the name you gave it) and how long ago it was.
- Each appears only when the profile has one.
- Needs alpi ≥ 0.17.0.

## v0.10.7 — 2026-11-16 — eyes on the pointer

- The profile on a new chat turns to the mouse again: while it follows the pointer it faces front and drops its own turn, so only the pointer turns it.
- Moving the mouse wins over a focused composer; the profile looks back down at the composer on the next keystroke or once the mouse rests.
- Needs alpi ≥ 0.17.0.

## v0.10.6 — 2026-11-16 — fallbacks on the edge

- The Fallbacks row in a profile's settings ends on the same right edge as every other row: each model and its reorder buttons on one line, Add on the last.
- What fallbacks do is written under the label, and an empty list reads "none" beside Add instead of on a line of its own.
- A model picker that ends a settings row stays on that edge instead of sticking out past it, and its list opens leftwards from the picker so none of it is cut off.
- Needs alpi ≥ 0.17.0.

## v0.10.5 — 2026-11-16 — nothing lost on the way out

- Settings never drops an unsaved bio or briefing: every way out (⌘,, the menu, the tray, Back to chat, ⌘1–9, a connection switch) asks you to save or discard first, and the menu's Settings… also closes Settings.
- ⌘1–9 jump to the roster rows again.
- A workgroup deleted elsewhere while open returns you to the workgroups list with a notice instead of a blank page.
- An opened work line stays open when the answer lands.
- The app icon's mark reaches both sides of its tile.
- Needs alpi ≥ 0.17.0.

## v0.10.4 — 2026-11-16 — one line of work

- A turn's thinking and tool calls are one line above the answer: the profile's mark, "Working" with what it is doing now and a clock, then "Worked for 34s · 6 steps" with any failures.
- The line opens into every step in order, each still opening to its details.
- The mark on that line is the row size, so it moves while the turn works.
- Needs alpi ≥ 0.17.0.

## v0.10.3 — 2026-11-16 — settings rows on one edge

- Every settings row ends on the same right edge: chips, text and button labels line up, instead of buttons stopping short.
- A row with two lines (Logs with its delete action) keeps both lines right-aligned with the label on the first line.
- Delete profile is a small button on that edge, with what it does written under the label.
- Row labels are sentence case.
- Needs alpi ≥ 0.17.0.

## v0.10.2 — 2026-11-16 — windows that move

- Every window that opens over the app (search, Activity, notifications, shortcuts, sessions, image preview) rises in and sinks out, like dialogs and menus.
- The profile and workgroup pages open the same details popover as the chat header, with labelled Model, Context and Cost today rows; today's cost reads $0.00 until something is spent.
- The "Settings" and "Connections" label beside the name is regular weight at the name's size, so it no longer clashes with the page headings.
- Needs alpi ≥ 0.17.0.

## v0.10.1 — 2026-11-16 — surfaces that move

- Dialogs, menus, popovers, dropdowns and toasts rise a few pixels as they open and settle as they close; menus used to vanish in one frame.
- The app icon fills its tile edge to edge instead of showing a white margin around the mark.
- Nothing moves under reduced motion.
- Needs alpi ≥ 0.17.0.

## v0.10.0 — 2026-11-15 — a new identity

- Profiles are twelve shapes with eyes in one palette, workgroups are neutral, and banners are flat.
- Surfaces, buttons, chips, panel rows and charts follow the new flat design system, in light and dark.
- Needs alpi ≥ 0.17.0.

## v0.9.23 — 2026-11-12 — one chip rule

- State pills (a peer online, auto-read on) are drawn by the same chip as every other state, with its dot; the count badge is mono semibold at the shared badge size.
- Needs alpi ≥ 0.17.0.

## v0.9.22 — 2026-11-12 — meters you can read

- Budget and context meters, and the workgroup budget bar, draw on a visible track, as on the phone; a nearly full budget no longer reads as a bar on almost nothing. A meter given no colour fills with the accent.
- Needs alpi ≥ 0.17.0.

## v0.9.21 — 2026-11-12 — the footer holds destinations only

- The sidebar footer drops its theme button and keeps Settings, notifications, Activity and the version. The theme stays in the default profile's settings and in the palette's Switch theme.
- Needs alpi ≥ 0.17.0.

## v0.9.20 — 2026-11-11 — shared copy for missing screens

- The shared empty-state copy gains the phone's "not found", "not paired yet" and "from another connection" messages; nothing the desktop app shows changes in this release.
- Needs alpi ≥ 0.17.0.

## v0.9.19 — 2026-11-11 — shortcuts stay quiet behind a dialog

- While a dialog is open (Notifications, Create profile, Manage sessions, Tools, Skills, Memory, Schedule, a confirmation), app shortcuts such as ⌘N, ⌘,, ⌘1–9 or ⌘F, and Settings… from the app menu, no longer act on the window behind it; ⌘K and ⌘/ still open the palette and the shortcuts sheet.
- Escape closes the dialog; the shortcut that opened it (⌘O for Notifications, ⌘⇧T/S/M/E for the profile browsers) no longer closes or switches it.
- Over the palette, Activity and the shortcuts sheet, shortcuts keep working as before.
- Needs alpi ≥ 0.17.0.

## v0.9.18 — 2026-11-11 — switching daemons always reaches the event stream

- After you switch the active connection, the live event stream and the focus handling follow the new daemon at once, even when a poll was reading the connection list at the moment it was saved; before, they could stay on the previous daemon until the next change.
- Needs alpi ≥ 0.17.0.

## v0.9.17 — 2026-11-07 — the transcript stays where you scrolled

- While a reply streams, scrolling up to read or copy earlier messages now holds: the transcript follows the stream only while you are at the bottom, and sending a message is what brings you back to it.
- Opening a session or starting a new one no longer leaves the transcript glued to the bottom for the rest of the conversation.
- Needs alpi ≥ 0.17.0.

## v0.9.16 — 2026-11-07 — a member chats on the profile's model

- On a member connection the composer shows no model or reasoning-effort picker; the turn runs on the model the admin set, as the header shows. An admin keeps the picker, and a demotion drops an override already picked.
- Needs alpi ≥ 0.17.0; alpi ≥ 0.17.53 enforces it on the daemon too.

## v0.9.15 — 2026-11-06 — buttons and fields look and behave the same on both apps

- Filled buttons (primary, secondary, danger) now use the semibold label, as on the phone, and a danger-ghost button gives press feedback.
- A button that is working keeps its label at full strength beside the spinner instead of fading.
- A field can show a helper or an error line under it, linked to the field for screen readers (ready for the forms that need it).
- Needs alpi ≥ 0.17.0.

## v0.9.14 — 2026-11-06 — links in a notification open in the browser

- A markdown link or a bare URL in a notification body is a link that opens in the system browser; a job that reports listings, tickets or documents can hand you something to open. A URL inside code stays code.
- Every external link in the app, chat replies included, opens in the system browser instead of navigating the window. Needs alpi ≥ 0.17.51 for markdown links in notifications (older daemons keep only the bare URL).

## v0.9.13 — 2026-11-02 — an exported PDF has a header and a page number on every page

- Every page of an exported PDF opens with a header (the alpi mark, the profile, the server and the title) and closes with a footer (the profile, the date and page n / m); they replace the meta line above the title and the single footer at the end.
- A line of text, chart, list item, table row or code line is never cut across two pages; a table that runs on repeats its header row and keeps its column widths, a paragraph, quote or code block longer than a page continues line by line, and long words wrap instead of being clipped.
- Pages are laid out for the smaller of A4 and Letter inside the usual margins, so they fit whichever paper the print sheet picks; on A4 the bottom margin is a little wider.
- Why: a loose page 2 did not say whose report it was and nothing numbered the pages, and the macOS print engine repeats neither a table header nor a fixed element, so the app lays out the pages itself.
- Requires alpi 0.17.28.

## v0.9.12 — 2026-11-02 — fallback models are set and ordered from the app

- A profile's Overview has a Fallbacks row under the vision model: the ordered list of models tried when the main model's provider fails, or none.
- Add picks from the same model list as the main model, leaving out the main model and the ones already listed; each entry moves up, down or out in one click.
- A change the daemon refuses shows as an error toast and the list stays as it was.
- Why: only `alpi setup` could set fallbacks, so a profile on one provider had no cover for an outage unless its owner knew to open the console.
- Requires alpi 0.17.46; an older daemon, or a member connection, hides the row.

## v0.9.11 — 2026-11-02 — a new workgroup sets its wait and spend cap

- New workgroup has Waits for members (2 to 60 min, 10 min by default) and Spend cap (No cap, or $1 to $100 for the workgroup's whole life), each sent to the daemon only when you change it.
- A workgroup's settings show how long its hub waits for members before a round goes on, when the daemon reports it.
- Why: the daemon and the console already took both, but every workgroup made from the app started with the default wait and no cap.
- Requires alpi 0.17.28.

## v0.9.10 — 2026-11-02 — a loaded list no longer flashes back to its loading placeholder

- When a list in Settings (email accounts, paired devices and the other cells that draw a loading placeholder) finishes loading right as its placeholder was due, it stays on the loaded rows instead of swapping them for the placeholder for 0.4 s, which also closed a popover opened in that moment.
- Why: on a slow machine the data and the placeholder's 150 ms timer landed together, and the timer won.
- Requires alpi 0.17.28.

## v0.9.9 — 2026-10-29 — the app stays on the connection you chose

- Coming back to the window after a banner from another connection (a workgroup finishing on the host, a question on another daemon) no longer switches the app to that connection or opens its view or notification.
- A banner from the open connection still opens what it announced when you come back within 20 seconds; banners from other connections are reached from the sidebar, the menu bar or Notifications.
- Why: the notification plugin reports no click, so returning to the window looked like clicking the latest banner, and a busy workgroup on another connection pulled the app away mid-task.
- Requires alpi 0.17.28.

## v0.9.8 — 2026-10-27 — the menu bar reads every connection

- Needs you, failing jobs and running turns in the menu bar popover now cover every connected daemon, not only the active one; each row names its connection and a click opens it there.
- The icon, the heading and the counts follow the sum, so a question waiting on another daemon lights the ring.
- Other connections refresh as they change instead of waiting for a timer.
- Coming up now sits beside running, needs you and failing jobs, under labelled sections and within five rows, so a busy menu bar still shows the next jobs.
- Headings read as a sentence: `Reviewer is working`, `Abby needs you`, `3 jobs are failing`, with the rest in the subtitle.
- Requires alpi 0.17.28.

## v0.9.7 — 2026-10-27 — headers back on the left edge

- The chat and workgroup headers, and the banners under them, sit on the pane's left edge again, in line with the pipeline bar.
- Settings, Connections and the workgroup list start at that edge and stop at a maximum width; the brief and identity fields fill the settings column.
- The task button in a workgroup header is wide enough for its phase and count again.
- The menu bar's Coming up rows show each agent's own fold and colour, also for other connections.
- Requires alpi 0.17.28.

## v0.9.6 — 2026-10-27 — running turns in the menu bar

- The menu bar popover lists each running turn as a row with the agent's fold, the prompt on one line and how long it has run; a click opens it.
- The heading says "Working now" instead of repeating the prompt, and the heading never wraps over several lines.
- The quiet popover lists the next three scheduled jobs of every connected daemon, each with its agent's fold and the connection it comes from; a click opens that schedule.
  Requires alpi 0.17.28.

## v0.9.5 — 2026-10-27 — white inputs

- Every input, the composer included, now rests on the raised surface (white in light) with a hairline edge instead of a grey well.
- Focus keeps the fill and only darkens the edge, so typing no longer turns the box into a dark slab.
- Grey now means disabled: a paused composer and disabled fields and pickers turn grey with no edge.
  Requires alpi 0.17.28.

## v0.9.4 — 2026-10-27 — Activity reads by day

- Upcoming runs are grouped under Today, Tomorrow and then the weekday, each on one line with the time first and the profile at the right.
- The first ten runs show and Show more reveals the rest, so a busy fleet no longer fills the panel.
- A filter chip appears only while it has something in it, and the whole row goes away when everything is one kind.
- When nothing needs you, one line says so and names the next run.
  Requires alpi 0.17.28.

## v0.9.3 — 2026-10-27 — a menu bar popover and a crisp icon

- A left click on the menu bar icon opens a popover that triages: what needs you with Review, failing jobs, running turns, the next scheduled job, an update ready, and Open alpi, notifications, Settings and Quit; it follows the app theme and a right click keeps the native menu. It never calls the daemon, and members see no scheduled jobs.
- The icon has four pixel-exact states drawn per size and display scale: needs you (ring), offline (slash), unread or update (dot) and quiet, and its tooltip names the state.
- The first-run card is now one quiet line under the composer and chats open with the composer focused; the line goes away with your first message.
- Clicking alpi's Dock icon after closing its window shows it again, as macOS apps do.
  Requires alpi 0.17.28.


## v0.9.2 — 2026-10-27 — a console welcome for the first run

- The first-run welcome is a left-aligned console screen with one primary action per state: Install and start alpi, Start alpi or Retry, with Check again and Connect to another computer as quiet actions after it. A failed start shows its log capped at 12 lines, scrolled to the end, and reachable by keyboard.
- Connecting to another computer is one clear form: an `alpi://` link field with a label, where to get the link as two rows, each pairing step named while it runs, a single failure line and Back.
- The window has no sidebar only on a true first run, when alpi has never answered on this computer and at most one connection is saved; after that the same welcome sits beside the sidebar, and a later outage never replaces the whole window.
- While that first-run window shows, the shortcuts for Settings, Notifications and Activity are off, and starting alpi no longer flashes the offline banner before it answers.
  Requires alpi 0.17.28.

## v0.9.1 — 2026-10-27 — the exported PDF footer actually prints

- A message or report exported to PDF now shows the alpi footer (mark, profile, server, date): it never printed on macOS or Linux, because the system print engine there silently drops a repeating table footer.
- The footer prints once, at the end of the document, instead of repeating on every page.
- An untitled export is now named `alpi-<profile>-<fingerprint>-<day>` instead of just `<profile>-<day>`, so two untitled messages from the same profile on the same day no longer share a file name.
  Requires alpi 0.17.28; `last ok` needs 0.17.39, and older daemons simply omit it.

## v0.9.0 — 2026-10-27 — a new icon, an Activity that triages, one grid

- Activity opens on counts and filters (All, Needs you, Failing, Running, Upcoming): failing jobs group per profile with the first group open, red marks only the failed time, `last ok` shows when the daemon sends it, and Open and Retry appear on the row; admins get Retry all, with a confirmation.
- The app icon and the large alpaca wear three paper tones with a bigger mark, and the dock, tray and small icons are drawn heavier so they stay legible.
- The sidebar footer is one tight row with symmetric insets: Settings as an icon, a bell with a plain dot when unread (the count stays in its label), Activity with a plain dot, a theme button cycling System, Light and Dark, and the version; the selected and hovered row share one shape, the connection pill shows only the host when online, and the default profile's settings carry the same System, Light and Dark control.
- Floating surfaces lose the double outline, cards, fields and the dark elevated surface sit on a visible tone ladder, and banners, empty states, dialogs, first run, tool steps and the approval card share one grammar with one focus ring and one motion curve.
- Spacing, control heights, type sizes and icons follow one scale each, status dots (all 8 px), toasts, the send button, banner actions, menu rows (exactly 32 px), section labels, the empty state and the roster alpaca (exactly 20 px) land on whole pixels, settings rows, tables, the chat header and the stream share one left edge, and a paused profile asks you to resume in one place, the banner, not again in the composer.
  Requires alpi 0.17.28; `last ok` needs 0.17.39, and older daemons simply omit it.


## v0.8.21 — 2026-10-26 — clearer surfaces, one menu, errors that wait for you

- Floating surfaces (modals, menus, popovers, toasts) get a clear 1 px edge, and loading states draw the shape of what is coming instead of a grey slab.
- Every menu shares one set of rows with a check on the current choice; dropdowns, the header menu and context menus read the same and announce their roles.
- Error toasts wrap to two lines, can be dismissed and offer Retry, and an error you can retry stays until you dismiss it; copying confirms on the button itself.
- The composer shows the effort next to a capped model name and picks it in the same popover; a paused profile says why and offers Resume; offline is said once, by the banner.
- Workgroup message actions appear on keyboard focus, the selected row has an accent bar, unchecked boxes and invalid fields are easier to see, and the palette and panels announce themselves as dialogs.
  Requires alpi 0.17.28.


## v0.8.20 — 2026-10-25 — failed tool calls stay closed

- A tool call that fails no longer opens itself or its group: the group still shows `N failed` and you open the call to read the error.
  Requires alpi 0.17.28.


## v0.8.19 — 2026-10-23 — read-aloud works again, dependency security updates

- Read-aloud works again: Microsoft's speech service now rejects the old request token, and the app sends the new one. It also connects through the same current TLS stack as the rest of the app.
- Rendered messages are sanitized with DOMPurify 3.4.17, closing the advisories against 3.4.1.
- Tauri moves to 2.11.1, rustls to 0.23.46 and tar to 0.4.46.
- rustls-webpki moves to 0.103.15 and webpki-roots to 1.0.9; their fixes for distrusted intermediates (0.103.16, 1.0.10) wait out the seven-day cooldown.
- Build and test tooling moves to patched releases: Vite 7.3.7, Vitest 4.1.12, PostCSS, nanoid and undici.
  Requires alpi 0.17.28.

## v0.8.18 — 2026-10-23 — export any message to a PDF

- Notifications, assistant replies and workgroup posts can be exported to a PDF, charts and tables included: the print sheet opens with only that message on a light page.
- Every page carries a footer naming alpi, the profile that wrote the message, the server it came from and the date.
- Replies and posts get a Download button with Download .md and Export PDF…; notifications gain Export PDF… beside Download .md.
- Downloaded Markdown now names the server too.
  Requires alpi 0.17.28.

## v0.8.17 — 2026-10-23 — unused boot splash removed

- Nothing changes on screen: unused startup code was removed, and startup keeps showing the connection banner.
  Requires alpi 0.17.28; console-started jobs appear with alpi 0.17.31.

## v0.8.16 — 2026-10-20 — scheduled jobs stay visibly running

- Schedule shows a running job in its list and detail, with elapsed time and Run now disabled until it finishes.
- Reopening a job restores its running state, and Activity opens the exact job instead of an empty chat.
- A requested run stays visible while its activity arrives; completion or failure restores the controls.
  Requires alpi 0.17.28; console-started jobs appear with alpi 0.17.31.

## v0.8.15 — 2026-10-17 — reliable workgroup synchronization

- Failed refreshes preserve the latest displayed workgroups and show an out-of-date warning with Retry.
- Automatic recovery continues after repeated failures, and visible online windows reconcile every minute.
- Pipeline task events refresh status and spend; older responses cannot overwrite newer data.
- Profiles and workgroups refresh independently, with more time for busy daemons to answer.
  Requires alpi 0.17.28.

## v0.8.14 — 2026-10-17 — install alpi from Desktop

- The welcome can install alpi, uv and Python, then start the local daemon without a terminal.
- Installation shows progress and offers Retry after a failed download or install.
  Requires alpi 0.17.5.

## v0.8.13 — 2026-10-16 — a cold start with no daemon stops redrawing

- **The welcome panel holds still when this computer has no daemon.** Each background re-check used to flip the connection through "probing", which closed the panel and opened it again every few seconds.
- **A connection that is offline is re-checked without changing its status,** so nothing redraws and the repeated disconnect notices stop. Switching to a connection still shows "probing" while it is checked.

  Requires alpi 0.17.5.

## v0.8.12 — 2026-10-13 — charts in chats, notifications and workgroups

- **Charts drawn by your agents appear in the chat, the notification reader and workgroup posts**, in the profile's colour, following light and dark, with a comparison line dashed.
- **Bars lie down by themselves** when labels are long, and every chart has a spoken description for the screen reader.

  Requires alpi 0.17.18 for agents to draw them; older daemons' messages are unchanged.

## v0.8.11 — 2026-10-11 — a notification reads as a title, a summary and the detail

- **The macOS banner shows who sent it and the title, then the summary,** instead of raw markdown; warnings and failures open with Warning or Failed.
- **The list shows the title over a two-line summary that keeps hyphens, underscores and dates,** a clock on every row of a day group, and the same level chip as the reader.
- **The reader opens with the title, the summary and the detail.** A long bold line is a bold paragraph instead of colliding capitals, and headings sit a step above the text.
- **The reader's top bar reads @handle · connection · time and holds Reply, Mark unread and the menu,** which now has Open chat and Open job.
- **The header drops the unread count the Unread filter already shows, and the key hints fit on one line;** press ? for the rest.

  Requires alpi 0.17.5; the banner shows the summary from alpi 0.17.17.

## v0.8.10 — 2026-10-10 — the Workgroups and Connections headers in crease type

- **The Workgroups and Connections headers are set in crease type** like the profile, the workgroup and the chat headers, instead of plain bold text.

  Requires alpi 0.17.5.

## v0.8.9 — 2026-10-09 — what you type and what waits on you survive a bad moment

- **A message that is not sent comes back to the box.** Sending while a turn runs, a failed upload or a refused send no longer clears what you typed, in a chat or a workgroup; anything typed meanwhile stays under it.
- **Approvals and questions raised while the connection was down show up when it returns,** and one another device answered meanwhile disappears instead of staying as a blocking dialog.
- **A settings edit goes to the daemon you made it on,** even if you switch connection within the second it waits to save, and a profile is deleted on the connection you chose.
- **A chat cut off by a daemon restart says so** instead of ending as if it were finished, and a connections file that cannot be read is set aside rather than overwritten.
- **A notification opens what it announces.** Coming back to the app within seconds of a banner opens its chat, workgroup, approval, question or failed schedule on the daemon that raised it; one raised while you were looking at the app never moves you. Also: Enter that confirms an input-method composition no longer sends half an answer, a late answer no longer paints the wrong session, and opening a chat from a notification asks before discarding unsaved settings.

  Requires alpi 0.17.5.

## v0.8.8 — 2026-10-08 — a job's description shows two lines

- **The schedules list shows two lines of each job's description**, like the skills list, instead of cutting it after one. The full text is still under About in the job's page.
- **A job row reads like a skill row:** the state dot, the title and the next-run word stay on the first line, with the description below them at the row's full width.
- **A long unbroken word in a job or skill description wraps** inside the two lines instead of being cut at the edge without an ellipsis.

  Requires alpi 0.17.5.

## v0.8.7 — 2026-10-08 — a run of deletes is one Undo

- **Deleting several notifications in a row raises one toast, not one per row.** The first names the row as before; the next ones turn it into “Deleted N notifications”, with a single Undo that brings every pending row back.
- **The undo window belongs to the whole batch.** Each delete restarts the same 5 s window, so the rows go to the daemon together and holding the pointer over the toast holds the deletes too: an Undo you can still see always finds its rows.
- **The toast stack stops at three.** A fourth toast retires the oldest instead of covering the inbox and the composer.
- **A delete the daemon refuses brings the row back** with “Delete failed”, instead of leaving it hidden until you reopen the inbox.
- **A message raised right after a daemon lost its history is no longer dropped** when its clock ran behind the last one you had seen; only what you had already seen stays silent.

  Requires alpi 0.17.5.

## v0.8.6 — 2026-10-07 — every connection's notifications, once

- **The inbox of a connection that is not open stays current.** Warnings the daemon files itself (a memory near its limit, a skill that fails lint) and rows read or deleted on another device used to appear only after switching to that connection; the background poll now refreshes them within about 25 s.
- **Switching connections neither replays nor drops notifications.** The live stream and the background poll share one cursor per daemon (it starts over when the daemon's history was reset), so returning to a connection no longer pops up to 200 old banners, and nothing raised during the switch is lost.
- **An agent's question raises a native notification** from any connection, like an approval; not while the question sheet is already open in front of you, and neither does a question or an approval that already timed out.
- **Undo after a delete went through no longer brings the row back.** Holding the pointer over the toast keeps it open past the 5 s delete; Undo then says “Already deleted” instead of showing a row the daemon removed.

  Requires alpi 0.17.5.

## v0.8.5 — 2026-10-07 — waiting is quiet and in ink

- **One mark for every page or section wait:** the alpaca in flat brand ink, its facets dimming in turn, with what it waits for in words. It shows only after 300 ms and stays at least 400 ms, so a quick answer never flashes, and it stands still under reduced motion.
- **One arc inside every control.** Send, buttons, chips, attachments and read aloud share the same ink arc at their own size; read aloud keeps its verb while it prepares the audio.
- **Lists and readers draw placeholder rows and lines** in the shape of what will land; the bare word “Loading…” is gone. Refresh bars and waits never take a profile's or a connection's colour.
- **The pipeline strip no longer says “Loading flow…”.** A running pipeline draws its chain at once from the workgroup row, every phase pending with its owner, and fills it in place when the run arrives; several pipelines, or a blocked or finished run, show placeholder chips; an idle or queued workgroup, or a failed call, shows nothing.

  Requires alpi 0.17.5.

## v0.8.4 — 2026-10-07 — schedules read like skills, and sections flag what needs you

- **Schedules open like a skill page.** The list shows each job's title, one line of what it does, its state and the next run, grouped as Needs you, Active and Paused, with no cron string in the rows. The reader carries About, When (the sentence with the cron as a chip), Next, Last run, Runs and Notify, and the prompt in its own box.
- **A section says when something in it needs you.** A tab shows a red count of flagged items, the lists lift a Needs you group, and the reader opens with one banner that names the problem: a memory file over its limit, a skill that fails lint or lacks what it requires, a job whose last run failed (with a Run now action).
- **The window's sidebar takes the side tone and its search is a plain row.**
- Against an older daemon every new mark stays hidden and the panels look as before.

  Requires alpi 0.17.5.

## v0.8.3 — 2026-10-06 — the composer pauses its work while text is composed

- While macOS Dictation or an input method is composing text, the composer holds its auto-size and @mention work until the text lands, and drops the mention popover when a composition starts. This is an attempt at Dictation closing as soon as it starts in the composer; it still needs a check on a Mac.

  Requires alpi 0.17.0.

## v0.8.2 — 2026-10-06 — the task trigger rests on its sheet

- The workgroup header's task trigger (the phase form and the plain form) rests on the hover tone with 4 px corners, steps to the selected tone on hover and while its menu is open, as the workgroup board draws it. It was bare text until the pointer reached it.

  Requires alpi 0.17.0.

## v0.8.1 — 2026-10-05 — compact pipeline steps

- Phase chips show completed in green and blocked in red; running keeps its folding object and skipped is struck through, without checks or state words.
- The chat strip leads with “pipeline” and the steps, without repeating the pipeline name or adding a run-status suffix. Each step keeps its state and details on hover or tap.

  Requires alpi 0.17.0.

## v0.8.0 — 2026-10-02 — profiles wear their origami

- **A profile wears an origami object in its colour** in the sidebar, lists, headers, mentions and every empty chat at
  hero size; one that has not chosen shows the kite-base diamond. Settings have an appearance row that picks an object
  and one of twelve colours in a six-by-two grid. The default profile is always the first row of the sidebar, above
  Pinned and never pinned, and ⌘1 opens it; every launch opens the first row of the roster, and a new session starts
  from a profile (its row menu or ⌘N) instead of a start screen, with recent sessions on ⌘K. Names in the chat and
  settings headers take the crease type in the profile's colour, and the version panel opens with the alpaca and the
  crease wordmark. Workgroup settings show who owns what: every pipeline phase carries its owner's object and the
  current run's state, every member lists the phases it owns, and Remove waits behind a row menu. The chat's pipeline
  strip does the same: every phase in the chat carries its owner's object, a repair the hub routes to someone else
  reads `→ @member`, hovering shows the task, owner and cost, and the header shows the live phase with the same count
  as the strip. Memories, skills, tools and schedules open as one window headed by the profile's object and name, the four
  as tabs: a schedule says when it runs in words and shows a broken timeout, a memory reads as entries with when each
  was captured and reinforced, skill files show their type, and prose reads in the app's sans.
- **First run knows where alpi is:** when this computer does not answer, the window shows one welcome instead of an
  error. An installed alpi starts on its own, with Start alpi, its steps, and the error, the command and Retry when it
  fails; without alpi it gives the install commands beside an alpi:// link. Connecting elsewhere names each step and
  failure with its next action, and a one-time card says how to add a phone.
- **A working profile ripples its own object facet by facet**, its thinking line leads with that object and its colour, and a workgroup is a honeycomb in its hub's colour that ripples the same way and is an outline when paused; a paused profile or workgroup, and every object while its daemon is away, unfolds into its grey dashed crease pattern, and a paused name reads in grey; a profile running a job again after it failed reads working, not failed.
- **The accent is ink** (cream on dark, black on light) on neutral greys and flat surfaces (headers end on their seam without a coloured stripe, your messages are a neutral 4 px sheet without the profile's tint, toasts are flat cards, an approval opens with the asking profile's object and name and keeps red for the warning mark, activity rows lead with the profile's object, the selected row is the pane's own sheet and chips are tags; menus, popovers, buttons, cards, code blocks and images are 4 px sheets with no blur anywhere, the image viewer included; menus keep a seam instead of a blurred shadow, buttons press by tone, fields and the composer are borderless wells that deepen and ring on focus, dialogs are sheets on a paper veil with their actions on a footer band; a destructive action confirms inside the sheet it was in instead of opening another), and the default profile is the alpaca in it, also on
  older daemons, with a read-only
  appearance row; the Tauri icons are the alpaca in one flat ink (nine facets at small sizes).
- **Notifications are a daily pass:** unread errors and warnings pin to a Needs you group, All / Needs you / Unread
  narrow the list, an ink dot marks unread and a word the severity; the reader leads with Reply (a new session with
  the notification attached), Open chat or Open job and Mark unread; a digest reads as entries and a failed run as a
  flat card with Run again; ↑↓ ⏎ R U ⌫ / and 1–3 work from the list.

  Requires alpi 0.17.0.

## v0.7.9 — 2026-10-01 — empty states speak in one voice

- **Every empty state now has a sentence-case title and at most one hint sentence ending in a full stop,**
  with no "none", middle dot or em dash joining them: "No posts yet", "Nothing running", "No env keys".
  Inline absences in settings read just "No X"; the same absence reads the same on mobile.
- **The wording lives in `common/emptyCopy.mjs`** and a test fails on a title or hint that breaks the rule.

  Requires alpi 0.16.1.

## v0.7.8 — 2026-10-01 — a workgroup row says what finished as well as what runs

- **The Workgroups list captions each row with the finished phases and the phase that waits** (for
  example "setup done · media next") under the existing status; a row with nothing finished draws no
  caption.

  Requires alpi 0.16.1; alpi 0.16.20 is what sends the caption.

## v0.7.7 — 2026-10-01 — Usage bars follow the cost when the profile pays

- **The Usage bars are sized by dollars when any day in the window cost something,** so a heavy
  token day that prompt caching made cheap is no longer the tallest bar. Hovering a bar still shows
  its cost with the input and output tokens.
- **A window where every day is free, as with a local model, keeps drawing tokens.** The footer now
  says which one the bars show.

  Requires alpi 0.16.1.

## v0.7.6 — 2026-10-01 — Storage is one inventory

- **Each storage group carries its own actions.** A group shows its size and file count with a Clean
  button for what is safe to reclaim (the amount is in its tooltip) and one named Delete button per
  destructive target (Delete sessions, Delete run journals, …); the Delete still asks to confirm.
- **The separate reclaim and delete rows are gone.** One "Clean everything safe" line stays when
  more than one group has something to clean, so a fully populated profile shows eight rows instead
  of thirteen.

  Requires alpi 0.16.1.

## v0.7.5 — 2026-10-01 — no Update button on a daemon that cannot update itself

- **Settings no longer offers Update alpi for a daemon that reports it cannot update itself** (a
  Docker or source install); only Restart daemon stays.
- **The update tag in the connection list explains the manual step on hover:** the image tag to set
  in `docker-compose.yml` for Docker, `git pull` and a restart for a checkout.
- **The failure message of an update that cannot run names the install kind's step** instead of
  listing both.

  Requires alpi 0.16.1; alpi 0.16.19 is what reports the install kind.

## v0.7.4 — 2026-10-01 — the Thinking row reads like a settled one

- **While the model has not yet shown any reasoning, the Thinking row no longer sits in a tinted
  bar with an empty gap before its label.** It shows the same chevron as a settled Thought row, so
  the label starts at the same place.
- **The shimmer sweeps the label's opacity instead of a gradient clipped to the letters,** so
  the letters keep an even spacing; under reduced motion it is still.

  Requires alpi 0.16.1.

## v0.7.3 — 2026-10-01 — errors in plain words

- **The app's own errors read as sentences.** `too-many-connections`, `forbidden`, the closed or
  unreachable connection messages and the rest of the daemon's protocol slugs show as a short
  sentence in the chat and in notifications; an error the app does not know is shown unchanged.
- **A chat or request refused for too many connections tries again once,** a moment later,
  before the error shows.
- **Model failures arrive as a sentence from the daemon** (rate limit, rejected key, empty
  balance, conversation too long), shown as sent.

  Requires alpi 0.16.1; the model-failure sentences need alpi 0.16.9.

## v0.7.2 — 2026-09-30 — the sidebar footer fits again

- **Settings, notifications, Activity, theme and the version fit the sidebar footer again,** at
  the compact size the design kit draws; the version never clips.
- **Activity uses the same icon as on the phone.** Both apps and the design kit now take their
  icons for settings, notifications and Activity from one shared map.
- **The connections page's administrative log is called Audit log,** so it no longer shares a
  name with the Activity panel.
- **Unread and Activity counts share one red badge on the icon's corner,** as on the phone, clear of the
  next icon; above nine it reads 9+ and the tooltip keeps the exact number.

  Requires alpi 0.16.1, as v0.7.1.

## v0.7.1 — 2026-09-30 — alpi's process, apart from the answer

- **Thinking and tool steps read as one compact block.** Rows sit close together in one mono
  style, in the order they happened, clearly apart from the answer. A reloaded conversation shows
  each "Thought for Xs" where it happened; a collapsed group says how many steps and thoughts it
  holds.
- **The block lines up with the answer**, the same way it does on the phone.
- **"Needs you" no longer looks like "working".** Warnings use their own orange, distinct from the
  amber accent.
- **Workgroup settings get the section rail and search** that profile settings have.
- **Buttons are a size larger** (28 / 32 / 40), and the composer row lines up again.
- **Screen readers read each thought by its visible label.**

  Requires alpi 0.16.1 to place replayed thoughts exactly; with 0.16.0 they show as one row.

## v0.7.0 — 2026-09-30 — see what every agent is doing

- **Tool steps you can open.** Each step shows what it did in plain words, how long it took and a
  file, terminal, web or memory icon; click it for the full arguments and the result. Failed steps
  open on their own, and an approval for the chat you are in asks right there in the conversation.
- **Agents at work.** Every profile and workgroup in the sidebar says when it is working, when it
  failed and when it needs you. ⌘J opens Activity: what waits on you first, then what is running
  and what is scheduled.
- **Reasoning gets out of the way.** "Thinking…" while the model thinks, then one "Thought for
  7s" row that opens to readable text and folds away when the answer lands.
- **A calmer conversation.** Each exchange reads as one unit, both speakers share one quiet
  footer with usage in a tooltip on the time, new turns and text ease in, and the app honours
  reduced motion everywhere.
- **Get anywhere from the keyboard.** ⌘K finds profiles, workgroups and past sessions as well as
  commands, ⌘N starts a session, ⌘/ lists every shortcut. Profile settings gain a section rail
  with search.
- **Easier to read.** One type scale, readable contrast for secondary text, and one set of buttons
  and tooltips across the app.

  Requires alpi 0.16.0 for Activity, step durations and "Thought for Xs"; with an older daemon
  those stay hidden and everything else works with 0.15.20.

## v0.6.11 — 2026-09-30 — nothing you typed gets lost

- **A stray click outside a half-filled form no longer throws it away.** New profile, new
  workgroup, add MCP server and add email ignore the backdrop once you have typed something;
  Esc and Cancel still close them.
- **A live pairing code survives a click outside the dialog.** It ends only when you press Done
  or Cancel.
- **One budget editor.** Profile and workgroup caps edit the same way: it checks the number,
  lets you clear the cap, and stays open if the save fails.
- **Notifications say which daemons did not answer**, instead of showing a list that looks
  complete or claiming "Inbox zero".
- **New profile and the provider form use the same text fields** as the rest of the app.

  Requires alpi 0.15.20, as v0.6.4.

## v0.6.10 — 2026-09-29 — empty says the same thing everywhere

- **Empty settings speak in one voice with the phone.** "none" and "nothing yet" become a short
  sentence with a hint (No email accounts yet · connect one so the agent can read and send mail),
  and the wording matches the mobile app word for word.

  Requires alpi 0.15.20, as v0.6.4.

## v0.6.9 — 2026-09-29 — every view says what happened

- **A conversation or workgroup that fails to load says so**, with the reason and a Retry, instead
  of an endless skeleton or a false "no posts yet". A workgroup thread shows a skeleton while it
  loads.
- **Empty means empty.** The workgroups list and the sidebar wait quietly while a connection syncs,
  then offer to create the first workgroup or profile; notifications no longer claim "Inbox zero"
  during the first sync.
- **Connections recover from a failed load** with a Retry, say when nothing is paired yet, and get
  a refresh button in the header.
- **Email accounts, storage and workgroup members** show "couldn't load" with a Retry instead of
  "none" when the read fails.
- **The offline banner also shows in Settings**, and a save in Settings refreshes the page.

  Requires alpi 0.15.20, as v0.6.4.

## v0.6.8 — 2026-09-29 — the roster survives a rough cold start

- **Profiles show up after a cold start on a remote connection.** A first request that failed while
  the socket was still settling left the sidebar empty until the next status change; the roster now
  keeps the profiles it did get, retries the rest shortly after, and the profile cache is written
  before the workgroup cache so a full store can no longer keep only the empty half.
- **Dialog footers no longer clip the hover of their Remove link.**

  Requires alpi 0.15.20, as v0.6.4.

## v0.6.7 — 2026-09-29 — confirms and menus escape the dialog

- **"Remove" inside a dialog asks for confirmation again.** The confirm used to open as a small
  popover under the button, which the dialog's scrolling body cut off, so the MCP detail dialog looked
  like it removed nothing. Inside any dialog the confirm now opens as its own centred dialog.
- **Dropdown menus inside dialogs are never clipped**: they always float above the dialog body.

  Requires alpi 0.15.20, as v0.6.4.

## v0.6.6 — 2026-09-29 — every dialog behaves like the others

- **One look for every choice.** Role, session scope, pairing route and the activity filters use
  the same dropdown as the rest of the settings, and the current choice is highlighted again in the
  reasoning and provider pickers.
- **Dialogs share a footer.** Email, MCP, pairing, device, approval and question dialogs use the same
  Cancel / primary pair, with a spinner while they work. A typed delete confirm waits for the delete
  to finish and submits on Enter.
- **Keyboard everywhere.** Escape closes Manage sessions and denies or cancels an agent's approval
  or question; the header menu, sessions, tasks, voice and model pickers move focus with the arrow
  keys. ⌘A in Manage sessions no longer selects every session while you type in a field.
- **The workgroup "Archive" menu item is gone**: it never archived anything.

  Requires alpi 0.15.20, as v0.6.4.

## v0.6.5 — 2026-09-29 — the sidebar stays put

- **The sidebar no longer folds away.** The hide/show toggle shipped in v0.6.4 is gone: the desktop
  has room for the roster, and the footer reads cleanly again. The command palette keeps the theme
  switch under Preferences.

  Requires alpi 0.15.20, as v0.6.4.

## v0.6.4 — 2026-09-29 — the sidebar folds away, connections say what they share

- **Hide the sidebar.** A button in its footer folds the roster out of the way and a button in
  every chat and settings header brings it back; the choice is remembered, and the command
  palette lists it under Preferences next to the theme switch. Same gesture as on the phone.
- **Sessions per device, from the desktop too.** The edit-connection dialog and the pairing
  dialog choose whether a connection's devices share one thread or each keep their own, and
  "Add device" can mint a provisioning grant that lets that device enrol and revoke its siblings.
- **The connections table shows the profiles each member can reach** next to its devices and
  role.
- **An empty usage range says so in one line** instead of drawing a blank chart.

  Requires alpi 0.15.20 for per-device session scope and provisioning grants; everything else
  works with the 0.14.34 floor pinned by v0.5.26.

## v0.6.3 — 2026-09-29 — the updater downloads what it announces

- **"Restart & install" installs again.** The update manifest pointed every platform at the
  repository's newest GitHub release, which is usually an alpi CLI release that carries no desktop
  build, so the download failed right after the app had announced a new version. Each release now
  pins its manifest to its own desktop assets before the rolling alias is published, and the
  pipeline then downloads what the manifest announces and fails loudly if anything is missing.
- **The version popover shows what the updater is doing.** Download progress, then installing,
  then restarting; a failed download stays on offer with a plain reason and a Try again button,
  and a failed check no longer reads like a failed install.
- **One install at a time.** The tray entry and the popover share a single download, and a check
  that fails after an update was found keeps that update on offer.
- **Option groups show their choice.** The selected segment of a filter group is filled with ink
  instead of a faint wash; the segmented control is now a design-system primitive.

  Client-only change: the minimum compatible alpi stays at 0.14.34, as pinned by v0.5.26.

## v0.6.2 — 2026-09-23 — an open app stops re-registering, and devices get their real name

- **An idle desktop no longer registers itself with a daemon every minute.** The app now tells a
  remote daemon its name and version once per connection each time it starts, as the mobile app
  already did, and tries again only if that call failed. An update registers once more, because
  it restarts the app.
- **Paired devices show the machine's name instead of `Desktop`.** The name comes from the
  operating system rather than an environment variable a macOS app never receives.
  Client-only change: the minimum compatible alpi stays at 0.14.34, as pinned by v0.5.26.

## v0.6.1 — 2026-09-21 — a connection can be renamed where it lives

- **The name you gave a connection is editable.** The alias in the connection switcher
  (`home`, `work`, …) was fixed the moment you pasted the pairing link — it came from the
  link's `name` and there was no way to change it short of forgetting the connection and
  pairing again, which costs a new device token. Hovering a remote row in the connection
  switcher now reveals **Rename** and **Forget**, the same gesture Settings → Connections
  uses for the host's records. Rename turns the name into a field: Enter or leaving the
  field saves, Escape discards, an empty or unchanged name is a no-op. Forget sits behind
  the same hover and asks first, anchored to the row like the confirms in Settings, so a
  destructive action is no longer one stray click away. The local daemon keeps its fixed
  name.
- **Action menus are as wide as their entries.** `Popover` used to open at a fixed
  `--pop-md` unless told otherwise, so a two-item menu floated in 340px of surface. The
  default is now the content's width, capped at `--pop-lg` and the viewport; the profile
  `⋯` menu and the sidebar's right-click menu follow the same rule. Forms and pickers keep
  passing a token, because their inputs stretch to whatever width they are given.
- **Nothing leaves the machine.** This alias only exists in the app's own `connections.json`;
  the daemon identifies the app by its device token and never sees it. The rename runs
  through the same lock as add and forget, so a background probe writing its metadata can
  neither interleave with it nor undo it. It is a different thing from the connection's
  *label* in Settings → Connections, which is the host's record of who you are and needs
  an admin device.
  Client-only change: the minimum compatible alpi stays at 0.14.34, as pinned by v0.5.26.

## v0.6.0 — 2026-09-20 — one palette, one type, one way to close a window

- **The accent is the brand's amber.** `#f0b447` in dark, darkened to `#8a5a0a` in light so
  it stays readable on a light ground, replacing the old muted gold. The warning colour
  moves off amber to orange so the two no longer collide. The greys, grounds, lines and
  shadows are exactly the values they were: the chrome stays neutral and the accent is the
  only colour with a job. Profile swatches keep their positions, so a profile that had a
  colour still has it.
- **Status colours are now split between what you read and what you glance at.** A 7px dot
  and an 11px label do not need the same contrast, and treating them as one colour made the
  labels hard to read. Success, warning and danger each gained a text tone that clears
  4.5:1 on both themes, while the decorative dots and tints keep the colour they had.
  Secondary text moved up a tier for the same reason; the faintest tier is now reserved for
  decoration and disabled content, which is what it was always meant for.
- **The app ships its own fonts instead of hoping the machine has them.** It asked for
  Geist and JetBrains Mono in CSS and bundled neither, so on a machine without them
  installed the whole UI silently fell back to the system face — the app looked different
  depending on whose computer it ran on. Geist and Geist Mono are now bundled and loaded
  locally, so it renders the same everywhere and never reaches the network to draw itself.
  The two share one set of vertical metrics, so mono and text finally sit on one rhythm
  when they share a line.
- **Escape closes the thing you are looking at, not everything at once.** Every dialog,
  popover, dropdown and context menu kept its own key listener, so a menu opened over a
  modal closed both. They now share one overlay layer that knows which is on top, traps Tab
  inside the frontmost dialog, and returns focus to whatever opened it.
- **Colours that were never defined stopped silently rendering the wrong thing.** Seven
  style variables referenced names that did not exist: with a fallback they drew an
  off-palette colour — one dialog was rendering GitHub's green and red — and without one
  the rule was dropped, so a focus ring was grey instead of amber, a help badge had no
  background and a corner was square. CSS reports none of this, so a test now fails when a
  style names something that is not there.
- **The Dock icon is untouched.** The palette applies inside the app; the icon stays a
  black alpaca on white.
- Pipeline runs shown in the app carry their spend, with no change here: alpi 0.15.0 puts
  it in the same payload the app already reads.
  Client-only change: the minimum compatible alpi stays at 0.14.34, as pinned by v0.5.26.

## v0.5.30 — 2026-09-15 — a throttled connection says so

- **A daemon that throttles this IP is shown as what it is, not as offline or
  revoked.** alpi 0.14.41 closes a socket it is rate-limiting with WebSocket code
  1013 and the reason `auth-rate-limited`. The Rust transport now keeps the close
  code and reason of every daemon close, and only that exact pair becomes the new
  `rate-limited` connection state; any other 1013 stays a capacity close. The state
  reaches the connection pill, the connection panel, the top banner (as a warning,
  without a Retry button), pairing and chat turns with one message: *Too many
  authentication attempts from this IP. Wait a minute and try again.* Credentials,
  connection and cached profiles stay untouched, nothing is marked revoked, and a
  generic transport error arriving right after the throttle does not overwrite the
  reason. A refused socket is not a dead host: while another socket of that connection
  is still streaming, the operation fails with the notice but the connection stays
  online, and a live frame lifts a throttled connection back to online by itself. A
  throttle on one connection never touches another, and switching away cancels its
  pending retry. The connection re-probes once a minute instead of the 4-second
  offline backoff, stops when the connection changes, and returns to online on the
  first accepted probe; a throttled pairing keeps the pasted link so it can be
  retried, and a throttled chat turn shows the notice without resending the message.
  With daemons older than 0.14.41 the generic behaviour is unchanged. Tests cover the
  close-frame decoding and classification, the retry exclusion, the hold against a
  later generic error, the live-stream distinction in both directions, cross-connection
  isolation, the pill, the pairing notice, the chat turn and the one-minute reprobe
  with fake timers.
  Client-only change: the minimum compatible alpi stays at 0.14.34, as pinned by
  v0.5.26; the specific notice needs alpi 0.14.41.

## v0.5.29 — 2026-09-15 — the sidebar follows the connection it names

- **Cold start no longer shows one connection's profiles under another connection's
  name.** The sidebar painted the local daemon's cached profiles and workgroups before
  asking the backend which connection was active; when the answer was a remote, the
  header switched but the list stayed local until that remote reported online and the
  refresh landed — up to 20 s on a slow WSS link, or indefinitely while it stayed
  unknown or probing. The hook now asks for the active connection first and paints that
  connection's own cache, and a connection whose status is still unknown or probing
  gets its cache instead of inheriting whatever was on screen. Regression tests cover a
  remote active connection in unknown and probing state, and the local fallback when
  the backend cannot answer. Client-only change: the minimum compatible alpi stays at
  0.14.34, as pinned by v0.5.26.

## v0.5.28 — 2026-09-15 — a wrapped link still pairs

- **Pasting a pairing link copied from a wrapped terminal line now works.** `alpi setup`
  prints the `alpi://device?…` link on one line, but a terminal narrower than the link
  wraps it, and copying from there drops a newline or a space into the middle of
  `pairing_token`. The desktop sent that value verbatim, the daemon hashed it, nothing
  matched and the pairing failed with `pairing-invalid` while the code was still valid.
  The link parser now strips every whitespace character from an `alpi://` payload
  before reading its fields; JSON QR payloads are untouched. Regression test in
  `useHostConnections`. Client-only change: the minimum compatible alpi stays at
  0.14.34, as pinned by v0.5.26.

## v0.5.27 — 2026-09-14 — the Stop button lets go

- **Stop no longer sticks on a failed run.** When the daemon ended a run with an error
  it sent `error` then `done`; the client kept the errored turn on screen so you could
  read the message — correct — but still treated it as running. The composer went on
  showing *Stop*, and pressing it sent `host.chat.cancel` for a request the daemon had
  already forgotten, so nothing came back and the button sat on *Stopping…* with no
  way to send until the next turn. An errored turn is now marked `ended` the moment
  `done` lands, the composer shows *Send* for it, and a pending *Stopping…* clears when
  the turn ends whether or not the daemon confirms the cancel. Regression tests in
  `useChatStream` (error then done marks the turn ended; error alone stays stoppable)
  and `ChatPane` (an ended turn shows Send; Stopping releases when the turn ends).
  Client-only change: the minimum compatible alpi stays at 0.14.34, as pinned by
  v0.5.26.

## v0.5.26 — 2026-09-11 — one list for providers, one for models

- **Providers are a dropdown, not a row of pills.** Five pills wrapped onto two lines
  and said nothing beyond the name. The picker now uses the same dropdown as the
  reasoning-effort field, full width, ordered by how often a profile needs them:
  Ollama, OpenRouter, Anthropic, OpenAI, Gemini. Each row carries a caption with how
  many models alpi curates for that provider, so the count is visible before you spend
  a key on it; Ollama shows the live model count across configured endpoints instead.
  A provider whose key is already stored shows its preview, so you can see what you
  are about to replace. The counts come from a new `provider_catalog` field on the
  profile **detail** payload, keyed by API-key env var because clients name providers
  differently — the daemon calls it `google` where this client calls it Gemini.
  Requires alpi 0.14.34 for the counts; without it the captions fall back to naming
  what the provider needs.

- **Removing a provider lives with the provider.** The standing CONFIGURED block at the
  top of the dialog is gone; the Remove action now appears under the provider you have
  selected, and selecting Ollama lists its endpoints with theirs. One list to read
  instead of two.

- **Choosing an OpenRouter model is a dropdown too, and the model is now optional.**
  The grid of model chips grew with every saved model and pushed the dialog past the
  window; the known models are a dropdown, with an `Enter any slug` action in the label
  row beside it. That action is not a fallback: alpi curates twelve OpenRouter models
  and OpenRouter serves several hundred, so typing a slug is the normal way to reach
  the rest, and the dropdown is labelled `Known models` rather than pretending to be
  the catalog.

  The model field no longer blocks Save. This dialog configures a provider; the profile's
  model belongs to the model field. Saving a model still adds it to the provider's list,
  but it is only promoted to the profile's model when the profile has none — replacing an
  expired key used to silently move a running profile onto whichever model you happened
  to pick.

- **Remove sits in the footer.** The destructive action is on the left of the dialog
  footer, opposite Cancel and Save, and still asks for confirmation. `DialogFooter`
  gained a `leading` slot for it.

## v0.5.25 — 2026-09-07 — storage counts run journals

- **The Logs row includes run journals.** `runs/` was the largest directory of
  a busy profile and Storage did not count it; the Logs row now does, next to
  the Old and excess run journals category it already offered to clean. Requires alpi
  0.14.28 for the row.

## v0.5.24 — 2026-09-07 — storage counts what weighs nothing

- **Storage shows workgroup removal markers.** The Caches row now counts the
  empty tombstone files a removed workgroup leaves behind, so a profile holding
  thousands of them no longer hides them behind `0 B`. Requires alpi 0.14.27
  for the row.
- **Clean reclaims by count, not only by bytes.** A category whose items weigh
  nothing is offered like any other; the Clean button, every delete row and the
  completion notice now state how many items go along with the bytes.

## v0.5.23 — 2026-09-06 — a quieter concurrency chip

- **The concurrency chip says one thing.** It reads `3 workgroups` (or
  `unlimited`); whether the value is inherited shows as a small `from default`
  hint beside it, and the admission queue count moved into the tooltip.

## v0.5.22 — 2026-09-05 — the fleet size is a setting

- **Concurrency is a profile setting.** Every profile shows how many
  workgroups may be active at once, whether that cap is its own or inherited
  from the default profile, and how many launches wait in the admission
  queue. Edit it in place, or send a hub back to the default with one click;
  `0` means unlimited. Requires alpi 0.14.22 for the live value.
- **Empty rows stay out of the way.** A profile without workgroups no longer
  shows a `workgroups · none` line in its settings.

## v0.5.21 — 2026-09-04 — workgroups read the way they run

- **The list reads the way the fleet runs.** Working workgroups come first,
  queued ones follow in their admission order, and paused or idle ones close
  the list; inside each group the most recently updated row is on top. The
  state chip and the filter still separate working, queued and paused.
- **The connection picker lists recent connections first.** The local daemon
  stays on top, reachable remotes follow in the order you last used them, and
  offline or disabled ones sink to the bottom.
- **Working rows name their pipeline step.** The inventory shows `Working ·
  content` and similar, with a cached-task fallback on older daemons.
- **Every `#working` card reads WORKING.** A heartbeat superseded by a later
  post keeps its dimmed style without changing its label.
- **Profile Settings matches the chat header.** Same compact model label with
  the full identifier on hover, same daily-budget bar and percentage.
- **Deleted workgroups vanish from an open detail view at once.** A canonical
  not-found reply evicts the stale inventory and transcript cache instead of
  leaving an ID-only row.

Requires alpi ≥ 0.14.20 for canonical pipeline phases and orphan-free workgroup
inventory. Older daemons keep the cached-task fallback and client-side row
eviction.

## v0.5.20 — 2026-09-01 — busy views stay visible and truthful

- **Connection and command panels now cover sticky view chrome correctly.**
  Shared panel scrims render at the document overlay layer, so the Workgroups
  header can no longer appear above an open modal.
- **Pipeline flow no longer disappears while a busy daemon refreshes it.** The
  workgroup view keeps its last canonical fold during navigation and shows an
  explicit loading row before the first response instead of leaving a blank gap.
- **A slow local RPC no longer masquerades as a dead daemon.** Once Desktop has
  connected to the Unix socket, a read timeout keeps the connection online while
  the affected view reports its stale state; connect failures still mark it
  offline.
- **The context meter moves with a live turn.** Completion usage crosses the
  daemon and native bridge with an explicit conversation-context value, so tool
  sub-model calls cannot replace it; compaction and reconnect replay preserve
  the newest value until the saved session catches up.
Requires alpi ≥ 0.14.19 for live context usage frames. Older daemons retain the
last persisted context value while a turn runs; every other change remains
client-side compatible.

## v0.5.19 — 2026-09-01 — stay on the connection you chose

- **Background activity can no longer take over the interface.** Delivering a
  native chat or workgroup notification does not switch connections or views;
  desktop notifications remain passive instead of treating the next window
  focus as a click.
- **Every live conversation remains attached to its origin daemon.** Sending,
  cancelling, replaying, refreshing, uploading attachments and managing
  sessions all carry the captured connection id, so changing connection while
  a turn runs cannot redirect its next operation.
- **Late connection snapshots cannot undo a user switch.** Desktop rejects
  stale or lagging `host_connections` responses instead of returning to the
  previously selected daemon when an unrelated event refreshes the UI.
- **Session lists and caches are isolated by connection.** Profiles with the
  same name on two daemons no longer share recent-session data while switching.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.14.17,
unchanged from 0.5.18.

## v0.5.18 — 2026-08-31 — a quieter workgroup inventory

- **The workgroup header now reports useful activity.** Its summary sits below
  the title and separates working, idle, paused and attention-needed groups
  instead of leaving a misaligned total beside the heading.
- **Inventory rows keep only operational information.** Internal workgroup ids
  and repeated budget caps move out of the list, while the compact rows retain
  status, member count, actual spend and last update.
- **Pipeline status now outranks stale local task cache.** Completed workgroups
  return to Idle, blocked runs need attention, and queued rows appear in FIFO
  order instead of making an old open marker look like live work.
- **Busy local daemons no longer look disconnected.** A slow inventory request
  cannot override a live event stream, and a revoked active connection falls
  back to the local daemon instead of leaving the client in contradictory state.
- **A still-valid pairing recovers on its own.** A transient authentication
  blip — such as a socket identity that changes across a tunnel — no longer
  latches a device as permanently revoked; the next authenticated probe that
  succeeds clears the flag, so a good pairing reconnects without a re-pair.
  When a pairing really is revoked, the connection list marks it plainly and
  switching to it says a re-pair is needed, rather than showing a healthy dot
  that leads nowhere.
- **Workgroups survive WebKit storage pressure.** When the connection snapshot
  hits the browser quota, Desktop removes only regenerable conversation caches
  and retries before an offline transition can restore an empty sidebar.

Requires alpi ≥ 0.14.17 for inventory pipeline status; older daemons keep the
task-based fallback.

## v0.5.17 — 2026-08-28 — workgroups at scale

- **Workgroups have a dedicated connection-wide view.** The sidebar keeps a
  compact recent set and opens a searchable list with activity filters, member
  count, spend and update time instead of growing without limit.
- **Pinning cannot crash the interface when WebKit storage is full.** Desktop
  discards only regenerable session and workgroup caches, retries the pin, and
  keeps the in-memory selection even if storage remains unavailable.
- **Profile headers expose user concepts, not execution internals.** The Runs
  control is gone; durable runs remain an implementation detail used to keep
  turns resumable and cancellable.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.14.14.

## v0.5.16 — 2026-08-26 — one model in every place

- **The conversation header and composer now describe the same next turn.** An
  older session's saved model no longer replaces the profile's current model
  in the header or its context-window calculation; a per-message override still
  updates both surfaces together.
- **Compact chat surfaces show the model, not its routing path.** Header and
  composer reduce `openrouter/deepseek/deepseek-v4-flash-latest` to
  `deepseek-v4-flash-latest`, while the complete identifier remains available
  in the tooltip, picker and settings.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.14.11,
unchanged from 0.5.15.

## v0.5.15 — 2026-08-26 — give image inspection its model

- **Profile Settings has a Vision model row beneath the routing models.** It
  configures the daemon's `read_image` route without replacing the model used
  for ordinary chat, and Clear restores the main-model fallback.
- **Older daemons stay honest.** The row appears only when profile detail
  carries the new field, so a client cannot offer a setting that its selected
  connection cannot read back.

Requires alpi ≥ 0.14.11 for `vision_model` in `host.profile.detail` and the
`tools.read_image.model` write contract.

## v0.5.14 — 2026-08-24 — update the daemon you selected

- **Daemon updates wait for the package manager to finish.** Desktop now uses
  the updater's real time budget instead of reporting failure after the normal
  20-second RPC window, and a transport failure cannot start the same upgrade
  twice.
- **Service actions stay on their selected connection.** Update and restart pin
  the daemon shown in Settings before leaving the UI, so switching connections
  cannot redirect an action already in flight.
- **Manual-update guidance is complete.** The notice now covers both paths:
  Docker installs pull and recreate the Compose service, while source installs
  pull the checkout and restart the daemon.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.14.8,
unchanged from 0.5.13.

## v0.5.13 — 2026-08-23 — see the work while it runs

- **Every active turn has a run id.** The desktop keeps the daemon's durable
  identifier alongside the pending turn, so reconnects and session hydration
  no longer define the lifetime of the execution.
- **Runs are visible from the conversation header.** The new Runs control lists
  recent executions with source, model, status and journal size. Selecting an
  active run asks the daemon to stop it; completed runs remain visible for
  operational review.

Requires alpi ≥ 0.14.8 for `host.runs.list`, `host.run.read`,
`host.run.cancel`, and run ids on chat stream frames.

## v0.5.12 — 2026-08-22 — the update alias moves again

Nothing in the app changes. This release exists because v0.5.11 shipped
but its rolling `desktop-latest` alias did not move, so the in-app
updater and the site download kept offering the previous build.

- The updater and the download link point at the current release again.
- The release pipeline no longer breaks when a change touches a workflow
  file, which is what stranded v0.5.11 in the first place.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.14.0,
unchanged from 0.5.7.

## v0.5.11 — 2026-08-22 — one copy of the shared logic

Internal only — nothing in the interface changes.

- The workgroup marker parsers, the notification body parser, the icon paths,
  the reasoning labels and a dozen small formatters now live once in
  ``common/``, read by both this app and the mobile client, instead of being
  maintained twice. A parser that existed in two copies inside this app — one
  in a component file, one in the task library — is now one.
- Duplicate voice and accent tables collapsed, and three accent constants that
  nothing had imported since they were written are gone.
- The colour, spacing, type and radius scales are now one shared table rather
  than a copy per client, so a scale edited here can no longer drift away from
  the phone unnoticed — the four places the two deliberately differ are written
  down and checked.
- A change to either client, or to the shared source, now runs both test suites
  before it can be committed, and for the first time the JavaScript suites run
  in CI at all.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.14.0,
unchanged from 0.5.7.

## v0.5.10 — 2026-08-18 — the answer outlives the fetch

- **A finished answer is no longer briefly missing.** The turn you were watching
  was removed from the view the moment the daemon said "done", while the request
  that loads the saved transcript was still on the wire — so on a slow link the
  answer vanished for as long as that read took, and disappeared for good
  whenever the read failed. The turn now stays until the transcript has actually
  been applied, and if the read cannot complete it is dropped exactly as before
  rather than left behind in a state you cannot clear.
- **The composer frees up as soon as the answer lands**, instead of waiting on
  the transcript read behind it, and Stop turns back into Send at the same
  moment. A repeated "done" no longer asks the daemon for the same transcript
  twice.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.14.0.

## v0.5.9 — 2026-08-18 — call it what it is

- **The app says "profiles", not "alpis".** The sidebar filter and its empty
  state, the profile picker's search and its empty state, the command palette's
  filter entry and a workgroup's member count all use the same noun. `alpi`
  remains the display name of the default profile — it names that one agent, not
  the category.
- **A conversation is a session, not a chat or a thread.** The sidebar and the
  command palette offer New session, the Sessions dialog counts and describes
  sessions, and the load-failure and turn-already-running notices name the
  session too.
- **An unread row keeps its timestamp.** Unread now shows as weight on both ends
  of the row — the name and the time turn bold — instead of an accent dot that
  took the timestamp's place. The rows you most want to triage no longer hide
  when they last moved.
- **Unread is announced, now that no dot carries the label.** A profile or
  workgroup row reads as its name followed by "unread" to a screen reader; a
  profile still waiting for a provider keeps its setup hint, since such a row is
  never unread.
- **The New session row no longer advertises ⌘N.** With a profile open that key
  starts a new session in it, which is what the Sessions dropdown offers; the
  sidebar row opens the picker instead, so it stopped pointing at a shortcut it
  does not run.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.14.0.

## v0.5.8 — 2026-08-17 — one host, shown once

- **The pairing modal shows the host exactly once.** With several reachable
  routes it renders only the picker; with a single route, only the plain
  address. Both used to render together, so the host appeared twice whenever
  more than one endpoint existed.

## v0.5.7 — 2026-08-15 — launch from the profile

- **Saved recipes are available when creating a workgroup.** Desktop lists the
  recipes owned by the selected hub profile and renders their parameters and
  file inputs directly in the launch dialog.
- **Manual recipe import remains available.** A saved recipe or an imported
  YAML file follows the same preview and launch flow, including required input
  validation before the request reaches the daemon.
- **Local and remote hubs use the same host contract.** Recipe discovery and
  launch run through the active connection; Desktop does not read profile files
  directly.

Requires alpi ≥ 0.14.0 for profile-owned recipe discovery and launch. Older
daemons can still use the rest of Desktop, but cannot expose saved recipes.

## v0.5.6 — 2026-08-08 — who changed what

- **Connections now includes Activity.** Local and remote admins can
  inspect the daemon's bounded administrative trail without opening log files,
  filter by connection, device or outcome, search the loaded page and fetch
  older records through cursor pagination.
- **One entry point, all identities.** Activity lives once in the Connections
  header; connection and device filters handle focused investigation without
  duplicating actions inside every expanded row. Records resolve stored labels
  while keeping the underlying method visible for diagnosis.
- **The view cannot become a second transcript.** Its header states that
  messages are excluded, and the daemon contract exposes only sanitized actor,
  target and result fields — never credentials, config values or RPC payloads.
- **Actor labels do not define trust.** Every row shows transport source, role
  and immutable connection/device IDs; only the synthetic `host` identity is
  presented as Local host, even if a remote device chooses that name.

Requires alpi ≥ 0.12.12 for `host.audit.list`. Older daemons continue to work
with the rest of Desktop, but Activity reports the missing host verb.

## v0.5.5 — 2026-08-07 — scan once means once

- **New QR codes are temporary grants, not stored credentials.** Desktop
  exchanges a grant over the selected WS/WSS route, persists only the returned
  device token and keeps the stable connection identity. The bootstrap socket
  is never reused as an authenticated connection.
- **Pairing dialogs tell the truth in real time.** They show pending, consumed
  or expired state, count down from the daemon's actual expiry and cancel an
  unused grant when closed. A consumed code is reported as used, not as proof that the other
  client persisted its credential. Both New connection and Add device use the
  same lifecycle.
- **Older daemons remain pairable.** Desktop continues to accept and generate
  legacy `token=` payloads when talking to a daemon that predates the exchange
  contract.

Requires alpi ≥ 0.12.11 for one-time pairing. Existing connections and legacy
pairing payloads remain compatible. Desktop releases before 0.5.5 cannot pair
from a new grant emitted by alpi 0.12.11; update Desktop first.

## v0.5.4 — 2026-08-07 — a crash that tells you what happened

- **The window no longer goes blank when the interface crashes.** You get a
  designed screen with the error, a note that your daemon and agents are a
  separate process and may still be working, a Reload button, and **Copy
  details** that puts the full report on the clipboard. Unsaved interface input
  is not claimed as recovered. The stack sits behind a collapsed Technical
  details disclosure instead of filling the screen.
- **The crash survives a reload and remains accessible.** A recovery screen
  keeps the previous report available to copy until you continue into the
  healthy interface.
- **Failures while the application modules load are caught too.** React, App,
  styles, providers, theme and zoom setup now load behind a guarded dynamic
  bootstrap instead of failing before the recovery path exists.
- **Render crashes, window errors and unhandled promise rejections are all
  recorded.** The render boundary includes the component stack while the
  startup fallback remains independent of the application's CSS and components.

Client-side only — no daemon contract changes. Requires alpi ≥ 0.12.0.

## v0.5.3 — 2026-08-06 — the secure route is a real route

- **Remote connections now dial complete `ws://` or `wss://` URLs.** WSS uses
  the public certificate roots and validates the hostname; a bad, expired or
  mismatched certificate fails closed instead of degrading to plaintext.
- **Pairing can offer more than one way into the same Alpi.** Pick Secure
  Internet or Direct when generating a device code; the device gets an
  independent token either way and can be revoked without affecting its
  siblings.
- **Client access stays in the single Service section.** Address and port share
  one row, without network-provider labels. Name follows, then a read-only
  private WS route and one optional public WSS route with Add, Edit and Remove.
  An older running daemon reports that a restart is required instead of silently
  hiding route setup.
- **The network rows now match what they actually control.** Address is detected
  and read-only, its adjacent port is editable with an explicit daemon restart,
  and instance name is editable without a restart. A port supplied through
  `ALPI_HOST_TCP_PORT` is displayed as deployment-managed rather than offering
  an edit that `config.yaml` cannot override.
- **Pairing route selectors show the URL that will actually be stored.** Internal
  route labels remain wire-compatible with older clients but no longer obscure
  the address in Desktop setup or pairing dialogs.
- **Existing Desktop connection files migrate from `host + port`** without
  asking the user to pair again.
- **A Desktop rollback no longer makes every remote connection disappear.** New
  connection files retain complete URLs while also writing the legacy host and
  port fields expected by 0.5.2, so its parser does not discard the whole file.
- **The connection switcher displays migrated endpoints correctly.** Existing
  `host + port` entries and new complete URLs no longer render as
  `undefined:undefined` while switching daemons.
- **Settings no longer pretend daemon internals are feature switches.** The
  subsystem chips are gone; scheduler, ALP and workgroups stay available, while
  their real controls remain with schedules, peers and workgroups.
- **Pairing failures preserve the daemon's useful diagnosis.** A hostname that
  needs WSS is shown as that exact configuration problem rather than a generic
  private-network detection failure. Pairing links also carry stable connection
  identity so Mobile can replace a repeated pairing instead of duplicating it.

Requires alpi ≥ 0.12.8 for multiple advertised routes. Connections paired
against older daemons remain compatible through their direct WS URL.

## v0.5.2 — 2026-08-05 — timestamps that follow the clock

- **The reply is stamped when it landed, not when you asked.** On a turn that
  worked for twenty-five minutes the answer appeared already reading "25m". The
  question keeps its own time, so you can see how long the work took.
- **Relative timestamps now tick by themselves.** A "now" used to stay "now"
  until something else happened to redraw the view; chat, workgroup posts and the
  sidebar all keep up with the clock on their own.

Requires alpi ≥ 0.12.0; the reply stamp needs alpi ≥ 0.12.5 and falls back to the
question's time against older daemons.

## v0.5.1 — 2026-08-04 — each panel keeps its own alpi

- **Tools, Skills, Memory and Schedule no longer share one identity.** The four
  panels were keyed identically, so switching alpi or connection could leave one
  of them holding what the previous one had loaded. Each now reloads for the alpi
  you are actually looking at.

Fix only — no daemon contract changes. Requires alpi ≥ 0.12.0.

## v0.5.0 — 2026-07-31 — every pipeline, run from the chat

- **Workgroup settings now list every declared pipeline**, not just the one that
  ran at launch, with a `launch` chip on the one the kickoff opens. They are
  read-only: pipelines are declared by the recipe, so there is no longer a stage
  editor to half-edit them from here.
- **The chat header shows the chain that is actually running.** During a
  maintenance run it says so by name, a repeated run starts from the beginning
  again, and an ad-hoc task clears the strip instead of leaving a finished chain
  on screen.
- **A skipped phase looks skipped**, not completed — in the strip and in the task
  list. A blocked close no longer reads as a green tick.
- **The workgroup state says when it is unavailable** instead of quietly looking
  healthy when the daemon does not answer.
- **A workgroup left behind by the pipeline upgrade says so**: its settings read
  "relaunch it from its recipe" instead of posing as a deliberation workgroup.
- **Importing a recipe widens the New Workgroup modal and lists every declared
  pipeline** — name, phases and the launch marker, in the recipe's own order.
- **Importing a recipe shows what it will do** — its launch pipeline and how many
  chains it declares — so an idle recipe is recognisable before you create it.

_Requires alpi ≥ 0.12.0 — the retired `pipeline` + `operations` shape is gone from
the wire, and this release reads only `pipelines` / `launch_pipeline` / `phase_map`._

## v0.4.53 — 2026-07-29 — filter alpis & workgroups

- **Filter the sidebar with ⌘S.** Press ⌘S (or pick it from the command
  palette) and the "New chat" row turns into a search box — type to narrow the
  pinned, alpis, and workgroups lists in place. Esc or ✕ closes it.
- **Tidier workgroup names**: they now read in the same type as your alpis, with
  no `#` prefix.

Presentation only — no daemon contract changes. Requires alpi ≥ 0.11.10.

## v0.4.52 — 2026-07-28 — cleaner tool calls in chat

- **Tool calls are now one tidy module.** While the agent works you see the
  active call — in your profile colour, gently pulsing — with any earlier calls
  tucked into a collapsible **"+N previous tool calls"**. Once it answers, the
  calls fold into a single **"N tool calls"** line (a lone call stays inline) so
  the eye goes straight to the reply.
- **Reasoning moved below the tools** as one "thinking" block with a one-line
  peek you can expand.
- **Failed calls stand out**: the collapsed bucket shows **"△ N failed"**.

Presentation only — no daemon contract changes. Requires alpi ≥ 0.11.10.

## v0.4.51 — 2026-07-23 — monthly total under the usage chart

- **The usage footer now shows the 30-day total** (cost and tokens) while the
  bars keep showing the recent 14-day trend — the monthly number you want to
  know without squeezing 30 unreadable bars into the chart. Requires alpi ≥
  0.11.10; against older daemons the footer falls back to the 14-day total.

## v0.4.50 — 2026-07-22 — clean exits when deleting

- **Deleting or leaving a workgroup no longer strands the settings pane.** After
  the confirmation completes, settings navigates back to the first profile
  instead of showing an empty panel pointed at something that no longer exists.
- **The delete-profile dialog now tells the truth.** A deleted profile is moved
  to `~/.alpi/.trash/` on the daemon's machine (recoverable by hand), not wiped
  outright — the confirmation copy said "cannot be undone" and has been fixed.

Requires alpi ≥ 0.11.6; pair with alpi ≥ 0.11.7 for the guarantee that deleting
a workgroup archives its spend history first.

## v0.4.49 — 2026-07-22 — reliable large attachments

- **Attaching a big file to a remote profile no longer drops the session.**
  Files are size-checked before upload — 20 MB general, 2 MB for text files —
  with a clear "too large" message instead of a dead connection, and the upload
  itself now gets the same 60-second window as downloads, so a multi-megabyte
  PDF over Tailscale doesn't time out halfway. Requires alpi ≥ 0.11.6 on the
  daemon for the transport-side fix.

## v0.4.48 — 2026-07-19 — launch workgroups from a recipe

- **Import a recipe file and launch.** The New Workgroup dialog gains an
  **Import recipe…** button: pick a `.yaml` recipe from disk, the daemon reads and
  validates it, and the dialog builds the form the recipe declares — the hub, an
  editable briefing, and a **Recipe inputs** section with a field per parameter
  and a text box per input (e.g. a raw brief). Required inputs must be filled
  before Launch, which creates the whole workgroup (clone, seed, first task) in
  one step. Recipes are plain git files; nothing is stored on the daemon.

_Requires alpi v0.11.3+ for recipe launch._

## v0.4.47 — 2026-07-17 — simpler storage, friendlier empty workgroups

- **The Storage panel is a clear inventory again.** Raw directories are rolled
  up into concepts you recognise — Conversations, Skills, Memories, Files,
  Knowledge, Caches, Logs — each just showing what it uses. One **Clean** button
  reclaims everything safe at once; destructive categories (old chats, files…)
  appear separately, each with its own confirmation. No more per-row
  Reveal/Clean buttons scattered around.
- **An empty workgroup looks like an empty chat.** It now shows the llama mark
  and a centered hint instead of a bare `#`.

_Requires alpi v0.11.1+ for the grouped cleanup plan._

## v0.4.46 — 2026-07-16 — calm connections, faster inbox

- **Remote daemons stop getting hammered in the background.** A healthy
  connection is no longer re-flagged "probing" on the periodic check, so the
  app no longer refetches every profile's inbox when nothing changed.
- **The inbox arrives in one request** — outputs for all profiles come back in
  a single aggregated call instead of one call per profile.
- **Fewer reconnects**: idle daemon sockets are reused across the background
  poll instead of reopening every pass.

_Aggregated inbox needs alpi v0.10.36+; older daemons keep working via the
per-profile fallback._

## v0.4.45 — 2026-07-16 — dictation in the composer

- **macOS dictation now works in the composer.** Double-tap Fn (or Edit → Start
  Dictation) to speak instead of type — the app now requests microphone access,
  which macOS blocked before.

_No daemon changes; works with alpi v0.10.35+._

## v0.4.44 — 2026-07-16 — clearer headers, consistent "alpi"

- **Read notifications stay legible.** Read vs unread now reads from the diamond
  colour (muted vs the agent's accent) and the title weight, instead of fading
  the whole row.
- **Workgroups wear their stacked-diamond glyph in the header** — the same mark
  the sidebar uses, replacing the `#`. Hover it to read the workgroup's briefing.
- **Settings is part of the view, not a separate mode.** The entity's name
  carries a small "settings" tag and the redundant back-to-chat bar is gone, so
  there's no jump between chat and settings.
- **The Connections view shows the alpi identity** — a diamond and the name,
  instead of a generic globe.
- **The built-in agent is "alpi" everywhere.** The default profile now reads as
  `alpi` across headers, pickers, sessions and notifications, matching the
  sidebar.

_No daemon changes; works with alpi v0.10.35+._

## v0.4.43 — 2026-07-15 — attach any file type

- **Drag or pick any file into chat**: unknown types are no longer silently
  dropped — they attach as files the agent can open, instead of being limited
  to images, PDFs and text.

_Requires alpi v0.10.35+ for opaque-file attachments._

## v0.4.42 — 2026-07-15 — members get read-aloud back

- **The auto-read toggle returns for member connections as a per-device
  preference**: turning it on reads replies aloud on that device only and
  never touches the shared profile setting, which stays admin-controlled.

_Requires alpi v0.10.30+ for the member connection boundary._

## v0.4.41 — 2026-07-15 — member connections get a clean chat

- **Member connections see a chat-first UI**: skills, memory, tools, schedule,
  auto-read and the notifications section are all hidden — members keep
  read-aloud and refresh thread. Switching an open profile from an admin to a
  member connection now tears those panels down instead of leaving them up.
- **The notifications inbox is admin-only**: it never polls or fetches
  member-role connections — not on a manual or event-driven refresh, and not
  the background tray poller. Each connection's role is remembered between
  launches, so an inactive member daemon is skipped from the first second
  instead of being queried until it's re-checked. A rejected action surfaces an
  error toast instead of failing silently.

_Requires alpi v0.10.30+ for the member connection boundary._

## v0.4.40 — 2026-07-14 — notifications open instantly again

- **The notifications inbox shows your last-known items the moment it opens**
  and revalidates in the background — no more empty pane while daemons answer.
- Opening the inbox starts syncing every connection immediately (bounded
  concurrency instead of the boot-time stagger), with a syncing bar below the
  header that stays up until the last connection answers. A failed
  revalidation keeps the last-known notifications instead of blanking them,
  and re-pairing an endpoint with new credentials never shows the previous
  credential's items.
- **Refresh thread is available whenever a session is open**, including empty
  or still-loading threads on remote connections — a failed transcript load
  can now be retried from the menu.
- **The Schedule summary is gone from profile settings** — it duplicated the
  Schedule modal (⇧⌘E), which remains the single place to manage jobs.

_Requires alpi v0.10.28+._

## v0.4.39 — 2026-07-14 — connections become manageable

- **Settings gains a full Connections view** with last activity, session count
  and 14-day spend for every connection. Expand a row for the existing daily
  token/cost chart and its linked devices.
- Create or update access, add independently revocable desktop/mobile devices,
  disable a connection without losing history, or delete it from one place.
  Disabled connections are identified separately from rejected tokens, while
  pairing name and port now live alongside the connection list.

_Requires alpi v0.10.29+._

## v0.4.38 — 2026-07-14 — remote cold start stops crawling

- **The header bar now reflects what you see.** Opening a conversation turns
  the bar off as soon as the recent turns render; older history keeps loading
  quietly in the background instead of holding the bar hostage.
- **Cold start no longer syncs every daemon at once.** Notification badges
  fetch the active connection first; other connections follow a few seconds
  later, one at a time, and a daemon flipping online no longer re-syncs all
  the rest.
- **Profile settings load lighter**: disk usage, peers, and network sections
  fetch when you scroll to them, not up front.
- Slow requests (>1s) are logged with their timing to help diagnose slow
  connections.

_Requires alpi v0.10.28+._

## v0.4.37 — 2026-07-14 — large documents download reliably

- Downloading a generated document no longer times out on slow connections:
  attachment downloads get their own 60-second window (other requests keep
  the usual fast timeouts).

_Requires alpi v0.10.28+ for generated files under profile `out/`._

## v0.4.36 — 2026-07-13 — read and edit memory

- **The Memory viewer shows how full each file is.** AGENT.md, MEMORY.md and
  USER.md display a percentage of their character budget instead of just a byte
  size; a file over its budget turns red.
- **Edit a memory file in place.** Click Edit in the file header to open a
  line-numbered editor, then Save — the change is live on your next message.

_Needs alpi v0.10.26 for budgets and editing; older daemons show byte sizes and can't save._

## v0.4.35 — 2026-07-11 — storage you can act on

- **Clean up a profile's disk from Storage.** Reclaimable categories — caches,
  logs, old transcripts, knowledge-index bloat — show their size with a Clean
  (or Compact) button, and it works on remote daemons too. Requires alpi
  ≥ 0.10.24 on the daemon.

## v0.4.34 — 2026-07-11 — Schedule is a first-class viewer

- **Schedule joins Skills, Memory and Tools as a browsable panel.** Open it
  from the ⋯ menu, the command palette, or Cmd+Shift+E to see every cron job,
  its next run, last run, and the prompt the agent runs.
- **Run, pause or delete a job from the viewer.** Each has its own button;
  creating and editing jobs still happens in chat.

_Needs alpi v0.10.23 for a job's next-run time; older daemons show it as blank._

## v0.4.33 — 2026-07-11 — tidier modal headers and tooltips everywhere

- **Modals close a single, consistent way.** The header X icon is the close
  control across modals; the redundant text "Close" buttons are gone. Esc,
  the X, and clicking outside all still dismiss.
- **More icon-only controls name themselves on hover.** Attach, remove and
  send/stop in the composer, clear-search, jump-to-latest, and the image
  viewer's download and close now show a tooltip.

_Client-only header and tooltip cleanup; works with any daemon version._

## v0.4.32 — 2026-07-11 — read aloud behaves

- **Stopping and restarting a reply's audio can't overlap anymore.** Replaying
  the same reply while it was still loading could leave a ghost voice playing
  underneath that no button could stop.
- **Turning off "auto read replies" takes effect immediately.** Queued replies
  waiting to be spoken are dropped the moment you disable it — nothing reads
  aloud later on its own.

## v0.4.31 — 2026-07-10 — renamed sessions show everywhere

- **A session you rename now shows its new title in the Sessions dropdown, not
  just the manager.** The change appears immediately, even while the dropdown
  is open.

_Client-only session-title display; works with any daemon version._

## v0.4.30 — 2026-07-10 — pick a model for every kind of work

- **Fast and deep model rows in profile settings.** Give a profile a cheap
  model for routine work and a strong one for hard problems — each with its
  own reasoning level, and a Clear that falls back to the main model.
- **Providers get their own row with health pills.** Configured providers show
  as pills; a failing Ollama server turns red with the exact error in a
  tooltip instead of a noisy inline message.
- **Reasoning sits next to each model picker**, so model + effort read as one
  setting.
- **Replies show which model produced them** whenever routing (tiers,
  escalation, or fallback) picked something other than the session's model.

## v0.4.29 — 2026-07-10 — the command palette is the shortcut sheet

- **The command palette now doubles as the keyboard-shortcut reference.** Open
  it with Cmd+K to see every action alongside its keys; the separate shortcuts
  modal (Cmd+/) is gone.
- **Act on the current chat or workgroup straight from the palette.** Refresh
  the thread, read the latest reply aloud, and pause or resume — each with its
  own shortcut, shown only where it applies.

## v0.4.28 — 2026-07-10 — download files from the chat

- **Files an assistant attaches to a message are now downloadable.** Click the
  file chip to save it through a native dialog; a toast confirms it saved and
  offers to reveal it in Finder.
- **Attachment chips fit their filename and wrap.** Several files sit in a tidy
  row instead of one stretching across the whole message.

## v0.4.27 — 2026-07-10 — shortcuts open the right panels

- **The command palette now exposes the profile panels you expect from chat or
  Settings.** Tools, Skills, Memory, Notifications, shortcuts, and contextual
  history are available from Cmd+K without depending on which screen is open.
- **Contextual history now opens the right lightweight surface.** In profile
  chats it opens the Sessions dropdown for quick switching; in workgroups it
  opens Task history. The removed sidebar shortcut no longer appears.

_Client-only shortcut and navigation cleanup; works with any daemon version._

## v0.4.26 — 2026-07-09 — rename sessions in the manager

- **Chat sessions can now be renamed from the Manage sessions window.** Double
  click a session title, type a clearer name, then press Enter or click away to
  keep it.
- **Renamed sessions stay local to this desktop client and daemon connection.**
  Clearing the title falls back to the original first-message preview.

_Client-only session aliases; works with any daemon version._

## v0.4.25 — 2026-07-09 — your Markdown stays formatted

- **Messages you send now render Markdown in the chat transcript.** If you type
  a quote, inline code, list, or other supported Markdown in the composer, the
  user bubble shows it formatted instead of as raw punctuation.

_Client-only rendering fix; works with any daemon version._

## v0.4.24 — 2026-07-09 — new OpenRouter profiles start ready

- **New profiles created with OpenRouter now keep the model you picked.**
  After entering an OpenRouter key and model in the desktop create flow,
  Settings and chat now see that model as selected instead of treating the
  profile as incomplete.
- **Adding an OpenRouter model from Settings also selects it immediately,**
  so the provider setup and the active profile model stay in sync.

_Client-side settings fix; no new daemon verbs._

## v0.4.23 — 2026-07-08 — scroll up stays up while a chat streams

- **You can now scroll up during a streaming reply and stay there.** The chat
  no longer yanks you back to the bottom as new tools and text arrive — it only
  auto-follows when you're already at the bottom, and disengages the moment you
  scroll away.
- **"Jump to latest" now appears while a reply is streaming**, so you can drop
  back to the live edge whenever you want.

_Client-only scroll behavior; works with any daemon version._

## v0.4.22 — 2026-07-07 — watch long chats work in real time

- **In-flight chats now show live progress**, not just a "Still working…"
  label. When a turn is running — especially on a remote profile or a chat you
  reopened — the app tails the session's activity so tools, thinking, and the
  partial answer appear as they happen.
- **Removed the redundant floating "syncing…" pill.** The slim sync bar at the
  top already shows when a conversation is refreshing.

_The live progress view reads the in-flight signal and activity log from
alpi v0.10.13+; older daemons still show the reply when the turn finishes._

## v0.4.21 — 2026-07-07 — today's notifications show the clock

- **Notifications from today now show the time of day** (e.g. `4:42 PM`)
  instead of a relative age like "3h" — so you can tell at a glance exactly
  when something landed. Older notifications keep the relative age.

## v0.4.20 — 2026-07-07 — long turns keep their reply

- **A reply no longer vanishes after a very long turn.** When a chat ran for
  many minutes and the live stream hiccuped at the very end, the finished
  answer could disappear, leaving only your message. The completed reply is
  now always loaded, so it stays on screen.
- **"Refresh thread" reliably reloads the current answer** instead of
  occasionally showing nothing — it now always re-reads the latest turn.

_Client-only fixes; work with any daemon — the "Refresh thread" recovery reads
the in-flight signal from alpi v0.10.13+, older daemons simply skip it._

## v0.4.19 — 2026-07-07 — skill files read like a code editor

- **The skill browser now renders files properly.** `SKILL.md` and other
  Markdown files show as formatted text instead of raw markup, and scripts
  and text files get line numbers with horizontal scrolling — so indentation
  stays intact instead of wrapping.
- **Python scripts are syntax-highlighted** right in the viewer: keywords,
  strings, numbers, comments and decorators, no round-trip to an editor.

## v0.4.18 — 2026-07-06 — read aloud sounds like a person

_Spoken scripts need alpi v0.10.16+; older daemons fall back to plain cleanup._

- **Read aloud and auto-read now speak a real script, not raw text.** The
  daemon rewrites each reply as a short spoken summary in the reply's own
  language — emojis, markdown, tables, code and URLs no longer get read out
  loud. Replaying a message reuses the same script instead of recomputing it.
- **Cleaner audio even without the daemon.** The local cleanup now also
  drops emojis, arrows and table pipes, and reads links as just their
  domain — so offline playback stops reciting symbols.

## v0.4.17 — 2026-07-05 — switching connections shows its work

_Frontend-only; works with any daemon version._

- **Switching connections is no longer a leap of faith.** The connection
  pill now reads "connecting…" while the new daemon is being probed, and a
  banner tracks the handoff — "Connecting to office…", then "Connected —
  syncing profiles…" while the lists load.
- **The sidebar never goes dark mid-switch.** Jumping to a connection you
  haven't opened before shows placeholder rows while profiles arrive,
  instead of an empty sidebar that looks disconnected.
- Fast local switches stay silent — the feedback only appears when a switch
  actually takes time.

## v0.4.16 — 2026-07-04 — remote chats open fast, and say so

_Works with older daemons (falls back to a single full fetch); history paging
and exact session classification need alpi v0.10.14+._

- **Opening a conversation paints the newest messages first.** The app now
  fetches the last 60 turns, renders them immediately, and backfills older
  history in the background — instead of downloading the entire transcript
  before showing anything. Your scroll position stays put while history
  fills in above.
- **Loading is no longer silent.** A progress bar under the header and a
  floating "syncing history · 240/1220" pill show when a chat is loading or
  catching up, and a failed load surfaces as an error toast instead of an
  endless skeleton.
- **Remote transcripts travel compressed.** The desktop now negotiates
  WebSocket compression with the daemon — measured ~80% less data on real
  conversations over Tailscale. Older daemons keep working uncompressed.
- **Long chats survive an app restart.** Heavy conversations used to skip the
  local cache entirely; their recent tail is now trimmed to fit, so reopening
  one shows content instantly even before the daemon answers.

## v0.4.15 — 2026-07-03 — no more crying wolf on long-running turns

_Needs alpi v0.10.13+ to show "Still working…"; older daemons just show nothing until the reply lands._

- **Reopening a chat while the agent is still working no longer says
  "Interrupted before final reply."** Long turns — the kind that make dozens
  of tool calls — used to flash that message the moment you came back,
  because the daemon hadn't written a reply yet. It now shows "Still
  working…" instead, and only shows "Interrupted" when a turn was genuinely
  stopped (Stop button, Ctrl+C, or a peer cancelling it).

## v0.4.14 — 2026-07-02 — one cache policy everywhere

_No daemon changes required._

- **Settings sections now track the daemon live.** Email accounts and workgroup
  members refresh themselves when the daemon reports a change, instead of
  waiting for you to reopen the page.
- **Profile data can no longer go permanently stale.** Every cached view now
  revalidates in the background when shown again, so a daemon restart that
  happened while you were elsewhere can't leave the chat header or settings
  showing old values.
- **Forgetting a connection now removes everything it stored locally** —
  cached profiles, workgroup messages, chat history tails, pins and read
  markers — instead of leaving orphaned data behind.
- **All settings caches share one hardened engine** with the same rules for
  stale data, connection switches and out-of-order responses, closing a class
  of subtle races fixed one-by-one until now.

## v0.4.13 — 2026-07-02 — remote connections get fast: pooling + caching

_Works with any recent daemon; the biggest wins need alpi v0.10.11+._

- **Remote requests reuse warm connections.** The app keeps a small pool of
  open sockets per host instead of paying a fresh handshake on every call, so
  bursts like opening Settings feel dramatically snappier over Tailscale.
- **Chats open instantly on revisit.** Session history is cached (including a
  short tail across restarts) and only the new turns are fetched after each
  reply, instead of re-downloading the whole conversation.
- **Profile settings load in one round trip.** Sections wait for the aggregated
  snapshot instead of firing duplicate individual fetches, and slow storage
  sizes load separately so they never hold up the rest of the page.
- **Refresh no longer rebuilds the settings page**, and the sessions list keeps
  its cached entries while revalidating instead of disappearing.

## v0.4.12 — 2026-07-02 — schedule health, steadier connection & profile UI

_Requires alpi v0.10.10+._

- **Each schedule shows its last run.** Hovering a schedule's cron chip now
  reveals when it last ran and whether it succeeded or errored, so a failing job
  is visible without opening it.
- **The connection list no longer dances when you open it.** The current
  connection sorts to the top and the list stays put while it probes, instead of
  reshuffling as each host reports back.
- **Switching profiles over a remote connection no longer flashes the previous
  profile.** The session navigator (and settings panel) clear immediately on
  switch instead of showing the prior profile's data until the new one loads.

## v0.4.11 — 2026-07-01 — daemon knowledge-tool compatibility

_Requires alpi v0.10.9+._

- **Desktop now pins the daemon release that exposes `knowledge` as the durable
  workspace-knowledge tool** and removes the old raw workspace RAG tool names
  from the active contract.

## v0.4.10 — 2026-07-01 — New chat while a turn is still running

_Requires alpi v0.10.6+._

- **"New chat" always opens a fresh chat, even mid-run.** Pressing New chat
  while an answer is still streaming now gives you a blank composer instead of
  dropping you back into the turn that's still working. The earlier turn keeps
  running in the background and stays available in its own session.

## v0.4.9 — 2026-06-30 — long agent turns survive navigation

_Requires alpi v0.10.6+._

- **Switching the active connection no longer cancels in-flight turns.** A long
  agent run (e.g. a research or curation turn) keeps running on its daemon while
  you look at another instance, instead of being killed mid-work.
- **Escape no longer cancels a chat turn.** Esc is for dismissing modals and
  popovers only; use the stop button to interrupt a running turn.
- **The stop button reacts the instant you press it.** It now shows a spinner
  ("Stopping…") right away instead of looking frozen while the turn winds down.
  The turn still stops safely at the next checkpoint, so a long tool call
  finishes before the agent halts.

## v0.4.8 — 2026-06-30 — Visual polish: chat bubbles, notifications & peer replies

_Requires alpi v0.10.6+._

- **Chat bubbles get a subtly cut corner.** Every message bubble — 1:1 chats,
  workgroup messages, and the task / working / done markers — flattens its top
  corner on the sender's side (toward the name + diamond), for a cleaner, more
  directional shape with no tail.
- **Opened notifications recede instead of vanishing — instantly.** An unread
  notification reads in full contrast; the moment you open it (or hit "Mark all
  read") it dims in place like a visited link, with no lag waiting on the
  daemon. The header shows the live unread count, and error / warning
  notifications keep their severity dot whether read or not.
- **A peer @mention reply now matches the workgroup message style** — a bubble
  tinted in that peer's own colour with a header naming it, instead of a
  separate boxed card.

## v0.4.7 — 2026-06-30 — @mention replies render as their own card

_Requires alpi v0.10.6+._

- **When a profile @-mentions another and it answers, the reply shows as a
  distinct "@peer replied" card** — tinted in that peer's own colour, with the
  full reply rendered inline instead of a plain assistant message. The `peer`
  tool-call row stays above it, so you can see who actually answered.

## v0.4.6 — 2026-06-29 — See an MCP server's tools from Settings

_Requires alpi v0.10.5+._

- **Open an MCP server in Settings and see the tools it exposes** — name and
  description for each — instead of only its command and args. The app
  handshakes with the server live (the same way `alpi setup` does), so the
  list reflects what the server actually offers right now, with a brief
  "handshaking…" state while it spins up.
- If the server fails to start (e.g. command not found), the error is shown
  in place rather than an empty list.

## v0.4.5 — 2026-06-29 — Send a notification to chat, or save it as Markdown

_Requires alpi v0.10.1+._

- **New "Send to chat" on any notification** — opens a fresh chat with the
  agent that sent it and pre-loads the notification as a Markdown attachment, so
  you can ask a follow-up with the report already in hand. If that agent lives
  on another connection, the app switches to it for you.
- **New "Download" action** — saves a notification (its title, sender, date,
  and body) as a `.md` file in your Downloads folder, no dialog.
- **Larger notification titles** in the detail view, for quicker scanning.

## v0.4.4 — 2026-06-29 — Settings in one round-trip; bounded remote concurrency

_Requires alpi v0.10.1+._

- **A profile's Settings now load in a single request** instead of six — much
  snappier over a remote connection. Cached settings paint instantly and
  refresh in the background; a section that fails falls back on its own without
  blanking the rest.
- **Per-connection request limit:** the app caps how many requests are in
  flight to any one remote daemon, so opening Settings (or juggling many
  remotes) can't flood a connection. The local daemon and live event streams
  are unaffected.
- **Gentler reconnection to offline remotes:** retries back off from 4s up to
  60s with a little jitter instead of a fixed drumbeat, and stop entirely for a
  connection whose pairing was revoked until you re-pair it.

## v0.4.3 — 2026-06-29 — Lighter event handling, self-healing reconnects

_Requires alpi v0.10.0+._

- **Daemon events flow through one shared listener** instead of several, so
  reconnects and event bursts do less redundant work.
- **Event delivery self-heals:** if the app ever fails to attach its listener
  it retries on its own, instead of going quiet until you navigate away.
- **The local settings screen makes a single network probe** instead of three.

## v0.4.2 — 2026-06-28 — Settings panels load in parallel

_Requires alpi v0.10.0+._

- **Remote settings panels no longer stall behind one slow request.** Each
  field now talks to the daemon independently, so a slow fetch no longer holds
  up the rest — profile and workgroup settings open noticeably faster over a
  remote connection.
- **The sync bar sits in a fixed slot beneath the header** so the page no
  longer jumps when a refresh starts or finishes.
- **Usage and Schedule sections show a "loading…" hint** while they fetch
  instead of appearing empty and popping in a moment later.
- **Switching connection shows "Fetching latest settings…"** for the selected
  profile instead of a misleading "No selection" while the new daemon answers.

## v0.4.1 — 2026-06-28 — Settings stay responsive across connections

_Requires alpi v0.10.0+._

- **Profile settings render from cache immediately, then refresh in the background.**
  Usage, email accounts, paired devices, schedules, storage and workgroup
  members no longer blank out while a remote daemon answers over Tailscale.
- **Settings now shows the same indeterminate sync bar used by chat refreshes**
  while profile/workgroup data is being fetched.
- **Multi-connection settings calls are scoped to the selected daemon.**
  Workgroup lists, creation, member reads, actions, transcript fetches, storage
  and profile file reads now pass the active connection explicitly instead of
  falling back to whichever daemon was globally active.
- **Temporary offline probes keep the last good profile/workgroup cache visible**
  and only clear the view on authentication failure.

## v0.4.0 — 2026-06-26 — Gateways are now Email

_Requires alpi v0.10.0+._

- **Email is its own settings section, below MCP Servers.** Add IMAP and Gmail
  accounts directly — pick the type, fill the form, save. There's no separate
  "Gateways" panel anymore.
- **Each account is a pill labelled by its address.** Click one to edit it,
  test the connection, or remove it; the editor header shows whether the account
  is currently reachable.
- **Chat gateways are gone.** Telegram and Matrix have been removed — alpi
  v0.10 dropped the chat-app integrations entirely.
- **The per-profile "gateway" subsystem toggle is gone.** The daemon no longer
  runs a gateway subsystem, so there's nothing left to switch on or off.
- **Gmail still uses OAuth** — authorize when adding an account; edit its client
  id/secret later without re-authorizing.

## v0.3.87 — 2026-06-26 — chat: a busy chat tells you, instead of cancelling

_Requires alpi v0.9.35+._

- **Sending a message into a chat that's still working no longer cancels the running
  turn.** You get a "a turn is already running" notice; only Stop cancels. The
  in-progress work keeps going and finishes.
- **A chat that errored can be used again immediately** — no more getting stuck on
  "a turn is already running" after a failed turn.

## v0.3.86 — 2026-06-26 — chat: run several conversations in parallel

_Requires alpi v0.9.30+._

- **Start a new chat without interrupting the one already running.** Every chat
  — including separate sessions of the same agent — now streams on its own.
  Kick off a long turn in one, switch away and ask something else in another,
  and both keep working at the same time.
- **A live turn stays in its own chat.** Switching sessions while a reply is
  streaming no longer shows that reply's tool output in the chat you opened; it
  reappears, up to date, when you switch back.
- **Each chat has its own stop control**, and the sidebar marks every agent
  that's currently working.

## v0.3.85 — 2026-06-25 — loading & error states across modals and settings

_Requires alpi v0.9.30+._

- **Browse modals (memory, skills, tools) show a progress bar while loading** and
  a clear error state if the daemon can't be reached — no more blank pane.
- **Settings fields (model, storage, peers, workgroups) surface their own loading
  feedback** and cancel cleanly when you switch profiles, so you never see stale data.

## v0.3.84 — 2026-06-25 — memory + tools: monospace, spec-sheet reading view

_Requires alpi v0.9.30+._

- **Memory files (AGENT / MEMORY / USER) now render as formatted markdown** —
  headings, bold, lists and tables — in a monospace, spec-sheet style, instead
  of raw text.
- **Tool reference descriptions now render in that same monospace style.**

## v0.3.83 — 2026-06-24 — skills modal: consistent chips + source-style file viewer

_Requires alpi v0.9.30+._

- **A skill's tools, platforms and keywords render as consistent monospace
  chips** — alpi's built-in tools first, MCP tools last (shown as
  `server.tool`).
- **Skill files (SKILL.md, scripts, configs) show as monospace source** in
  the viewer, so you read them as code.
- **The file tree is rooted at `files`** instead of repeating the skill name.

## v0.3.82 — 2026-06-24 — notification severity at a glance + tidier reading view

_Requires alpi v0.9.30+._

- **Warning and error notifications stand out.** The list shows a coloured
  dot next to the time, and the open notification shows an error/warning
  chip beside the date.
- **The notification title now has matching top spacing** instead of
  hugging the header.
- **List previews drop emoji** for a cleaner one-line summary — the full
  notification keeps its 🔴🟡🟢 status markers.

## v0.3.81 — 2026-06-24 — report-grade notification reading view

_Requires alpi v0.9.30+._

- **Notifications now render as a clean report.** Long agent summaries get a
  title, section headings and scannable subsection labels, bullet and
  numbered lists, tables that scroll when wide, quotes, code blocks and
  inline emphasis — capped to a comfortable reading width instead of a
  full-bleed wall of text.
- **You can select and copy text from a notification.**

## v0.3.80 — 2026-06-24 — the Schedule panel stays in sync and reports its loading

_Requires alpi v0.9.29+._

- **The Schedule panel updates live.** When another client pauses, resumes
  or removes a schedule on the daemon you have open, the list refreshes
  on its own instead of waiting for you to switch profile or reopen the
  panel.
- **The "fetching latest settings" bar now also reflects the Schedule
  panel.** Following v0.3.79's pass over usage, devices and gateways, the
  schedule list is the last Settings section whose loading state lights
  up the indicator.

## v0.3.79 — 2026-06-23 — the rest of Settings reads and writes only the daemon you've selected

_Requires alpi v0.9.29+._

- **Every Settings panel now targets the daemon the panel is showing.** Following
  schedules in v0.3.76, the rest of the surface — usage, profile memory, devices
  and gateways — reads and edits only the selected daemon when two paired daemons
  share a profile name. Late results from a previously selected daemon no longer
  leak in, and each save, key change or removal lands on the right one.
- **Gmail authorization stays on the daemon and attempt that started it.**
  Switching daemons mid-flow can no longer let a late "authorized" event drive
  the wrong daemon; the whole consent flow — including the paste-the-callback-URL
  fallback — is pinned to the one connection that began it.
- **The "fetching latest settings" bar reflects each panel.** Usage, devices and
  gateways now report their own loading, so the indicator is accurate while a
  panel refreshes against the chosen daemon.

## v0.3.78 — 2026-06-23 — scheduled-job failure notifications name the schedule and the reason

_Requires alpi v0.9.29+._

- **A failed scheduled job's native notification now says which schedule failed
  and why.** It uses the job's name and the enriched failure reason (the error,
  or "agent timed out" with the timeout) from the daemon's `schedule.failed`
  event, instead of the cryptic job id and a bare one-liner.

## v0.3.77 — 2026-06-23 — Fast Refresh restored in the notifications view

_Requires alpi v0.9.27+._

- **Fast Refresh works again when editing the notifications view.** A
  non-component helper exported alongside the modal was forcing Vite to
  full-reload the page on every change during development; the helper now
  lives in its own module so edits hot-apply in place.

## v0.3.76 — 2026-06-22 — scheduler errors visible; schedules respect the chosen daemon; profile-name traversal closed

_Requires alpi v0.9.27+._

- **Scheduler errors no longer disappear.** When alpi cannot read its
  `jobs.json` (corrupt file, parse failure), the Schedule panel now
  shows the daemon's exact error instead of pretending the list is
  empty.
- **Schedules respect the chosen daemon.** When two paired daemons share
  a profile name (e.g. `default` on home + work), the schedule list and
  every fire/pause/delete now target the daemon the panel is showing,
  not whichever connection happened to be active.
- **Profile names accept dots and reject `..` everywhere.** The
  new-profile dialog matches the daemon's contract — `build.debug`,
  `a1`, single-character names all pass; `foo..bar` and any other path-
  traversal vector is refused with the same rule the daemon enforces.

## v0.3.75 — 2026-06-20 — attach & save files on Windows and Linux

_Requires alpi v0.9.19+._

- **Attaching files now works on Windows and Linux.** The attach button and the
  workspace picker used a macOS-only file dialog and did nothing elsewhere; they
  now open the native picker on every platform.
- **"Reveal in folder" and "Save a copy" work cross-platform too** — Explorer on
  Windows, the file manager on Linux, Finder on macOS.

## v0.3.74 — 2026-06-19 — reliable reconnect after a daemon restart

_Requires alpi v0.9.19+._

- **The app no longer thrashes after the daemon restarts.** It now marks a
  connection "online" only once the daemon actually replies (not the instant
  the socket opens), and a transient error no longer triggers reload storms —
  so a restart settles cleanly instead of looping.
- **Starting the daemon from the app uses the installed supervisor** (launchd /
  systemd) instead of spawning a competing foreground process, and waits for the
  daemon to actually answer — not just a pidfile — before reporting it started.

## v0.3.73 — 2026-06-19 — skills explorer + unified panels

_Requires alpi v0.9.18+._

- **New Skills explorer.** Browse every skill on a profile: read its SKILL.md,
  see at a glance whether it's active or inactive (and why), check its
  requirements, tools and keywords, and open its files (scripts, references) —
  all read-only. Secret files stay locked.
- **Tools, Skills, Memory and Notifications now share one layout.** The same
  two-pane shell, search, headers and sizing across all four; the window grows
  with your screen instead of staying fixed.
- **Cleaner detail headers.** Skills and Tools read as a `category/name` path,
  disabled tools are dimmed, and a notification shows its `connection/profile · time`.

## v0.3.72 — 2026-06-18 — real context window in the header

_Requires alpi v0.9.17+._

- **The chat header shows the model's real context window.** It always read
  200K; it now reflects the model's actual limit (e.g. 1M for the latest
  models).

## v0.3.71 — 2026-06-18 — notification titles

_Requires alpi v0.9.16+._

- **Notifications show their title.** When a notification has a title it leads
  the push as its headline (with the body below), heads the inbox row above a
  two-line body preview, and sits as a bold heading above the body in the
  detail. Untitled ones derive a headline from the body's first sentence so the
  inbox stays scannable.
- **The detail header lines up with the search box** — same height and a
  matching bottom divider.

## v0.3.70 — 2026-06-17 — auto-read speaks the new reply

_Requires alpi v0.9.15+._

- **Auto-read speaks the reply that was just generated, not the previous one.**
  On a fast turn the spoken text could lag a beat behind the saved history and
  read the prior message; it now reads from the freshly streamed reply.

## v0.3.69 — 2026-06-17 — a dropped connection no longer hijacks the app

_Requires alpi v0.9.15+._

- **A disconnected background daemon no longer yanks you to it.** A "daemon
  disconnected" alert used to, on the next window focus, switch you to that
  (often dead) connection and surface its connection error — even one you
  weren't using. Disconnect alerts now fire only for the connection you're
  actively using, and a settings/notification deep-link never switches the
  active connection.

## v0.3.68 — 2026-06-17 — read notifications aloud

_Requires alpi v0.9.15+._

- **Read a notification aloud** — the notification detail gets a read-aloud
  button next to Copy, with live audio bars while it plays (tap to stop). It
  uses the profile's configured voice.
- **Notification text now renders like a chat message** — same size and full
  Markdown (tables, code blocks, lists, links) instead of a smaller, plainer
  style.
- **The inbox is grouped by date** — Today / Yesterday / This week … like
  sessions, so recent alerts are easy to scan.
- **The detail header shows the source connection**, matches the list's
  lowercase styling, and stays pinned while you scroll a long notification.
- **Per-connection profile data loads from the right daemon** — a paired
  connection's voice (and other profile details) no longer falls back to the
  active connection's.

## v0.3.67 — 2026-06-17 — interrupted turns are marked

_Requires alpi v0.9.14+._

- **An interrupted message no longer looks like it's still loading.** A turn
  that never got a reply now shows a subtle "Interrupted before final reply"
  instead of appearing as if a response is still on its way.

## v0.3.66 — 2026-06-17 — tidier chat header

_Requires alpi v0.9.8+._

- **Header actions moved into a "⋯" menu** — Profile settings, Pause, Auto-read
  replies (with an on/off toggle), Skills, Memory, Tools and Refresh thread now
  live in one menu instead of a row of buttons. Sessions and the live audio
  indicator stay in the bar. Workgroups get the same menu.
- **New session** is the top row of the Sessions dropdown (⌘N) — and you can
  start one even from a profile with no sessions yet.
- **Popovers toggle properly** — clicking a menu or dropdown button again closes
  it instead of flickering back open (fixed across the app).

## v0.3.65 — 2026-06-16 — generated images render as attachments

_Requires alpi v0.9.8+._

- **Images an agent generates now render as real attachments** — a large inline
  preview you can click to zoom or download, instead of being flattened into the
  message text. A produced photo shows reliably (no more occasional blank), and
  several images lay out in a simple grid.
- **A preview that fails to load once is no longer stuck for the whole session.**
  A transient read failure (for example right after the daemon restarts) used to
  stay blank until you reloaded the app; now it can recover when the message
  remounts (e.g. navigating back to the chat).

## v0.3.64 — 2026-06-16 — reasoning reads in execution order

_Requires alpi v0.9.8+._

- **Thinking and tools now interleave in the order they happened** — think →
  search → think → read → answer, instead of stacking all the reasoning above
  the tools. Each earlier thinking step collapses to a one-line "Thought for Ns"
  you can expand, and the steps sit together as one tight timeline.
- **Calmer live thinking** — while the agent works you see a single
  "thinking · Ns" line with its latest thought; click to open the full trace.
  The shimmer placeholder is gone and the reasoning window no longer takes over
  the screen.
- **Screen readers** now announce a grouped tool row as expandable, with its
  expanded/collapsed state.

## v0.3.63 — 2026-06-15 — pause a profile

_Requires alpi v0.9.8+._

- **Pause a profile** from its chat header (or the sidebar's right-click menu),
  the same way you pause a workgroup. A paused profile drops to the bottom of
  the sidebar (dimmed), is never the new-chat default, and opens read-only — you
  can read the history, but the composer is disabled until you resume.
- **Quieter "thinking" indicator** — dropped the bouncing dots next to the
  label, in both the reasoning trace and the pending-reply placeholder.

## v0.3.62 — 2026-06-15 — reasoning trace, livelier loading, cleaner switch

_Requires alpi v0.9.7+._

- **Redesigned the reasoning ("thinking") trace.** While the agent reasons you
  get a live, auto-scrolling window; when it's done it collapses to a
  "Thought for Ns" you can expand. A page-long thought is capped to half the
  screen and scrolls instead of burying the conversation.
- **Livelier loading placeholders** — both opening a conversation and waiting
  on a reply now animate instead of sitting static.
- **Switching connections opens a new chat** instead of reopening the last
  profile you were on — the switch is instant and carries no stale context.
- **Cleaner "Thought" on older sessions** — no more "Thought for 0s" when the
  duration wasn't recorded.
- **The Copy tooltip in a notification no longer shows in ALL-CAPS.**

## v0.3.61 — 2026-06-15 — connections recover on their own

_Requires alpi v0.9.7+._

- **A dropped connection now reconnects by itself.** When the daemon went away,
  the connection got stuck on "offline · retrying…" until you clicked retry or
  reopened the app — the "retrying" was only a label. It now genuinely re-probes
  every few seconds and flips back online the moment the daemon is reachable.
- **A brief daemon hiccup — or the warmup right after a restart — no longer
  flaps the connection offline.** The local probe is more tolerant (one retry,
  a longer timeout), so a busy-but-alive daemon stays shown as online instead of
  blinking offline↔online.

## v0.3.60 — 2026-06-14 — update a daemon in place

_Requires alpi v0.9.6+._

- **"Update alpi"** in Settings → Service upgrades the daemon to the latest
  release and restarts it (no-op + a clear note on image-pinned Docker installs).
- **An "update" badge** marks any connection running behind the latest version.

## v0.3.59 — 2026-06-13 — notifications across every connection

- **Background daemons can reach you now.** You get native notifications from
  every connected daemon, not just the active one — switch away from a daemon
  and you'll still hear when it needs you.
- **One notifications inbox for all connections**, each item tagged with its
  daemon. Read, open, or clear any of them from a single list.
- **The unread count covers every connection**, so the bell reflects all your
  daemons at a glance.
- **Dropped the confusing source tag** (`send msg` / `schedule`) from the list
  and detail — it showed an internal delivery detail, not anything useful.
- **Click a notification to land on it** — the app switches to the originating
  connection and opens the right place.

## v0.3.58 — 2026-06-13 — clearer schedule view

_Titles require alpi v0.9.4+._

- **Job titles.** The schedule list shows a job's title when it has one, instead
  of the raw prompt or `python3 …` command. Without a title it still shows the
  prompt.
- **Hover the title** to see the full underlying prompt or `python3 …` command
  in a wide tooltip.
- **Distinct icon actions** — Run (▶), Enable/Disable (power), Delete — always
  visible with tooltips, instead of text links that only appeared on hover.
- **Cleaner four-column row** — id · schedule · title · actions — and the
  schedule chip drops the redundant "cron" label.

## v0.3.57 — 2026-06-12 — auto-read agent voices

_Requires alpi v0.9.1+._

- **Auto-read replies (per profile)** — turn it on in Settings → Voice and the
  app speaks each agent reply aloud as it lands. Your own messages are never
  read.
- **Auto-read messages (per workgroup)** — the hub can have agents' automatic
  messages read aloud; your directives are never read.
- **Animated sound-wave in the chat header** whenever a reply is being read
  aloud (auto-read or a manual *Read aloud*) — tap it to stop the current read.

## v0.3.56 — 2026-06-12 — robust startup: no blank screens, no duplicate windows

- **No more blank screen on launch** — a startup crash introduced in v0.3.55 is
  fixed, and an unexpected error now shows a recoverable screen with a Reload
  button instead of a dead window.
- **Only ever one Alpi window** — launching the app again (or after an update)
  now focuses the existing window instead of opening duplicates. Fixes the
  multiple-windows behaviour seen on Windows.
- **First-run connection guard** — if there's no daemon running and no
  connection set up yet, the Connection panel opens and stays put until you add
  one, so the app never sits empty with nothing to do.

## v0.3.55 — 2026-06-12 — sidebar + modal fixes

- **No more stray "Show less"** in the sidebar when all your alpis already fit.
- **The profile right-click menu actually works.** "Open settings" and
  "Delete profile…" now open the right profile (before they silently did
  nothing); delete removes the row immediately, shows a toast, and restores it
  if the daemon call fails.
- **No right-click menu on connections you don't administer** — it would only
  have shown "Pin", which already lives on the row.
- **The Connection window closes with Esc**, like every other modal.

## v0.3.54 — 2026-06-12 — budget editor is USD-only

- **The profile budget is now just a daily USD cap (or unlimited)** — the
  token-cap option is gone, matching the simplified budget model.

## v0.3.53 — 2026-06-11 — chat fixes: no double message, calmer scroll, kept formatting

- **Your message no longer shows up twice** while the reply is still streaming.
- **The chat follows the reply as it streams** and snaps to the latest when you
  send — scroll up any time to stop following, send again to re-engage.
- **Multi-line messages and bullet lists keep their formatting** in the bubble
  instead of collapsing onto one line.

## v0.3.52 — 2026-06-11 — drafts that survive, smoother modals, less friction

- **Your unsent text is never lost.** Drafts persist per chat and workgroup when
  you switch views or restart the app, and clear once sent.
- **Copy code with one click.** Code blocks now show a copy button on hover.
- **Every modal, panel and tooltip animates** consistently — and respects your
  system's reduced-motion setting.
- **The window remembers its size and position** between launches.
- **A keyboard shortcuts sheet** — press ⌘/ (or find it in the command palette).
- **Keep typing while reconnecting** in a workgroup — only sending waits.
- **Closing a dialog returns focus** to where you were, for keyboard users.
- Long sidebar names no longer clip their descenders (g, y, p).

## v0.3.51 — 2026-06-10 — animations are back, text zoom, calmer shortcuts

Requires alpi v0.8.18+.

- **Every micro-animation works again.** A broken design token had silently
  disabled all transitions and pop-ins since v0.3.29 — hovers, tooltips and
  panels now ease the way they were designed to.
- **Zoom the whole UI** with ⌘+ / ⌘- (and ⌘0 to reset), between 70% and 150%,
  remembered across launches.
- **⌘⇧A always brings Alpi to the front.** It no longer hides the window when
  the app is visible but unfocused, and the tray menu drops the Open/Hide
  toggle for a plain "Open Alpi". Closing the window still keeps Alpi in the
  menu bar.
- **Usage chart polish:** the day tooltip is properly centered over its bar,
  and days with no activity no longer show an empty tooltip.

## v0.3.50 — 2026-06-10 — saving settings keeps you connected

Requires alpi v0.8.18+.

- **Gateways, subsystem toggles and the ALP port no longer restart the
  daemon.** The daemon applies them in place within seconds (toasts now say
  "applying") — your chat, your peers and other machines stay connected while
  you change settings. Address and pairing-port changes still restart, as they
  rebind the connection you're on.

## v0.3.49 — 2026-06-10 — stays responsive when the daemon dies

Requires alpi v0.8.17+.

- **The app no longer freezes when the daemon stops or restarts.** Every daemon
  call runs off the main thread now — a dead daemon means a banner and a quick
  reconnect, not a locked-up window.
- **Reconnecting is calm.** Catching up after a restart is one quiet refresh
  instead of replaying every missed event against a cold daemon.
- **Background workgroups stop stealing your UI.** Activity in a workgroup you
  aren't viewing just lights its sidebar badge — no global reloads, no
  transcript fetches, no disk writes until you open it.
- **Long transcripts render lighter.** Messages re-render only when their
  content changes, and post bursts coalesce their disk writes.
- **Offline is detected fast and probed with backoff** — pollers pause while
  the daemon is down and resume on the first sign of life.

## v0.3.48 — 2026-06-10 — tools panel without the "Other" pile

Requires alpi v0.8.16+.

- **Every tool shows under a meaningful group.** The dozen tools that piled up
  in "Other" (semantic search, notify, workgroup posting…) now appear under
  Workspace, Memory, Comms, Agent and Collab.

## v0.3.47 — 2026-06-10 — notifications always reach you

Requires alpi v0.8.14+.

- **Notifications no longer get swallowed.** When the agent notifies you — a
  reminder, an alert, a finished task — the banner now shows even if you're
  looking at that very chat. Before, it was silently suppressed.
- **Alerts are colour-coded.** Notifications carry a type: `error` shows a red
  badge, `warning` an amber one, `info` stays neutral.

## v0.3.46 — 2026-06-09 — usage chart in Settings

Requires alpi v0.8.12+.

- **A Usage section charts your last 14 days of token activity.** In a profile's
  Settings (after Overview) and a workgroup's (after Budget): today's cost,
  input/output tokens, a per-day bar split input vs output, and the 14-day total
  with cost. Hover a day for its breakdown. Works for free models too — the bars
  track token volume, so a $0 model still shows real usage.
- **Cost stays front and center in dollars** — today's spend (matching your daily
  budget), the 14-day total, and for profiles the daily cap with how much is
  left. Workgroups show the daily average instead.

## v0.3.45 — 2026-06-09 — reasoning is its own collapsible block

Requires alpi v0.8.8+.

- **The agent's reasoning is now a collapsible block, not a blob.** While it
  thinks you see "Reasoning…"; once it answers it collapses to "Reasoned for 12s"
  (click to expand), split into paragraphs. It no longer vanishes when the final
  answer arrives.
- **Tables read cleanly again.** Body rows use the chat-panel background (only the
  header is shaded), instead of a grey fill.

## v0.3.44 — 2026-06-09 — image previews land in the conversation

Requires alpi v0.8.7+.

- **Images preview inline in the conversation.** Both the images you attach and
  the ones an agent generates show their thumbnail in the thread — not only while
  composing, and not as a bare filename in history.
- **No duplicate when you re-edit.** Editing a sent message and pressing enter no
  longer leaves the old copy beside the new one.
- **Tidier image captions.** The caption under an image stays on a single line.
- **Cleaner replies.** The redundant file path an agent sometimes printed under a
  saved image is hidden — the attachment already carries it.

## v0.3.43 — 2026-06-08 — files an agent makes show up as attachments

Requires alpi v0.8.6+.

- **Generated files arrive as attachments.** An image an agent produces previews
  inline (full-size, click to enlarge); other files — PDF, spreadsheet, doc —
  show as a labelled attachment, even when the agent replies with no text.
- **Cleaner tool output.** A step that produced a file shows a compact
  "Generated · name" line instead of the raw result blob.

## v0.3.42 — 2026-06-07 — images show inline in chat

Requires alpi v0.7.2+.

- **Images now appear in the conversation.** When an agent produces an image, it
  renders right in the reply as a captioned card instead of just a file path.
- **Click to enlarge.** Open any chat image full-size in a lightbox; close with
  Esc or by clicking outside.
- **Download (macOS).** Save a copy of an image from its caption or the lightbox.

## v0.3.41 — 2026-06-06 — model picker stops sticking to a stale override

Requires alpi v0.7.2+.

- **The model picker no longer keeps a stale choice.** When a profile's model
  changes, the per-message override resets — so you won't keep silently sending
  a model you picked earlier (which could, e.g., break image input on a profile
  that's since switched to a vision model).
- **Clearer when you're overriding.** The model control now highlights when the
  active model is an override, not the profile's configured default.

## v0.3.40 — 2026-06-04 — consistent iconography

Requires alpi v0.7.2+.

- **One icon set.** Every glyph now shares the same weight and grid, so
  toolbars, menus, and settings read evenly instead of mixing thin and heavy
  lines.
- **Clearer labels.** Model shows a sparkle, skills a blocks glyph, tools a
  wrench, memory a chip, and auto-theme a sun/moon — each easier to tell apart.
  Remote daemons use a server icon, local ones a chip.
- **Stop button fixed.** The stop-generation square is centered and sized to
  match the surrounding controls.

## v0.3.39 — 2026-06-03 — attach files to chat

Requires alpi v0.7.2+.

- **Attach files.** A paperclip next to Send opens a native file picker, and
  you can drag files straight onto the window. Images, PDFs, and text files
  show as cards (icon + name + size) you can remove before sending; the model
  reads them.

## v0.3.38 — 2026-06-03 — tables & code in messages

Requires alpi v0.7.1+.

- **Tables and code blocks render now.** Markdown tables show as clean tables
  (subtle header, aligned columns, row separators) instead of flattened text,
  and fenced code blocks get a language label and their own framed block.
- **Tidier profile header.** Dropped the redundant per-session cost that sat
  between the token and budget meters — the budget meter already shows spend.
- **A workgroup you just created is no longer flagged unread**, and the
  sidebar's unread dot sits consistently aligned.

## v0.3.37 — 2026-06-03 — one accessible address

Requires alpi v0.7.1+.

- **Simpler network settings.** Set one accessible address in Service; the ALP
  and Devices sections now show just their ports, each tagged with the detected
  network type (`tailscale:` / `lan:` / `tcp:`). Saving an address or a port
  reliably restarts the daemon and tells you if the restart didn't take, and
  warns when an address would expose the daemon on every interface.
- **Consistent labels.** Section labels across the sidebar, the pipeline bar,
  and settings now share one typographic style.

## v0.3.36 — 2026-06-03 — cleaner pipeline strip

Requires alpi v0.6.35+.

- **Quieter pipeline strip.** Upcoming stages now show just their name (no
  hollow circle), the active stage is a pulsing dot in the hub's accent, and
  done stages keep the green check — only a blocked stage gets a filled pill.

## v0.3.35 — 2026-06-03 — pipeline at a glance

Requires alpi v0.6.35+.

- **Pipeline strip under the header.** A workgroup with a pipeline now shows its
  stages as a row of chips — done, current, blocked, or pending — so you can see
  where the work stands without scrolling the transcript.
- **Jump to a stage.** Click a stage chip to jump straight to that phase's
  message in the transcript.
- **Calmer status banners.** Blocked and paused banners sit just below the header
  with a single, consistent style.

## v0.3.34 — 2026-06-02 — blocked workgroups show it, quieter notifications

Requires alpi v0.6.35+.

- **A blocked workgroup shows it.** When a workgroup's pipeline halts (a `#done
  BLOCKED · …` close), the workgroup view shows a banner with the phase + reason
  instead of looking idle.
- **No banner for the view you're looking at.** A workgroup `#done` or an agent
  message no longer fires a native notification when you're already focused on
  that workgroup or chat — only when it's in the background.

## v0.3.33 — 2026-06-02 — assign a workgroup pipeline

Requires alpi v0.6.32+.

- **Assign a pipeline to a workgroup.** Workgroup settings has a Pipeline
  section: add, remove, and reorder (`◀ ▶`) the ordered stage chips the hub
  runs (`intake → content → build → qa`), then Save. The create dialog takes a
  pipeline field too. Empty = a normal deliberation workgroup.
- **Section descriptions read inline.** Each settings heading shows its short
  description beside the title instead of behind a `?` tooltip.

## v0.3.32 — 2026-05-29 — task history reads skips correctly

- **Skips read correctly.** One member passing on a round no longer
  marks the whole task as skipped or counts it resolved — the task
  stays active until the hub closes it.
- **No phantom tasks.** A message that both opens and closes a task is
  shown as plain text instead of a stray entry in the history.
- **Cleaner working indicator.** Active tasks show a single pulsing dot
  — task list, header, and `#working` posts — so tasks read as just
  working, done, or skipped.

## v0.3.31 — 2026-05-29 — task slugs, denied tools, profile bio tooltips

- **Composer enforces `#task #<slug>`.** Workgroup composer validates
  as you type: the Send button stays disabled until a valid `#<slug>`
  follows, with a warning line showing the expected shape. `#task`
  without a slug is no longer treated as a task anywhere in the UI —
  parser and `findLatestTask` reject them in lockstep with the new
  alpi protocol gate. `TasksButton` reads the slug straight from the
  post; the `slugifyTitle` fallback is gone.
- **Denied tools shown muted.** Tools blocked by `tools.deny` in the
  profile's `config.yaml` now show up struck-through with a `denied`
  tag in the tools panel, with a detail-view banner explaining the
  agent can't see them. Previously every registered tool looked
  available regardless.
- **Profile bios on hover.** Hovering a profile's diamond reveals
  its `public_bio` — sidebar rows, workgroup chat header (hub),
  profile chat header title, profile settings hero, and workgroup
  speaker rows. Bios escape the sidebar's scroll container via a
  portaled tooltip so long text doesn't get clipped.
- **DiamondStack pulses while working.** Workgroup sidebar rows in
  the `working` state now pulse the stacked diamond (front + back,
  staggered) instead of swapping to a single pulsing diamond — the
  stack identity stays consistent across states.

## v0.3.30 — 2026-05-29 — workgroup transcript polish

- `#task` posts with a `#slug` (e.g. `#task #onboarding-friction-top3 ...`)
  show the slug bolded inline; the same slug feeds the task navigator
  caption.
- `#done`, `#working`, `#skip` cards render the full post body in
  markdown — paragraphs, lists, bold — instead of just the first line.
- Stale `#working` posts (superseded by a later message from the same
  peer **or** by a `#done`/`#skip` closing the task) collapse to a `WORK`
  badge with a static dot. Active `#working` shows the hub-colored
  diamond pulsing.
- `TASK` cards now tint with the hub color (same treatment as `DONE`).
- Sidebar workgroup rows lose the hash glyph in favour of a small
  stacked diamond in the hub color; `#name` label stays mono and one
  size below the profile label so the two columns finally line up.

## v0.3.29 — 2026-05-28 — restart daemon button + approval label cleanup

- New **Restart daemon** row in `Settings → Service` (admin-only).
  Typed-confirm modal — same pattern as delete profile, expects the
  word `restart`. The host SIGTERMs itself; launchd / systemd respawn.
- Approval modal eyebrow renamed `SANDBOX` → `ALERT` in danger red,
  so the label matches what users actually read.

## v0.3.28 — 2026-05-28 — workgroup `#task` shows the full briefing

The task card in a workgroup transcript was showing only the headline.
The body (context, role asks, deliverable) was dropped on the floor.

- `#task` cards now render the full briefing under the title with
  block-level Markdown — paragraphs, lists, emphasis — matching
  regular workgroup posts.
- `parseTaskOpen` moved to `lib/workgroup-tasks.js` so it has unit
  coverage; previously it lived inline in the view with none.

## v0.3.27 — 2026-05-28 — per-device profile scope pair modal

Pair modal restricts a non-admin device to a subset of profiles and
auto-revokes the placeholder token if the admin cancels or closes the
modal before pairing completes.

- **Profiles access dropdown** (`All profiles` / `Restrict to…`) with
  filter + checkbox rows per local profile, accent diamond, mono
  name. Built on the design system: `Dropdown`, `Field`, `Diamond`,
  plus new `Checkbox` / `Radio` primitives (inline check SVG;
  CSS-only sizing — no inline `style`).
- **Pair button is disabled** when **Restrict** is selected with zero
  profiles — empty selection would land at the daemon as `[]`, which
  means unrestricted. The form prevents that state from leaving the
  client.
- **Cancel / close auto-revokes the pending token** via an unmount
  cleanup, and the daemon prunes 24h-old `pending` rows that never
  paired as belt-and-braces.
- **Admin banner** uses the new `Checkbox` primitive + caption + `?`
  tooltip for the rationale.
- Wires `devices_set_profiles` on top of `host.devices.set_profiles`.
  Pairs with alpi 0.6.28; older daemons ignore the scope param.

## v0.3.26 — 2026-05-27 — peers panel refreshes on every action

The peers dropdown no longer keeps showing a stale peer after you
remove it, and pending invites disappear the moment you discard them.

- Add / remove / accept / discard now force a refresh of the profile
  detail cache instead of relying solely on the daemon push event.
  Even if the event arrives late or is dropped over a flaky remote
  connection, the dropdown reflects the daemon state immediately.
- Pairs with the alpi 0.6.24 local peer routing fix; ensure both
  upgrade together.

## v0.3.25 — 2026-05-27 — storage panel covers the full profile

Profile → Storage now shows where your disk is actually going,
not just sessions / audio / logs / schedule / workgroups.

- Six new rows with hover scope tooltip: **skills**, **memories**,
  **rag** (workspace embeddings — often the largest by far),
  **outputs** (notifications inbox), **gateway** (telegram/email/matrix
  chat sessions) and **mentions** (@-mention threads from ALP peers).
- Requires alpi ≥ 0.6.21.

## v0.3.24 — 2026-05-27 — notifications get search + undo delete

Cleaner inbox modal: live local search, and individual notifications
can be removed straight from the row with a 5-second undo.

- Local search bar above the list filters by body, title, profile,
  source and severity.
- Hover a row → the timestamp swaps to a discreet × close. Click
  removes the notification instantly and shows a toast with **Undo**
  for 5s; the backend delete fires after that.
- Dropped the red bullet next to unread rows — the bold body already
  communicates unread.
- Requires alpi ≥ 0.6.20 (uses the new `host.outputs.delete`).

## v0.3.23 — 2026-05-27 — ask_user clarification modal (UX.1)

When the agent calls ``ask_user`` on the daemon, desktop pops a
native modal with one button per choice instead of asking in chat
text. Pairs with the matching mobile sheet and the TUI inline
prompt.

- New ``ClarificationModal``: question + per-choice buttons (with
  optional description), Cancel, and an "Other…" affordance that
  swaps in a text input when the user wants to answer outside the
  enumerated set.
- Same event/queue plumbing as the approval modal: subscribes to
  ``clarification.request``/``clarification.resolved`` on the live
  stream, calls ``host.clarification.pending`` on connection switch
  for cold-start recovery, dedupes by ``request_id``.
- Two new Tauri commands — ``clarification_respond`` and
  ``clarification_pending`` — forward to the daemon RPCs of the same
  name.

Requires alpi ≥ 0.6.18.

## v0.3.22 — 2026-05-26 — Manage Sessions

The Sessions popover in the chat header gains a
``Manage sessions →`` footer link that opens a full session
inbox: every chat thread on the profile with activity, turns,
and disk size, filter chips, sort, and bulk delete behind a
typed-confirm.

- Filter chips: ``All``, ``≥ 30 days``, ``≥ 90 days``,
  ``< 3 turns``. Sort dropdown: size / activity / turns /
  created. Default sort = size.
- The active session is locked. Its checkbox is disabled and
  the row carries a ``◆ current session`` marker.
- Bulk select with ``⌘A`` (visible rows) or ``Shift+click`` for
  range. Header CTA swaps from ``Close`` to ``Cancel ▸ Delete N``
  (red) once anything is selected; footer shows
  ``Selected N · XX KB to free``.
- The confirm modal uses typed mode (``Type DELETE to confirm``)
  with the freed-bytes figure and an irreversible warning.
- Each row's size now counts both the session file and its
  per-turn replay sidecar, so the freed estimate matches what
  the disk actually loses.

Requires alpi ≥ 0.6.13.

## v0.3.21 — 2026-05-26 — drop the TTS autoplay toggle

Audio playback already lives on each message bubble. The separate
autoplay row in profile settings was redundant and only made sense
when the daemon was the player — now it's gone.

- Profile → Voice loses the **Autoplay** row. Voice picker + Test
  stay; everything else about audio delivery is on the message
  itself.
- The ``voice_autoplay`` Tauri command is gone. Older builds
  pinned against the new daemon get ``method-not-found`` and
  surface it as a normal toast, no crash.

Requires alpi ≥ 0.6.12.

## v0.3.20 — 2026-05-25 — Notifications inbox replaces Activity

The sidebar gets a bell — a persistent inbox of proactive
messages from every profile on the active connection. Same
surface, same rows as the mobile screen: every ``send_message``
and every schedule failure files a durable row you can open
later instead of catching it once on the OS notification tray.
Requires alpi ≥ 0.6.11.

- New ``Notifications`` modal — master-detail layout. Left
  column lists rows across every profile on the active
  connection (profile diamond + ``@name · source · relative
  time`` + body preview); right pane shows the full body with
  markdown, ``Open schedule`` / ``Open chat`` contextual action,
  and ``Copy``. ``Mark all read`` in the header.
- Bell button next to ``Settings`` in the sidebar footer, with a
  live unread badge and ``⌘O`` hotkey. Tooltip reads
  ``Notifications · N unread · ⌘O``.
- The macOS tray now mirrors unread outputs too: the tray icon
  switches to the attention variant, the menu shows
  ``Notifications (N)``, and the Dock badge carries the unread
  count. Updates still keep their own restart action in the same
  menu.
- Opening a row marks it read; ``Mark all read`` clears every
  ``unread`` across the active connection's profiles via
  ``host.outputs.mark_all_read``. List, detail and the bell
  badge re-fetch together after any mark/clear, so siblings
  don't drift.
- Native notifications now deep-link to the persisted row.
  ``agent.message`` and ``schedule.failed`` honour the daemon's
  ``deep_link`` (``/outputs/<profile>/<id>``) — clicking the
  banner opens the modal with that exact row selected, instead
  of dumping you into a chat or the schedule list. Older daemons
  fall back to the previous deep-link targets.
- Refresh-on-event: the modal and bell listen for the daemon's
  ``output.created`` / ``output.updated`` events and re-fetch
  without polling.

## v0.3.19 — 2026-05-25 — pair-with-role UI + role-aware gating

Surfaces the v0.6.10 ``admin / member`` device roles. Requires
alpi ≥ 0.6.10.

- Pair modal in Settings → Devices gains a **Grant admin
  access** checkbox under the label field, default off. The
  device is minted as ``member`` and promoted to ``admin``
  inline (``devices_promote``) if the checkbox is on when you
  hit Pair. The success toast reflects the final role.
- Device detail popover now shows the role as a chip with a
  **Promote to admin** / **Demote to member** button. Both
  call the new ``host.devices.promote`` / ``host.devices.demote``
  endpoints. Buttons gated by the active connection's role.
- ``+ Add device`` is hidden when the active connection's role
  is ``member`` — daemon would refuse anyway, but the UI
  shouldn't pretend to offer the action. Same for Revoke.
- New ``useActiveRole()`` hook reads the role from
  ``host_connections()`` and refreshes on the existing
  ``connection-status`` event. Cached in Rust per-connection
  alongside ``alpi_version``; sourced from the ``role`` field
  the daemon added to ``host.version``.
- Two new Tauri commands ``devices_promote`` and
  ``devices_demote`` wire through to the daemon via the normal
  host plane — admin WS clients can promote / demote remote
  devices too (the daemon enforces ``_ADMIN_METHODS``). Cached
  role on the affected device's desktop refreshes on next probe
  (~30 s); not a security gap since the daemon rejects regardless.
- **Settings → Devices** section used to be hidden whenever
  the active connection was remote (legacy "local-only" rule).
  Now it shows up for any admin connection — local Unix socket
  OR remote WS with ``role=admin``. Network sub-section
  (``host.network.*``) stays local-only since the daemon never
  unlocks those over WS.
- **Sidebar gating**: the ``+`` buttons for new profile and new
  workgroup, plus the **Delete profile** action in Settings,
  are now hidden for member-role connections. The daemon
  would refuse anyway, but the UI shouldn't pretend.
  Member-visible copy still mentions that this only gates the
  host control plane — the agent's own tools remain reachable
  via ``host.chat.send``.
- **Keyboard shortcuts and command palette** also stop offering
  *New profile* / *New workgroup* when the active connection is
  member. Both ``useWindowChrome`` and ``useCommands`` now
  receive ``null`` callbacks under that role, so ``⇧⌘N`` /
  ``⇧⌘W`` no-op and the palette omits the entries entirely
  instead of opening a modal that the daemon would reject.
  Role is read once at the App level via the new
  ``useActiveRole`` hook; pre-probe (no role yet) defaults to
  *allow* so local boot doesn't lose the shortcuts.
- **Pair-modal admin promote** is now honoured on the cancel /
  keep-anyway path too. If you ticked *Grant admin access*, then
  scanned the QR from the phone (which makes ``devices.list``
  see the device as paired) and closed the modal via Cancel,
  the device used to stay as ``member`` because the rename
  branch ran but the promote did not. Promote now fires in both
  paths.

## v0.3.18 — 2026-05-25 — Gmail paste fallback for cross-machine setups

0.3.17 fixed remote daemons by moving the OAuth loopback to
the desktop process. That still assumes the **desktop** and
the **browser** are on the same machine — which fails for
SSH X-forwarding, VNC, or Tauri running inside a VM/container
while you stare at it from your host. Added a paste escape
hatch alongside the loopback.

- A new "Browser on a different machine? Paste the callback
  URL" disclosure in the Gmail consent modal. Open the auth
  URL on whichever device has your real browser, copy the
  failed ``http://127.0.0.1:…/?code=…`` URL from the address
  bar, paste it back here, click "Use pasted URL". The desktop
  parses the URL and calls ``host.gateway.gmail.exchange``
  directly with the code+state.
- The loopback path is still the fast happy path — it just
  races the paste flow. Whichever finishes first wins; the
  loser hits "unknown or expired state" on the daemon and the
  client ignores it silently.
- New Tauri command ``gateway_gmail_paste`` plus a tolerant
  callback-URL parser (accepts a full URL or just the query).
  Unit tests cover both shapes plus whitespace trim and
  malformed input.

## v0.3.17 — 2026-05-25 — Gmail authorization works against remote daemons

The Gmail gateway modal used to lie ("Browser opened…") and
hang forever when the daemon was on another machine: the OAuth
loopback ran inside the daemon, unreachable from your browser.

- The loopback HTTP server now runs in the desktop process,
  not the daemon. The flow: bind a free port on this machine →
  ``host.gateway.gmail.begin`` returns the consent URL →
  system browser opens → callback hits the local loopback →
  ``host.gateway.gmail.exchange`` finishes the token exchange
  on the daemon. Works against a local or Umbrel/SSH daemon.
- The modal shows the consent URL inline while waiting, with
  a clickable link. If your default browser failed to launch,
  open the link in any browser **on this machine** — the
  loopback redirect is bound to ``127.0.0.1`` here, so opening
  the URL from your phone or another laptop won't reach back.
- The flow times out after 5 min if no callback arrives (closed
  tab, consent abandoned, etc.) instead of hanging the modal
  silently — error surfaces in the toast and the modal status.
- Requires alpi ≥ 0.6.9 (the new ``gmail.begin`` /
  ``gmail.exchange`` host methods).

## v0.3.16 — 2026-05-25 — launch with a dead daemon no longer blanks the window

Two real crashes plus a UX overhaul of the cold-start offline
path.

- **Fixed** the temporal-dead-zone crash from 0.3.15: the
  recents-fetch effect referenced ``hostConnections.active_id``
  before ``useHostConnections()`` had initialised it. Moved the
  effect below the hook.
- **Fixed** a settings-deeplink crash: a notification deep link
  with ``kind: "settings"`` and no profile used to set
  ``settingsTarget`` to ``null``, then ``activeProfile`` /
  ``activeSettingsWorkgroup`` dereferenced ``settingsTarget.kind``
  → ``TypeError``. ``resolveDeeplink`` now omits the field when
  there's no profile (convention: ``undefined`` = keep current
  target) and both useMemos use optional chaining.
- **Removed** the 2.5-second ``BootSplash`` grace. The shell now
  renders from the first frame — sidebar, chat pane, banner —
  while the active connection is being probed in the background.
  Same pattern the mobile client already uses.
- **Auto-open the connection switcher** once on cold-start when
  the active daemon's probe settles to ``offline`` or
  ``auth-failed``. Local daemons get the autostart attempt first
  and only fall through when autostart gives up. Remote daemons
  open the picker immediately on offline. Once-per-session via a
  ``useFireOnce`` hook so a later Tailscale blip can't re-pop the
  modal after the user has closed it.
- The offline ``Banner`` now also covers the
  ``autostartPhase === "starting"`` window with an info-toned
  "Starting local daemon…" message, replacing the part of the
  splash that used to mask it.

## v0.3.15 — 2026-05-24 — connection switch no longer leaks previous daemon's data

Two unrelated bugs collapsed into the same UX: switching from one
daemon to another (e.g. local → Tailscale) briefly showed content
that belonged to the previous connection.

Requires alpi ``v0.6.6`` or newer.

- New-chat view's "Recent chats" used to linger from the previous
  connection until something else forced a re-render. The effect
  that loads it only depended on ``view.kind``, so a connection
  switch (which keeps view kind as ``"empty"``) skipped the reload.
  Now it also depends on the active connection id and clears the
  list before the fetch so there is no flash of the previous
  daemon's sessions.
- ``host.events.subscribe`` cursor is now keyed by
  ``daemon:<device_id>`` instead of by connection id. Re-pairing
  the same daemon, or switching between LAN/Tailscale routes that
  point at the same daemon, no longer resets the event cursor.
  ``HostConnection`` carries the ``device_id`` captured from
  ``host.version`` during probe.

## v0.3.14 — 2026-05-23 — workspace edits stick + Browse hidden on remote

- The settings draft now merges baseline updates field-by-field
  only into fields the user has not touched. In-flight typing
  survives `config_changed` re-fetches, while async
  `host.profile.detail` arrivals (workspace + other heavy fields
  not present in `host.profile.summaries`) hydrate untouched
  fields correctly. Full reset still happens on profile or
  connection switch. Merge logic lives in `lib/profile-draft`
  with six regression tests.
- The Browse… button next to the workspace path opens the local
  Mac folder picker; on remote daemons (Tailscale / Umbrel) that
  path is meaningless. The button is hidden when the active
  connection is not local.

## v0.3.13 — 2026-05-22 — pair-then-cancel no longer silently un-pairs

The "Pair new device" modal used to revoke the freshly-generated
token whenever it closed via Cancel or the X — even when the phone
had already scanned the QR or pasted the link. Result: the phone
thought it was paired, the daemon no longer trusted its token, the
desktop list looked empty.

- Cancel now checks the daemon's view of the token. If the phone
  already touched it (``last_seen`` set), the device is kept and
  saved with whatever label you typed (or "Unnamed device" if
  blank); the list refreshes. Unused tokens still get cleaned up.
- Notification taps for ``agent.message`` payloads without a
  bound ``session_id`` now land on the profile's latest chat
  instead of doing nothing — the Rust side emits
  ``kind: "profile"`` and the JS consumer had no handler for it.
- New tests: ``lib/device-pair`` and
  ``hooks/useNotificationDeeplink``.

## v0.3.12 — 2026-05-22 — instant fire feedback

Requires alpi ``v0.6.3`` or newer.

- Pressing "Fire" on a schedule now shows an immediate
  ``Schedule X started`` toast instead of freezing for the full
  agent run (which could be 30s or more). The job's result still
  arrives through the usual notification, and a job that errors
  out is surfaced through the existing schedule failure path.

## v0.3.11 — 2026-05-22 — lighter tool-call activity

UI cleanup of the chat turn.

- The inline activity spinner inside a running tool row is gone —
  the existing accent-coloured pulse already says "this is the one
  running". One signal, not two.
- The "thinking…" indicator now only shows in the brief window
  between the user message and the first tool call (or first
  assistant text). Once a tool has started, the pulse takes over;
  once the assistant starts replying, the text itself does.

## v0.3.10 — 2026-05-22 — ESC closes every popover

UX polish for the in-app pickers.

- ESC now closes the Model picker, Accent color picker, and the
  generic Settings popover (Anchored / Popped). They used to only
  close on outside click — keyboard users had to grab the mouse.
- Outside-click and ESC handling unified across all popovers, no
  more ad-hoc listeners.

## v0.3.9 — 2026-05-22 — agent.message native notifications

Requires alpi ``v0.6.1`` or newer. The Tauri client now surfaces the
new ``agent.message`` host event as a native macOS / Windows / Linux
notification, so the agent reaching the user via
``send_message(channel="alpi")`` lands as a system banner without any
gateway involvement.

- ``dispatch_daemon_frame`` adds a match arm for ``agent.message``
  in ``src-tauri/src/notifications.rs``. Title falls back to the
  profile name when the payload omits it; body is the message text.
- Deep link: when the payload carries ``session_id``, tapping the
  notification routes to ``/chat/<session_id>`` on the active
  connection. Otherwise it lands on the profile.
- Empty-body events are dropped silently — no point waking the user
  for nothing.
- ``schedule.done`` success does not fire native notifications.
  Successful schedules that need to wake the user now do so through
  ``send_message(channel="alpi")`` / ``agent.message``; only
  ``schedule.failed`` wakes the user automatically.
- ``approval.request`` now also fires a native banner when the
  window is NOT focused. When the desktop window is in front, the
  existing in-app ``ApprovalSheet`` queue continues to own the
  flow — no double-notify. Title carries the severity (``caution``
  / ``danger``) and body shows the command or pattern that needs
  approval. Tap deep-links to ``/approval/<request_id>`` on the
  source profile.

## v0.3.8 — 2026-05-21 — reasoning effort in profile settings

Requires alpi ``v0.5.4`` or newer. On older daemons the row stays
hidden.

- Profile settings expose a reasoning effort dropdown
  (``Default / Low / Medium / High``) right under the model picker,
  for OpenAI o-series, Claude 3.7+ / 4+, Gemini 2.5+, DeepSeek R1,
  and any OpenRouter route.
- The row only appears when the picked model supports reasoning;
  swapping to an unsupported model clears the value automatically.
- Mid-chat model overrides from the composer don't carry effort.

## v0.3.7 — 2026-05-21 — approval modal for caution commands

Requires alpi ``v0.5.1`` or newer. On older daemons the modal stays
dormant.

- Caution commands (recursive `rm`, `sudo`, force-push, …) now open a
  modal with four choices: allow once, allow this session, always,
  deny. Previously these only worked from the TUI.
- The modal shows the command, profile, severity, and a live
  countdown to the daemon's auto-deny.
- Opening the app mid-prompt or switching to a connection that
  already has a pending prompt shows it immediately.

## v0.3.6 — 2026-05-21 — connection switch hardening + grouped tool calls

Requires alpi ``v0.4.52`` or newer. No daemon contract change.

- Connection switching is now atomic from the UI's point of view:
  local/remote changes reset the picker, reject stale reloads with a
  switch token, and load the incoming connection cache only after the
  active connection ref has flipped. This prevents the temporary
  "remote selected, local data visible" frame and avoids pruning the
  outgoing workgroup cache with the incoming workgroup list.
- Adjacent same-name tool calls collapse into a single row with an
  ``×N`` badge and per-call status dots. The row expands to show the
  individual calls without changing transcript data.
- Chat loading now renders a realistic user-bubble / assistant-line
  skeleton instead of an empty pane.
- The model override footer's ``Set default…`` action now opens the
  active profile settings.
- Added ``useHostConnections.test.js`` coverage for cache pruning,
  picker reset, and A→B→A stale reload rejection. 68/68 tests pass.

## v0.3.5 — 2026-05-20 — vitest harness + CreateWorkgroup crash fix, hub dropdown shows model, Field/Textarea primitives in modal

Requires alpi ``v0.4.52`` or newer (no daemon contract change vs.
v0.3.4). Layer-2 polish on top of the daemon migration: testing
infrastructure, a P0 crash in the workgroup creation modal, and a
handful of input/dropdown affordances aligned with the design spec.

**Tests.** Adds vitest (`vitest run` via `pnpm test`) with a jsdom
environment and a minimal Tauri mock (`@tauri-apps/api/core`,
`@tauri-apps/api/event`) in `vitest.setup.js`. New suites cover the
load-bearing paths the v0.3.4 migration introduced: `daemon-frame`
(pure mapper from raw daemon emits), `workgroup-fetch` (transcript
pagination contract: first fetch `tail=true`, subsequent
`after_seq`), `workgroup-cache` (per-`(connection, wg_id)` cache),
`useProfileDetail` (per-`(connectionId, profile)` cache invalidation
on config/gateway/peers events), `useNavListener` (tray nav payload
dispatch), and `useChatStream` (session_start pin, heartbeat no-op,
done clears unless an error landed, stale request_id dropped, 10s
stall watchdog replays sidecar and clears only on done, mid-replay
without done preserves preview). 65 tests, all green.

**CreateWorkgroupModal crash.** `+` from the sidebar threw
`ReferenceError: hub is not defined` — the render referenced a
`hub` object that lived only as a memo in an older revision. Restored
the derivation via `useMemo` from `hubProfile + eligibleHubs`. The
modal also adopts the design-system input primitives
(`Field`, `Textarea` with `.ds-field`) so the Name placeholder
vertical alignment matches every other input in the app; bespoke
`.input` / `.textarea` CSS removed from
`CreateWorkgroupModal.module.css`.

**Dropdown gains `trigger.trailing`.** New slot in
`primitives/Dropdown.jsx` for content that should sit right-aligned
in the trigger (mono, ink-3, margin-left:auto). Used by the hub
picker so the selected profile's model id renders inline next to
`@name` instead of stacked underneath via `caption`. The dropdown
row items keep `caption` to show the model under each `@name` in the
popover.

**Mid-stream cancellation correctness.** While auditing the test
suite, hardened `daemon-frame::fromDaemonFrame` to surface the same
shape regardless of which mutator emitted the event (test now pins
the contract instead of relying on the consumer to be tolerant).

Workgroup transcript refresh on `wg.post`/`wg.done` still flows
through `workgroup-fetch::fetchWorkgroupTranscript`, with
`useChatStream` driving session-detail reloads on `reply` (the
daemon emits `reply` before `done`, so the new transcript is on disk
by the time we refetch).

## v0.3.4 — 2026-05-20 — daemon v0.4.52 contracts: seq-only events, lite/detail profile, lazy skills body, transcript pagination, plus ConnectionPanel hydration fix and richer About macOS

Requires alpi ``v0.4.52`` or newer. Migrates every host-plane consumer
to the new daemon contracts: per-connection `seq` cursor with
subscribe-then-backfill, lazy `host.profile.detail` + `host.skill.read`
fetched per `(connectionId, profile)`, paginated workgroup transcript
with `tail=true` first-paint, `session_start` as the first chat frame.

**Event bus.** `subscribe_daemon_events` (Rust) opens the stream
first, then on the `subscribed` handshake pages from the previous
seq cursor and dedupes against the live overlap (bounded set of
1024 seqs). Closes the race where a frame fired between `history`
and `subscribe` was silently counted in the daemon's seq without
ever reaching the client. Per-connection cursor stays in a
`HashMap<connection_id, u64>` so daemon switches never replay
cross-host state.

**Daemon-event mapping.** `App.jsx::fromDaemonFrame` reacts to the
new emits the daemon now publishes on every mutator:
`config_changed`, `gateway_changed`, `peers_changed`,
`profile_changed`, `workgroup_changed`, `workgroup_members`,
`schedule.changed`. No more polling for these surfaces.

**`useProfileDetail(connectionId, name)`.** New hook with a
per-`(connectionId, name)` cache so two daemons with the same
profile name never bleed peers/models/mcps. Refetches on
`config_changed`/`gateway_changed`/`peers_changed` for that specific
(connection, profile). `App.jsx` calls
`invalidateProfileDetailCache(prev)` AND
`invalidateProfileDetailCache(active_id)` on connection switch —
events from the new daemon weren't received while we were elsewhere,
so anything cached for it is potentially stale. Consumers:
`ChatPane`, `ProfileDetail`, `CreateWorkgroupModal`,
`WorkgroupDetail`. `useHostConnections.reload` no longer merges
detail per-profile on every poll — hot path stays lightweight.

**`SkillsPanel`.** SKILL.md body is now fetched per-skill on demand
via `profile_skill_read` inside a `SkillDetailBody` child that owns
its own state in `useEffect` after mount. The previous shape — a
`fetchBody(...)` call inside `renderDetail` — tripped the React
"setState during render" warning and tore the tree (white flash on
open). The child receives `profile` + `skill` and swaps its body
when `skill.name`/`skill.categoryRaw` change.

**Workgroup transcript.** `workgroup_transcript({after_seq?, limit?,
tail?})` returns `{posts, next_seq}`. First fetch uses `tail=true,
limit=200`; subsequent fetches paginate with the cached `next_seq`.
`lib/workgroup-fetch.js` caches per `(connection, profile, wg_id)`
with merge-by-seq, and `invalidateTranscriptCache(connectionId)`
clears on connection switch.

**Chat replay.** `ChatEvent::SessionStart` is wired through Rust and
`useChatStream.js` so brand-new threads can be replayed via
`host.chat.events_since` after a silent stream — `pendingTurn.
sessionId` is pinned on the first frame, not on `reply`.

**Rust commands.** New `profile_detail`, `profile_skill_read`. The
existing `workgroup_transcript` now takes `(after_seq, limit, tail)`
and returns `{posts, next_seq}`.

**ConnectionPanel hydration fix.** The connection row was a `<button>` containing the `Forget` `<button>`, which React reported as invalid HTML nesting and the dev tree blanked on every mount. The row is now a `<div role="button" tabIndex={0}>` with explicit `onKeyDown` for Enter/Space; the `Forget` button stays a real `<button>` and the row's `onKeyDown` guards with `e.target !== e.currentTarget` so Enter while focused on `Forget` no longer also fires the row's `onPick`.

**About Alpi enriched.** The macOS app menu now mounts an explicit `Submenu` with `PredefinedMenuItem::about(Some(AboutMetadata))` populated from `Cargo.toml` + repo metadata: name, version, authors, copyright (`© 2026 Satoshi Ltd. · BUSL-1.1`), comments (tagline + description), website (`alpi.satoshi.ltd`), and license. `tauri.conf.json::bundle` also carries `publisher`, `copyright`, `category`, `shortDescription`, `longDescription`, `homepage`, and `macOS.minimumSystemVersion` so the bundled `.app` Info.plist + Spotlight/Launchpad surfaces pick the same values up.

**Tests + build.** `npm run build`: green (chunk-size warning is
pre-existing). `cargo test`: 10 passed.

## v0.3.3 — 2026-05-19 — clean schedule notifications + Ollama provider UI polish + network pairing settings

Requires alpi ``v0.4.51`` or newer (the release that ships the structured `schedule.done` payload, the `{models, errors}` envelope for `ollama_models`, and the `host.network.*` RPCs that the new Network panel consumes).

**Schedule notifications.** The notification handler now prefers `data.reply` as the body when present, drops the `<job_id>: silent run ok: ...` wrapper, and suppresses silent maintenance entirely.

- `src-tauri/src/notifications.rs` — `schedule.done`/`failed` branch reads `data.reply` first. Title becomes the bare profile name when content is present; falls back to `<profile> · schedule ran` (or `failed`) with `<job_id>: <message>` body when `reply` is empty (older daemons, failures, send_message self-delivered). Suppress entirely when `ok && data.silent === true` — silent maintenance never wakes the user. Uses the explicit `silent` boolean from the alpi payload, not string-matching on `message`. `delivered_to` is currently ignored: the desktop notifies whenever a `reply` is present, even on jobs also routed through Telegram/etc. (owned-client-first stance).
- Backward compatible: clients still get the legacy fallback when the daemon predates the structured payload.

**Ollama provider UI.** Surfaces partial discovery results, fixes a grouping foot-gun, and migrates new inline styles to CSS modules per repo rule.

- `src/features/ModelPicker.jsx` / `src/features/settings/fields/{ModelField,AddProviderField}.jsx` — `ollama_models` now returns `{models, errors[{name,url,detail}]}`; the UI consumes the envelope, falls back to the legacy bare array for older daemons, and renders unreachable instances inline (per-row in the editor, aggregate at the bottom of `ModelField` when picking a model) instead of silently dropping them.
- `src/features/ModelPicker.jsx` — model grouping discriminator is now the **exact model identity** (`ollamaModelSet.has(m)`), not the first path segment. An Ollama server happening to be named `openrouter` no longer relabels real `openrouter/...` models under `ollama/openrouter`.
- `src/features/settings/Settings.module.css` — four new utility classes (`warnBlock`, `warnBlockTight`, `warnLine`, `inlineRowWrap`) replace the inline `style={{ display: "block", marginTop: … }}` introduced in the same patch, keeping the file on the CSS-modules-only convention.

**Network pairing settings.** Parity with `alpi setup → devices → network` — pick Tailscale / LAN / Custom advertised host from the desktop instead of editing `config.yaml` by hand.

- `PairDeviceModal` shows the network character of the host as a chip (`TAILSCALE`, `LAN`, `CUSTOM`, `UMBREL`) with a scope-aware hint, instead of the procedural `CONFIGURED` value that leaked the resolution path to the UI. Driven by `host.devices.generate`'s new `scope` + `is_override` fields.
- New `NetworkField` in `Settings → Devices` (default profile, local connection) — Chip + popover with a 4-option segmented (Auto / Tailscale / LAN / Custom), per-mode hints showing the actual detected IPs, a Custom-only input for hostnames / MagicDNS / VPN IPs, the pairing name field, and a "Save and restart" action. Public IPs, loopback, multicast / link-local / reserved, and malformed hostnames are rejected by the daemon. Auto + unavailable detections are greyed out so the user only sees what the machine can actually reach.
- New Tauri commands `network_status`, `network_set_advertised`, `network_restart_host_server` (in `src-tauri/src/lib.rs`) thin-wrap the three `host.network.*` RPCs.

## v0.3.2 — 2026-05-18 — daemon version in connection metadata

Requires alpi ``v0.4.47`` or newer.

Small follow-up to the v0.3 shell rebuild.

- **Connection metadata.** The desktop probes `host.version` after a successful connection check and carries `alpi_version` through the cached connection state, redacted connection JSON, and `connection-status` events.
- **Connection switcher.** The connection panel now shows `v<version>` next to each host when the daemon reports it, making local/remote compatibility visible without leaving the app.
- **Pinned recency.** Pinned profiles and pinned workgroups now share one recency-sorted list, with incomplete/paused items still drifting after healthy entries.

`pnpm build` ✓; `cargo check` ✓.

## v0.3.1 — 2026-05-18 — sidebar text spec, frontend unread, design-token coverage

Requires alpi ``v0.4.46`` or newer.

Visual polish pass on the new shell.

- **Sidebar typography.** New `.sb-name` / `.sb-hash` / `.sb-ts` / `.sb-eyebrow` classes lock the row hierarchy (3 weights × 2 colors, `.is-sel` / `.is-unr` modifiers). Profile incomplete state: `[data-state="needs-provider"]` draws an outlined diamond, `var(--ink-3)` name, opacity .55, no `MuteIcon`. Workgroup paused: `[data-state="paused"]` just dims via opacity; the pause glyph already lives in the leading slot.
- **Unread (frontend-only).** New `hooks/useReadState.js` persists `last_read_at` per profile + workgroup in `localStorage`, scoped by active connection id. Rows compare against `latest_session.updated_at` / `workgroup.mtime` and swap the trailing timestamp for a pulse-dot tinted with the row's accent. Reading marker syncs with `recency` while the row is active.
- **Sidebar sort, uniform.** Pinned and unpinned sections now use the same rule: paused / incomplete drift to the end of their section, healthy items sort by recency desc.
- **Token coverage closed.** Added `--fw-regular/medium/semibold/bold`, `--lh-tight/cozy/normal/relaxed`, `--modal-sm/md/lg`, `--alpha-faint/disabled/muted/soft`, `--pop-xs`. Migrated 97 raw `font-weight`, 76 raw `line-height`, and the high-frequency `opacity` values (0.35 / 0.45 / 0.55 / 0.7) to tokens. Body `letter-spacing` `-0.003em` → `-0.005em` per spec.
- **Button system aligned to spec.** `.btn` / `.btn-primary` / `.btn-ghost` / `.iconbtn` / `.alink` in `design-system.css` snap to v3 spec (28h / 12px-x / gap 6, outline-based focus, active `translateY(.5px)` / `scale(.96)`). React `<Button>` gains `size="lg"` (32h) and `size="hero"` (40h × 20px-x); empty-state CTA uses `hero`. `.primary` variant flipped to solid `--ink` default → `--ink-2` on hover.
- **Pair-device flow.** `host_connection_add_remote` no longer auto-switches active connection; toast says `Paired <name>` (not "Connected" — pairing only registers, user still switches into it), input clears only on success, panel closes.
- **VersionButton.** Friendly updater errors (`No build available for your platform yet` / `Couldn't reach update server` / etc.) replace the raw stack. Popover at `--pop-xs` (220px) fits inside the sidebar.
- **Misc.** `ModelPicker` label strips the first `/` only so OpenRouter shows `stepfun/step-3.5-flash` instead of just `stepfun`. `ProviderPickerForm` placeholder uses the `current: <preview> (paste to replace)` pattern. The no-provider CTA now uses the larger `hero` button size, and the tray update icon was regenerated with a red bullet bottom-right.

`pnpm install --frozen-lockfile` clean; `pnpm build` ✓; `cargo check` ✓.

## v0.3.0 — 2026-05-18 — desktop shell rebuild + local voice + native notifications

Requires alpi ``v0.4.46`` or newer.

Large desktop refactor that turns the app into a cleaner host-plane client with a stronger visual system, native notification hooks, and local voice playback.

- Rebuilds the React surface around `features/`, `pages/`, and shared `primitives/`, replacing the older `components/` layout while keeping the client on daemon-host verbs only.
- Refreshes the Alpi brand assets, Tauri icons, sidebar, settings shell, browse panels, chat headers, empty states, command palette, and shared design tokens.
- Adds desktop-local TTS: the renderer calls a Rust Edge TTS WebSocket implementation (`desktop/src-tauri/src/tts.rs`) and plays audio locally. The daemon no longer brokers playback; `host.tts.synthesize` is gone.
- Adds native desktop notifications for completed sessions, workgroup completions, schedules, budget thresholds, and daemon disconnects, with focus-aware suppression for the active conversation.
- Adds local daemon autostart/retry handling, sharper offline banners, and notification deeplinks back into chat, workgroups, or settings.
- Expands Settings with structured profile/workgroup detail views, gateway setup fields, budget editing, MCP configuration, schedule summaries, service controls, peer/workgroup management, and voice preview.
- Improves streaming recovery UI by deduplicating repeated `tool_start` frames and keeping heartbeat/replay behavior compatible with the daemon event sidecar.

## v0.2.18 — 2026-05-14 — shared scaffold for Skills/Tools/Memory + typography pass

Requires alpi ``v0.4.36`` or newer.

- Skills/Tools/Memory panels share a single scaffold via new `BrowseDetail` + `MarkdownBody` primitives. Their list rows match the chat + settings sidebar items.
- Detail content uses monospace; sidebar and search input stay in the UI font. Inline code loses its grey pill background.
- Tool descriptions render inline markdown (`**bold**`, `` `code` ``) without changing the source — keeps system-prompt tokens cheap.
- Row selection only on click — no hover hijacking.
- `letter-spacing` removed from every CSS module under `desktop/src/`.

## v0.2.17 — 2026-05-14 — tray update badge + sticky settings sidebar + sharper empty-state logo

Requires alpi ``v0.4.36`` or newer.

- Tray gains a `tray-template-update.png` variant; `tray.rs::refresh_icon` swaps it in when `tray_announce_update` fires. The update variant runs in non-template mode (`set_icon_as_template(false)`) so its red badge dot keeps its color instead of being retinted by macOS.
- Tray base icon now ships from `assets/alpi-trayicon.png` (alpaca head, 64×64 RGBA, transparent background) instead of the prior bespoke `tray-template.png`.
- "Connection" label moved inside `ConnectionSwitcher` itself — both the chat sidebar and the settings sidebar now render an identical block (label + dropdown) without each parent providing its own duplicate label markup.
- Settings sidebar refactored into a 3-zone flex column. Connection at top and `VersionFooter` at bottom stay pinned; only the profiles/workgroups list scrolls. Matches the chat sidebar's pinned-connection behavior. Footer padding bumped from `--space-4` to `--space-6` so it no longer hugs the bottom-left edge.
- `.sectionLabel` / `.asideTitle` lose `letter-spacing` — used design tokens only, no bespoke spacing.
- Empty-state logo loses its `opacity: 0.85` — the CSS-mask + `currentColor` combo already adapts per theme; the extra opacity washed the llama out in dark mode.

## v0.2.16 — 2026-05-13 — chat reconnect-on-stall

Requires alpi ``v0.4.36`` or newer.

Fixes the freeze where a chat UI hangs forever after the host-plane stream socket dies mid-turn. The turn still completes on disk; v0.2.16 lets the desktop notice the silence and rebuild from the daemon's sidecar.

- New `chat_events_since` Tauri command + watchdog in `useChatStream`: after 10s of silence on a pending turn, replay the sidecar and reconstruct tools / deltas / reply.
- Two toasts mark the cycle: "Stream went silent — reconnecting…" → "Reconnected — turn recovered from disk".
- New `ChatEvent::Heartbeat` variant carries the daemon's 5s keepalive through to React so long tool calls don't trip the watchdog falsely.
- New sessions (no `session_id` at send time) are skipped — the failure mode is existing-session continues, which is fully covered.

## v0.2.15 — 2026-05-13 — Apple Developer ID signing + notarization

Requires alpi ``v0.4.30`` or newer.

First release built and shipped through the Apple Developer ID notarization path. No host-plane API or UX changes — purely the build/distribution side going live, so existing users on v0.2.12 will see the same app, just signed and notarized.

- ``desktop/src-tauri/tauri.conf.json`` declares ``macOS.hardenedRuntime: true`` with ``entitlements: null`` — Tauri 2 signs with hardened runtime and ships a Gatekeeper-friendly DMG.
- ``.github/workflows/publish-desktop.yml`` gates releases on every signing + notarization secret, scopes the Apple credentials to the macOS matrix job only, and owns notarization end-to-end with five defenses: (1) ``openssl pkcs12 -info`` + ``security import`` validate the cert before the expensive Tauri build; (2) ``xcrun notarytool history`` round-trips ``APPLE_ID`` / ``APPLE_PASSWORD`` (app-specific) / ``APPLE_TEAM_ID`` through Apple's notary so wrong creds fail fast; (3) explicit ``xcrun notarytool submit --wait`` + ``stapler staple`` after the build, because ``tauri-action`` v0.6.2 signs but does not auto-notarize; (4) ``gh release upload --clobber`` re-uploads the stapled DMG so users download the bytes that Apple actually registered (without it, ``tauri-action``'s pre-notarize upload is what lands on the release); (5) ``spctl --assess --type install`` runs against the published DMG and fails the workflow if Gatekeeper rejects.
- Linux job hardened so ``apt-get install`` can't hang the matrix: ``DEBIAN_FRONTEND=noninteractive``, ``NEEDRESTART_MODE=a``, a 10-minute step timeout, and a swap to ``libayatana-appindicator3-dev`` (the maintained drop-in for the legacy ``libappindicator3-dev`` whose postinst can stall on 22.04).
- ``publish-release`` step uses ``gh release edit --tag --draft=false`` (with ``set -euo pipefail``) instead of ``gh api -X PATCH .../releases/$id`` — the latter died in <1s on workflow re-runs because the stale ``check-version`` output left ``release_id`` empty.
- ``desktop/RELEASING.md`` documents the Developer ID certificate, app-specific password, signing identity, and Team ID setup so future desktop releases stay reproducible.
- ``tests/core/test_desktop_release_workflow.py`` locks the workflow shape: version sync, hardened-runtime config, every required secret present, Apple secrets scoped to macOS only, and the five notarization defenses (cert verify, notarytool credential round-trip, explicit notarize+staple ordered between build and Gatekeeper, stapled-DMG re-upload before Gatekeeper, Gatekeeper assess).

## v0.2.12 — 2026-05-12 — auto-compact surfacing in the context bar

Requires alpi ``v0.4.30`` or newer.

Surfaces the new auto-compact pipeline in the desktop chat. The context bar in the header gets a tooltip explaining that Alpi auto-compacts when the window fills up, and ``auto_compact`` events stream into the active turn as a discrete tool card.

- Adds the ``auto_compact`` variant to ``ChatEvent`` (Rust + JS) with ``tokens_before`` / ``tokens_after``.
- Tooltip primitive used in the header context bar with a single-line note (the percentage and token counts stay inline).
- ``useChatStream`` renders incoming compaction events as an ``auto-compact`` tool card inside the running turn.

## v0.2.11 — 2026-05-12 — chat concurrency: interrupt-and-replace on the same session

Requires alpi ``v0.4.29`` or newer.

Fixes the case where sending a new prompt while the previous response
was still streaming could mix frames from both turns on the desktop
chat surface.

- Chat events now carry ``request_id`` so stale ``interrupted``, ``reply``, and ``done`` frames from the cancelled turn are ignored.
- Re-sending on the same session now cleanly interrupts and replaces the previous turn instead of letting both streams update the same pending message.
- Pending-turn cleanup is scoped to the active request, so sidebar and tool-panel refreshes no longer clear the wrong in-flight reply.

## v0.2.10 — 2026-05-12 — browse panels (tools / skills / memory) + palette org

Requires alpi ``v0.4.27`` or newer.

- Adds browse panels for Tools, Skills, and Memory using host-plane data only.
- Adds shortcuts for browse and create actions and folds them into the command palette.
- Reorganises palette groups so navigation and read-only inspection are easier to reach.

## v0.2.9 — 2026-05-11 — command palette + global summon + Esc cascade

Requires alpi ``v0.4.24`` or newer.

A keyboard-navigation pass: desktop gets a real command surface, a
global summon shortcut, and predictable Escape handling across
search, dropdowns, modals, and the chat stream.

- Adds a command palette with grouped actions, keyboard hints, and jump shortcuts for the first visible profiles and workgroups.
- Adds global ``⌘⇧A`` to show or hide the app window from anywhere on macOS.
- Normalises Escape handling so overlays close first and only then fall through to turn cancellation.
- Adds find-bar ``⌘G`` / ``⌘⇧G`` navigation and makes shortcut hints consistent through the shared ``<Kbd>`` primitive.
- Cleans up desktop release workflow races around release creation and updater metadata.

## v0.2.8 — 2026-05-11 — find-in-transcript + shortcut system + flat focus

Requires alpi ``v0.4.24`` or newer.

Focuses on making the app faster to drive from the keyboard and less
visually noisy while reading long transcripts.

- Adds in-chat transcript search with keyboard navigation, match counters, auto-scroll, and highlight ranges that survive message re-renders.
- Expands the shortcut system with smarter ``⌘,`` / ``⌘N`` behavior, Settings-aware jump targets, and shared ``<Kbd>`` rendering.
- Adds identity drafting in Settings through ``host.identity.draft``.
- Moves message hover controls and loading skeletons toward CSS-driven behavior to reduce chat-surface churn.
- Tightens the visual system toward flatter focus states and more consistent scrollbars, accents, and message chrome.

## v0.2.7 — 2026-05-10 — UX polish pass + design system tightening

Requires alpi ``v0.4.21`` or newer.

- Adds stop-during-streaming, keyboard navigation, and stronger first-run / offline states.
- Renames the bundled profile to render as ``@alpi`` in the UI.
- Improves skeletons, notification dedupe, and status affordances.
- Tightens the design system around tokens, buttons, and composer behaviour.

## v0.2.6 — 2026-05-09 — Devices section closes `alpi setup` parity

Requires alpi ``v0.4.19`` or newer.

- Adds a Devices section in Settings for local-only pairing administration.
- Supports listing, revoking, and generating device links or QR codes from the desktop UI.
- Keeps remote connections out of the pairing-admin path by design.

## v0.2.5 — 2026-05-09 — Gmail OAuth in Settings, refresh button, gateway validation

Requires alpi ``v0.4.18`` or newer.

- Adds Gmail OAuth from Settings through the host plane.
- Adds a manual refresh action for the current profile or workgroup.
- Tightens gateway validation and fixes a few settings-editing UX issues.

## v0.2.4 — 2026-05-08 — pooled remote WebSocket + high-latency stability

Requires alpi ``v0.4.16`` or newer. ``v0.4.17`` is recommended.

Targets the remote-connection lag seen on high-latency Tailscale links,
where every ``host.*`` call was paying a fresh TCP + WebSocket + auth
handshake.

- Reuses one authenticated WebSocket per remote connection for normal request/response RPCs.
- Keeps chat streams and liveness probes on dedicated sockets so a long stream or slow probe cannot block ordinary UI calls.
- Adds more realistic remote read/probe budgets, TCP keepalive, and a small retry path for transient probe failures.
- Makes cold start and dropdown checks incremental instead of probing every stored connection before the UI can move.
- Clears stale chat state when switching into an offline remote connection.

## v0.2.3 — 2026-05-07 — connection health and offline handling

Requires alpi ``v0.4.10`` or newer.

**Connections**

- Connection state is tracked per host with explicit online, probing,
  offline, and auth-failed states. Opening the connection dropdown no
  longer blocks on checks; inactive connections are probed in the
  background and offline connections remain visible but are not
  selectable.
- Switching hosts clears the active chat state immediately and does
  not leak cached sidebar content from the previous connection when
  the selected host is offline.
- Remote endpoints use stored IP addresses directly, avoiding
  hostname / mDNS resolution stalls in the desktop transport.

**Offline UX**

- The main pane shows an offline banner for unreachable active
  connections while keeping Settings reachable.
- Connection status changes no longer emit desktop notifications.

**Performance**

- The sessions dropdown loads recent sessions first and only requests
  the full session list when the user searches.

## v0.2.2 — 2026-05-06 — remote host switching, rewrite-in-place, release path cleanup

Requires alpi ``v0.4.6`` or newer.

This release turns the desktop into a real multi-host client instead
of a local-socket-only shell, finishes the "rewrite from here" chat
flow, and closes the release/update path so the app and the public
site can both point at a stable desktop artifact.

**Connections**

- Desktop can now keep multiple host-plane connections and switch
  between the local Unix socket and paired remote daemons. The new
  ``ConnectionSwitcher`` lives in the sidebar and in Settings instead
  of the header, so connection state no longer competes with session /
  model controls.
- Pairing UX is desktop-first: remote connections are stored in the
  Tauri layer and can be forgotten explicitly. Revoked devices are no
  longer treated as healthy/selectable forever.

**Chat + workgroups**

- ``Rewrite from here`` no longer opens a fresh session. Desktop now
  hides the selected turn and everything after it, seeds the composer,
  and only truncates the real session when the rewritten message is
  actually sent.
- Requires ``alpi v0.4.6`` because the host plane now accepts
  ``rewrite_from_turn`` when resuming a chat session.
- Message action footers, tool rows, and workgroup markers were
  tightened so the layout behaves like one system: shared icon
  primitive, shared row primitive, shared spacing/radius/motion
  tokens, consistent hover/focus rules, and smaller hot-path render
  cost in the message stream.

**Updates + distribution**

- Settings now exposes update state directly: ``check for updates``
  and, when a release exists, ``install X.Y.Z``. The tray remains a
  secondary surface instead of the only install path.
- Desktop release pipeline now republishes stable aliases under
  ``desktop-latest`` for both the updater and the site:
  ``latest.json``, ``alpi-latest.dmg``, and
  ``desktop-release.json``.
- The site landing page reads desktop version from
  ``desktop/src-tauri/tauri.conf.json`` and links its macOS button to
  the stable ``alpi-latest.dmg`` URL instead of a tag page.

## v0.2.1 — 2026-05-05 — pin / show-more sidebar, auto-grow textarea, streaming perf

Requires alpi ``v0.4.0`` or newer (unchanged from v0.2.0 — no new
daemon verbs). Iterative release: user-visible additions in the
sidebar and Settings, a shared row primitive that unifies both
surfaces, and a perf pass on the chat streaming hot path.

**Sidebar**

- Pin / unpin profiles and workgroups. Hover a row → animated thumbtack slides in from the right (220 ms cubic-bezier); the timestamp / status tag fades out simultaneously so the action area is clean. Pinned items leave their original list and live in a top **Pinned** section. State persisted to ``localStorage`` under ``alpi.sidebar.pinned``.
- ``Show N more`` button when alpis don't fit the available height. The cap is computed from measured DOM heights (no hard-coded constants) — pinned section, workgroups section, alpis label, and the show-more wrap each have a ``ResizeObserver``; the alpis cap is whatever fits the remaining space. Workgroups are always visible without scroll.
- Hovering a profile dot reveals its ``public_bio`` in a tooltip — quick read of who each peer is without entering the chat.

**Settings**

- ``Textarea`` primitive auto-grows with content (briefing, identity, env vars, pubkey). Replaces five raw ``<textarea>`` instances; preserves the ``rows`` attribute as a minimum height.
- Aside padding aligned with the chat sidebar so the two surfaces share a consistent visual baseline. Both now share a single ``NavRow`` primitive so visual differences cannot drift in the future.

**Primitives**

- ``NavRow.jsx`` — shared sidebar row used by both ``Sidebar`` and ``Settings`` aside. Slots for ``leading`` (``Dot`` / ``Hash`` helpers exported), ``trailing``, plus ``active`` / ``accent`` / ``muted`` props. Memoized.
- ``Textarea.jsx`` — auto-grow textarea (offsetHeight on first paint as min, then ``scrollHeight`` per change).
- ``Button.jsx`` — new ``size="xs"`` variant (``--control-height-xs: 22px``) for the in-row pin action.

**Performance**

- Streaming deltas (``assistant_delta`` / ``reasoning_delta``) are now ``requestAnimationFrame``-batched in ``App.jsx``: each chunk appends to a buffer ref; a single ``setPendingTurn`` flushes accumulated text on the next frame. Caps chat re-renders at ~60 fps; previously 100+ during fast streams kept the sidebar / settings hover sluggish.
- ``ProfileRow`` / ``WorkgroupRow`` wrapped in ``React.memo`` with stable callbacks (``onOpen`` / ``onTogglePin`` passed through ``App``'s existing ``useCallback``s; per-row binding is ``useCallback`` on the row itself). New ``hubAccentByProfile`` lookup in ``Sidebar`` replaces a per-workgroup ``profiles.find()`` so memoised rows can bail on shallow compare.
- ``NavRow`` / ``Dot`` / ``Hash`` / ``Message`` / ``Turn`` / ``ToolCard`` all wrapped in ``React.memo``.
- ``ChatPane.jsx`` — ``Turn`` keyed by ``turn.at`` (microsecond timestamp) instead of array index; ``ToolCard`` keyed by ``tool_id`` with a name-index fallback for legacy tools.

## v0.2.0 — 2026-05-03 — host-plane only profile state

Requires alpi ``v0.4.0`` or newer.

- Desktop profile-state reads now go through the daemon's ``host.*``
  device-state verbs: profiles, summaries, skills, storage, gateway
  views, workgroups, workgroup members, bounded file reads, and
  config field mutations.
- ``desktop/src-tauri/src/state.rs`` no longer mirrors profile parsing
  logic in Rust. The app remains a client of the host plane instead of
  a second reader of ``~/.alpi``.
- This is an architectural release: the same daemon verbs are suitable
  for the mobile companion, so desktop no longer owns a private state
  contract.

## v0.1.0 — 2026-05-02 — first public desktop release

First Tauri client landed. Requires alpi ``v0.3.9`` or newer for
the host-plane control API.

- New Tauri 2 desktop client under ``desktop/`` — Rust + React + plain JS (no TypeScript). Talks to the daemon through the host plane on the local Unix socket; does not run an LLM, does not own tools, does not duplicate security.
- Settings: ``Services`` section with ``subsystems`` chips, ``gateways`` chips (disabled when ``gateway`` service is off), ALP identity / peers / workgroups, ``Schedule`` section with one row per job (Fire / Enable / Disable / Delete + state bullet).
- Subsystem toggles, TCP port edits, gateway saves auto-restart the daemon (``host.daemon.restart``) so the change applies without a manual nag.
- ``@<peer>`` mentions in chat go through the same host-plane shortcut, persisted as a real session turn so the desktop's tool card survives the round-trip.
- Tray icon, native window, signed auto-update through the Tauri updater (manifest at ``releases/download/desktop-latest/latest.json``, minisign-verified against the public key embedded in ``tauri.conf.json``).
