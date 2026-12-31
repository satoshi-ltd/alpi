# Mobile changelog

What each version of the mobile app changes for the people who use it. This file covers 0.10; earlier versions are in
[CHANGELOG-archive.md](CHANGELOG-archive.md). Each entry ends with the alpi version it needs; alpi has its own
[changelog](../CHANGELOG.md).

## v0.10.45 — 2026-12-31 — dictation works offline from the first tap

- Dictation understands English, Spanish, Italian and Portuguese, and no longer other languages. The model ships inside the app, so nothing is downloaded.
- Needs alpi ≥ 0.20.28.

## v0.10.44 — 2026-12-31 — see your words as you dictate

- Words appear in the composer while you speak, then land ready to edit. Your voice never leaves this phone.
- The first dictation downloads a speech model (about 38 MB). It understands 73 languages, but not Catalan, Basque or Galician. 32-bit Android phones have no mic.
- Needs alpi ≥ 0.20.28.

## v0.10.43 — 2026-12-30 — more room to read and write

- The profile header floats over the conversation. Scroll into history to keep just the name between the controls.
- Longer drafts use the full width. In chats and workgroups, a centered arrow takes you back after one screen of scrolling.
- Needs alpi ≥ 0.20.28.

## v0.10.42 — 2026-12-30 — copy an answer beside its warning

- Tap Copy answer below a chat error to copy just the reply, even after reconnecting. The warning stays visible.
- Switching chats leaves the previous request running. A late save warning can no longer pull you back or block recovery in the new chat.
- Needs alpi ≥ 0.20.28.

## v0.10.41 — 2026-12-30 — readable chat details on small screens

- Tap the profile name to read long model names, context and daily spending in full. Details scroll in landscape and with larger text.
- Needs alpi ≥ 0.20.28.

## v0.10.40 — 2026-12-29 — keep save warnings after reconnecting

- A recovered chat keeps the answer and its save warning visible. A replay belonging to another request cannot replace it.
- Needs alpi ≥ 0.20.28.

## v0.10.39 — 2026-12-28 — keep an unsaved answer visible

- If the daemon cannot save a peer reply, the phone keeps the answer and warning on screen instead of showing the previous turn.
- Needs alpi ≥ 0.20.23.

## v0.10.38 — 2026-12-23 — pick a look beside your other profiles

- The Appearance sheet shows the shape and colour you are choosing in its place among the profiles of the connection.
- One sentence names the profile it would be easy to mix up with, or the one whose look it repeats. You can still pick it.
- Needs alpi ≥ 0.20.16.

## v0.10.37 — 2026-12-23 — five settings sections instead of eleven

- A profile's settings are Overview, Abilities, Safety, Peers and Machine, in the same order as on the desktop, and the five tabs fit on screen.
- Email moves from Service to Abilities, beside skills, schedule, MCP servers and voice; Home, storage and Delete profile are in Machine.
- Needs alpi ≥ 0.20.16.

## v0.10.36 — 2026-12-23 — needs you means one thing

- Needs you, in orange, now always means someone waits for your answer: an approval, a question or a blocked workgroup.
- What broke and nobody waits for is under To fix, in red: failed jobs and workgroups, skills that do not load, full memory and error notifications.
- A failed job stays in Activity and at the top of Home until it runs well or is paused, instead of leaving after a day.
- Needs alpi ≥ 0.20.16 to list every failed job beside the next runs.

## v0.10.35 — 2026-12-23 — an approval says what it allows, and a job's request waits

- An approval shows the command's folder and why alpi asks, and keeps Allow once apart from no longer asking for that kind of command in that profile.
- A scheduled job's request no longer covers the screen: it waits at the top of Home and in Activity, and closing it or Decide later leaves it waiting.
- A profile's settings list what runs without asking, each with Ask again.
- Needs alpi ≥ 0.20.15 for that list and for Until alpi restarts.

## v0.10.34 — 2026-12-16 — an unchecked MCP server says so

- Adding an MCP server tells you when it went in without the malware check because the lookup could not be reached.
- Provider keys and MCP values are no longer described as encrypted: they are kept in the daemon's `.env`, a plain file only its user can read.
- Pairing with a code for an ended connection says it has ended, not that the link was already used.
- Needs alpi ≥ 0.20.13 for the unchecked-server message.

## v0.10.33 — 2026-12-16 — an ended connection says so

- A connection past its end says it ended and that an admin can give it a new end, instead of saying it was disabled.
- Needs alpi ≥ 0.20.10 to tell the two apart.

## v0.10.32 — 2026-12-16 — the chat header fits its space

- The chat header is smaller, and folds into one row with the keyboard up, in landscape and at the largest text sizes.
- No newer alpi needed.

## v0.10.31 — 2026-12-13 — GPT-6.3 Astra

- The OpenAI model picker offers GPT-6.3 Astra in place of GPT-6.2 Astra, and model details cover the newest models.
- Needs alpi ≥ 0.20.11 for GPT-6.3 Astra in the curated list.

## v0.10.30 — 2026-12-13 — the chat header puts the agent first

- The agent's mark leads the chat header at a larger size, with its live state and its name beneath.
- Tapping it opens the details, which on a workgroup now hold the hub, members, status and budget.
- No newer alpi needed.

## v0.10.29 — 2026-12-12 — the composer lights in the agent's colour

- The composer's edge lights in the profile's colour while a turn runs or you dictate, and in the warning colour while the agent waits for you.
- Profiles wake up when resumed or created, and empty or unreachable screens show the agent's mark instead of a blank.
- Finished, waiting and blocked workflow phases are easier to tell apart, and pale profile colours stay clear in light mode.
- No newer alpi needed.

## v0.10.28 — 2026-12-09 — a connection can end on a date

- New and existing connections can end after 1, 7, 30 or 90 days, or never.
- The Connections list shows each one's end; a new end brings an ended connection's devices back without pairing again.
- Needs alpi ≥ 0.20.10; hidden with an older daemon.

## v0.10.27 — 2026-12-08 — turn tools and skills off from the app

- An admin connection can turn a profile's tools and skills off and back on; risky changes ask first.
- With biometric unlock on, answering an approval from a notification asks for Face ID or fingerprint, and the app locks after five minutes in the background.
- With the daemon unreachable, the screen no longer blinks between retries.
- Needs alpi ≥ 0.20.8 for the switches and ≥ 0.19.66 for the mic.

## v0.10.26 — 2026-12-04 — profile settings without Fallbacks

- The Fallbacks row is gone: alpi shows a model's error instead of switching the turn to another model.
- Needs alpi ≥ 0.19.66 for the mic.

## v0.10.25 — 2026-12-04 — the recording stays in view while it turns into text

- After Stop, the recorded wave stays in view while it is transcribed, and a long wait says how long the recording is.
- Needs alpi ≥ 0.19.66 for the mic.

## v0.10.24 — 2026-12-03 — dictate into the composer, motion that settles

- A mic beside Send turns your voice into text you can edit; it is never sent on its own, and leaving the app keeps what was recorded.
- The model sheet shows each model's context window, input modes and price.
- Marks, rows and counts move between states instead of cutting, and stay still under reduce motion.
- Needs alpi ≥ 0.19.66 for the mic; everything else needs ≥ 0.19.47.

## v0.10.23 — 2026-12-03 — toasts like the desktop's, Twin in the pull, replies that settle in

- Toasts match the desktop's and no longer block taps around them.
- Replies fade in as they stream, and on iOS pulling to refresh shows Twin.
- Approval and question sheets show which profile is asking.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn.

## v0.10.22 — 2026-12-02 — quiet in the background, still notifying at once

- In the background the app does less work but still notifies at once; each screen catches up when you return.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn.

## v0.10.21 — 2026-12-02 — fewer requests on every screen

- Notifications, chats and workgroups load with fewer requests, and an open workgroup fetches only new posts.
- A chat's unread dot clears as soon as you read it.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn.

## v0.10.20 — 2026-12-02 — no hitch when an answer finishes

- The chat no longer stutters when an answer ends.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace of a running turn.

## v0.10.19 — 2026-12-01 — a running turn keeps its trace when you come back to it

- Opening a chat with a running turn shows its steps, reasoning and streaming reply instead of "Still working…", and Stop works on it.
- A dropped stream reopens where it left off, and long turns recover in full after losing the network.
- Needs alpi ≥ 0.19.47; ≥ 0.19.57 for the live trace.

## v0.10.18 — 2026-12-01 — reasoning effort as a slider, and sheets on one edge

- Reasoning effort is one slider in the composer and in settings, and each pick saves at once.
- Sheets and settings line up on one edge, and the default profile reads "alpi".
- Needs alpi ≥ 0.19.47; ≥ 0.19.56 for Extra high and Max.

## v0.10.17 — 2026-12-01 — Extra high and Max reasoning effort

- The effort sheets offer Extra high and Max when the daemon accepts them, and settings show each level by name.
- Needs alpi ≥ 0.19.47; ≥ 0.19.56 for Extra high and Max.

## v0.10.16 — 2026-12-01 — an unset model reads "Profile model", and smaller row hints

- Fast, Deep and Vision read "Profile model" when they follow the profile's model, and their hints are shorter.
- Needs alpi ≥ 0.19.47.

## v0.10.15 — 2026-11-27 — ChatGPT plan: confirmation and usage where you pick the model

- The first sign-in that turns plan use on says so until you tap Got it, and the model picker shows when a model runs on your plan.
- Needs alpi ≥ 0.19.47.

## v0.10.14 — 2026-11-27 — sign in with ChatGPT, and Groq in Providers

- A profile can run on your ChatGPT plan instead of an API key. The last sign-in page will not load on the phone: copy its address and paste it in the app.
- Groq can be added from Providers, and the model picker offers GPT-6.1 Terra. Budget does not count plan turns.
- Needs alpi ≥ 0.19.47.

## v0.10.13 — 2026-11-26 — pairing never replaces a connection unseen

- Pairing asks before moving a saved connection to a new address, and before pairing a scanned daemon this phone does not know.
- A scanned code that carries a device token is refused; pasting the pairing JSON still works.
- The Workgroups header counts working and needing you separately, and the filter that holds both is called Active.
- Needs alpi ≥ 0.19.20.

## v0.10.12 — 2026-11-25 — a page for every workgroup

- The home list shows the workgroups that need you, are working or are queued, plus a few recent ones; All workgroups opens the rest with search and filters.
- Each workgroup's second line says its status.
- Needs alpi ≥ 0.19.20.

## v0.10.11 — 2026-11-25 — unread, said once

- Workgroups no longer turn bold on every post; only a profile with a reply you have not opened does.
- Needs alpi ≥ 0.19.20.

## v0.10.10 — 2026-11-19 — the admin role says what it grants

- The Admin role now says it can run commands where alpi runs, so keep it for your own devices.
- Needs alpi ≥ 0.19.20 to be asked for the password when an email account's servers change.

## v0.10.9 — 2026-11-19 — clearer details and a quieter working line

- What alpi says before using a tool shows as the current step, so only the last message reads as the answer.
- Profile details show the provider's name instead of the raw model id.
- Needs alpi ≥ 0.19.18 for the working line.

## v0.10.8 — 2026-11-19 — newer recommended models

- The model picker offers GPT-6.2 Astra, GPT-6.2 Sol and Claude Fable 5.2, and a new profile on an OpenAI key starts on GPT-6.2 Sol.
- Needs alpi ≥ 0.19.17 to know these models' window, price and tool support.

## v0.10.7 — 2026-11-19 — fixes after the new identity

- Opening a file from a skill's page shows the file again instead of an error screen.
- Stop works even while the profile is paused or the daemon is unreachable.
- Changing only a new peer's permissions asks before going back.
- Needs alpi ≥ 0.19.0 for the profile marks.

## v0.10.6 — 2026-11-17 — who reaches what

- Connections shows which profiles each one can reach.
- A working workgroup takes the colour of the profile doing the current phase.
- Needs alpi ≥ 0.17.0.

## v0.10.5 — 2026-11-17 — current with its SDK

- Updated to the latest Expo SDK 55 and React Native patches.
- Needs alpi ≥ 0.17.0.

## v0.10.4 — 2026-11-17 — a blank chat that introduces the profile

- A new thread shows the profile's bio and a Continue button for its latest chat.
- Needs alpi ≥ 0.17.0.

## v0.10.3 — 2026-11-16 — nothing lost on the way back

- Going back from a half-filled provider key, MCP server, email account or peer asks before dropping what you typed.
- Needs alpi ≥ 0.17.0.

## v0.10.2 — 2026-11-16 — one line of work

- A turn's thinking and tool calls are one line above the answer, with what it is doing now and how long it took; tap it to see every step.
- Needs alpi ≥ 0.17.0.

## v0.10.1 — 2026-11-16 — a fuller icon

- The app icon fills its tile without a white margin.
- Needs alpi ≥ 0.17.0.

## v0.10.0 — 2026-11-15 — a new identity

- A new flat design in light and dark: profiles are twelve shapes with eyes in one palette, and workgroups are neutral.
- The chat header is one row with the profile in the centre; tap it for model, context and today's cost.
- Needs alpi ≥ 0.17.0.
