# Desktop changelog

What each version of the desktop app changes for the people who use it. This file covers 0.10; earlier versions are in
[CHANGELOG-archive.md](CHANGELOG-archive.md). Each entry ends with the alpi version it needs; alpi has its own
[changelog](../CHANGELOG.md).

## v0.10.49 — 2026-12-31 — dictation works offline, with the words in view

- Dictation understands English, Spanish, Italian and Portuguese, and no longer other languages. The model ships inside the app, so nothing is downloaded.
- Words now have the room to show in the composer as you speak, beside a small level meter. In 0.10.48 they stayed hidden until you stopped.
- Needs alpi ≥ 0.20.28.

## v0.10.48 — 2026-12-31 — see your words as you dictate

- Words appear in the composer while you speak, then land ready to edit. Your voice never leaves this computer.
- The first dictation downloads a speech model (about 38 MB). It understands 73 languages, but not Catalan, Basque or Galician.
- Needs alpi ≥ 0.20.28.

## v0.10.47 — 2026-12-30 — copy an answer beside its warning

- When a chat ends with an error, Copy answer copies the entire visible reply. The warning stays in place and the request never repeats.
- Needs alpi ≥ 0.20.28.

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

- Adding an MCP server tells you when it went in without the malware check because the lookup could not be reached.
- On Windows the tray's Open Alpi shows the shortcut that really opens the app: the Windows key with Shift+A.
- Pairing with a code for an ended connection says it has ended, not that the link was already used.
- Needs alpi ≥ 0.20.13 for the unchecked-server message.

## v0.10.41 — 2026-12-16 — shortcuts use your platform's key

- On macOS only ⌘ triggers app shortcuts, so Ctrl+K, Ctrl+N and Ctrl+F edit text in the composer again.
- On Windows and Linux shortcuts use Ctrl, and every label says so instead of showing ⌘.
- No newer alpi needed.

## v0.10.40 — 2026-12-16 — an ended connection says so

- A connection past its end says it ended and that an admin can give it a new end, instead of saying it was disabled.
- Needs alpi ≥ 0.20.10 to tell the two apart.

## v0.10.39 — 2026-12-13 — GPT-6.3 Astra

- The model card shows GPT-6.3 Astra and the other newest models with their window, inputs and price.
- Needs alpi ≥ 0.20.11 for GPT-6.3 Astra in the curated list.

## v0.10.38 — 2026-12-12 — the composer lights in the agent's colour

- The composer's edge lights in the profile's colour while a turn runs or you dictate, and in the warning colour while the agent waits for you.
- Profiles wake up when resumed or created, and empty Activity, Notifications and Schedules show the agent's mark instead of a blank.
- Workflow phases no longer depend on colour alone, and pale profile colours stay clear in light mode.
- No newer alpi needed.

## v0.10.37 — 2026-12-09 — a connection can end on a date

- New and existing connections can end after 1, 7, 30 or 90 days, or never.
- The Connections list shows how long each one lasts and dims those that ended; a new end brings the devices back without pairing again.
- Needs alpi ≥ 0.20.10; hidden with an older daemon.

## v0.10.36 — 2026-12-08 — turn tools and skills off from the app

- An admin connection can turn a profile's tools and skills off and back on; risky changes ask first.
- An agent's reply can no longer imitate the app's own controls through raw HTML, so it cannot cover the window with a link.
- After a dropped connection the app catches up on everything the daemon still holds.
- Needs alpi ≥ 0.20.8 for the switches and ≥ 0.20 to reload after a longer gap.

## v0.10.35 — 2026-12-04 — profile settings without Fallbacks

- The Fallbacks row is gone: alpi shows a model's error instead of switching the turn to another model.
- Needs alpi ≥ 0.19.66 for the mic.

## v0.10.34 — 2026-12-04 — the recording stays in view while it turns into text

- After Stop, the recorded wave stays in view while it is transcribed, and a long wait says how long the recording is.
- The transcript lands with its new words briefly highlighted and the caret after them.
- Needs alpi ≥ 0.19.66 for the mic.

## v0.10.33 — 2026-12-03 — dictate into the composer, and a model card beside the picker

- A mic beside Send turns up to five minutes of speech into text you can edit; it is never sent on its own.
- The model picker opens a card with each model's provider, context window, input modes and price.
- Icons, selections and lists move between states instead of cutting, and stay still under reduced motion.
- Needs alpi ≥ 0.19.66 for the mic; everything else needs ≥ 0.19.47.

## v0.10.32 — 2026-12-03 — toasts that say what happened, and an app that moves on springs

- Toasts say what happened in one line, count repeats instead of stacking, and are read by screen readers.
- A run fired by hand says when it finishes, and a failed scheduled job still notifies after a reconnect.
- Approval and question dialogs show which profile is asking.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn, ≥ 0.19.60 for mentions only at the start of a message.

## v0.10.31 — 2026-12-02 — About points at alpi-agent.com

- The About window names `alpi-agent.com`.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn, ≥ 0.19.60 for mentions only at the start of a message.

## v0.10.30 — 2026-12-02 — a streaming answer no longer redraws the app, and long sessions open at their end

- The app stays responsive while an answer streams, and uses less memory with many sessions or images.
- A long session opens at its last 60 turns and loads earlier ones as you scroll up or search.
- Unreachable peers no longer slow down opening a remote conversation, and local changes no longer disturb a remote daemon's view.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn, ≥ 0.19.60 for mentions only at the start of a message.

## v0.10.29 — 2026-12-02 — a peer's card only for a peer's own answer

- An answer shows as a peer's card only when it is that peer's own reply, not when the profile consulted a peer and answered itself.
- In a chat the peer list opens only when `@` starts the message, the only place where a mention sends it to a peer. Workgroups keep mentions anywhere.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn, ≥ 0.19.60 for mentions only at the start of a message.

## v0.10.28 — 2026-12-02 — long answers stream without slowing down

- Typing no longer stutters while a long answer streams, and the profile list no longer reloads every few seconds during a turn.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn.

## v0.10.27 — 2026-12-01 — a running turn keeps its trace when you come back to it

- Coming back to a running turn shows its steps, reasoning and streaming reply instead of "Still working…", and Stop works on it.
- A dropped stream reopens where it left off.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace.

## v0.10.26 — 2026-12-01 — reasoning effort is one slider everywhere

- Settings use the same reasoning slider as the composer for the main, fast and deep models.
- Needs alpi ≥ 0.19.47; ≥ 0.19.56 for Extra high and Max.

## v0.10.25 — 2026-12-01 — model settings on their own rows, and every panel on one edge

- Reasoning effort has its own labelled row for the main, fast and deep models, and a slider in the composer's model menu.
- Panels, menus and settings rows line up on one edge, and an empty list shows one clear empty state.
- Context menus show their shortcuts, and the default profile reads "alpi".
- Needs alpi ≥ 0.19.47; ≥ 0.19.56 for Extra high and Max.

## v0.10.24 — 2026-12-01 — Extra high and Max reasoning effort

- Effort pickers offer Extra high and Max when the daemon accepts them.
- The composer's model menu and chip show the reasoning effort, which was missing.
- Needs alpi ≥ 0.19.47; ≥ 0.19.56 for Extra high and Max.

## v0.10.23 — 2026-12-01 — an unset model reads "Profile model"

- Fast, Deep and Vision read "Profile model" when they follow the profile's model; choosing it is how you go back, so Clear is gone.
- Needs alpi ≥ 0.19.47.

## v0.10.22 — 2026-11-27 — ChatGPT plan: confirmation and usage where you pick the model

- The first sign-in that turns plan use on says so until you dismiss it, and the model picker shows when a model runs on your plan.
- Closing New profile cancels the ChatGPT sign-in it started, instead of jumping to Settings minutes later.
- Needs alpi ≥ 0.19.47.

## v0.10.21 — 2026-11-27 — sign in with ChatGPT, and Groq in Providers

- A profile can run on your ChatGPT plan instead of an API key: choose ChatGPT plan in Providers or New profile. Budget does not count plan turns.
- Groq can be added from Providers, and the model picker offers GPT-6.1 Terra.
- Needs alpi ≥ 0.19.47.

## v0.10.20 — 2026-11-26 — the Active filter says what it holds

- The Workgroups filter for what is working or needs you is now called Active, so its count no longer reads as if all were working.
- Needs alpi ≥ 0.19.23.

## v0.10.19 — 2026-11-25 — workgroups by state, connections across the pane

- Workgroups are grouped by state, each with its count, and their status is no longer cut short.
- Connections shows how many are paired and connected, with total sessions and 14-day spend.
- Needs alpi ≥ 0.19.23.

## v0.10.18 — 2026-11-25 — unread, said once

- Workgroups no longer turn bold on every post; only a profile with a reply you have not opened does.
- Needs alpi ≥ 0.19.23.

## v0.10.17 — 2026-11-25 — numbers under their headings

- Counts, times and spend in Workgroups, Connections, Notifications and Sessions are back at their small size and under their headings.
- Needs alpi ≥ 0.19.23.

## v0.10.16 — 2026-11-19 — Settings from the menu, and the ALP port where it applies

- Settings… and ⌘, bring back a hidden or minimized window on Settings.
- The ALP port field shows only for this computer's daemon, since a remote one refuses it.
- Needs alpi ≥ 0.19.23 to set a tier written by hand as a single model name.

## v0.10.15 — 2026-11-19 — a steadier first-run hint test

- No visible change.
- Needs alpi ≥ 0.19.20.

## v0.10.14 — 2026-11-19 — the admin role says what it grants

- Granting admin now says it gives full control of the computer alpi runs on, so keep it for your own devices.
- Needs alpi ≥ 0.19.20 to be asked for the password when an email account's servers change.

## v0.10.13 — 2026-11-19 — details as wide as they need

- Profile and workgroup details open only as wide as their content.
- Needs alpi ≥ 0.19.18.

## v0.10.12 — 2026-11-19 — clearer details and a quieter working line

- What alpi says before using a tool shows as the current step, so only the last message reads as the answer.
- Profile details show the provider's name instead of the raw model id.
- Needs alpi ≥ 0.19.18 for the working line.

## v0.10.11 — 2026-11-19 — unsaved settings and the keyboard

- Pairing or forgetting a connection with unsaved settings asks you to save or discard them first; they used to be lost.
- Closing a menu, dialog or the command palette returns the keyboard to where it was.
- Needs alpi ≥ 0.19.0 for the profile marks.

## v0.10.10 — 2026-11-18 — the role follows the connection

- Switching connections updates at once what your role lets you do.
- On a member connection, the profile's peers can be picked with `@` again.
- Needs alpi ≥ 0.17.0.

## v0.10.9 — 2026-11-17 — who reaches what

- Connections shows which profiles each one can reach.
- A working workgroup takes the colour of the profile doing the current phase.
- Needs alpi ≥ 0.17.0.

## v0.10.8 — 2026-11-17 — a blank chat that introduces the profile

- A new chat shows the profile's bio and a Continue button for its latest chat.
- Needs alpi ≥ 0.17.0.

## v0.10.7 — 2026-11-16 — eyes on the pointer

- The profile on a new chat follows the mouse again, and looks at the composer while you type.
- Needs alpi ≥ 0.17.0.

## v0.10.6 — 2026-11-16 — fallbacks on the edge

- The Fallbacks row lines up with the rest of the settings, and its model list is no longer cut off.
- Needs alpi ≥ 0.17.0.

## v0.10.5 — 2026-11-16 — nothing lost on the way out

- Leaving Settings with an unsaved bio or briefing always asks you to save or discard first.
- ⌘1–9 jump to the roster rows again.
- A workgroup deleted elsewhere returns you to the list with a notice instead of a blank page.
- Needs alpi ≥ 0.17.0.

## v0.10.4 — 2026-11-16 — one line of work

- A turn's thinking and tool calls are one line above the answer, with what it is doing now and how long it took; open it to see every step.
- Needs alpi ≥ 0.17.0.

## v0.10.3 — 2026-11-16 — settings rows on one edge

- Settings rows line up on one edge, and Delete profile says what it does.
- Needs alpi ≥ 0.17.0.

## v0.10.2 — 2026-11-16 — windows that move

- Search, Activity, notifications and the other windows open and close with the same motion as dialogs.
- Profile and workgroup pages show model, context and today's cost under their name, as the chat does.
- Needs alpi ≥ 0.17.0.

## v0.10.1 — 2026-11-16 — surfaces that move

- Dialogs, menus and toasts ease in and out, and stay still under reduced motion.
- The app icon fills its tile without a white margin.
- Needs alpi ≥ 0.17.0.

## v0.10.0 — 2026-11-15 — a new identity

- A new flat design in light and dark: profiles are twelve shapes with eyes in one palette, and workgroups are neutral.
- Needs alpi ≥ 0.17.0.
