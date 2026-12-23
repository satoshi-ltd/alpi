# Mobile changelog

Release history for the Expo / React Native mobile client.
Tracked separately from the alpi (CLI) [CHANGELOG.md](../CHANGELOG.md)
and the desktop client [CHANGELOG.md](../desktop/CHANGELOG.md) —
the three products ship on their own cadence with their own
version schemes:

- alpi (CLI)  → ``vX.Y.Z`` (PyPI + GitHub release)
- desktop app → ``desktop-vX.Y.Z`` (GitHub release only)
- mobile app  → ``mobile-vX.Y.Z`` (EAS build only)

The mobile app is a host-plane client of one or more remote
``alpi`` daemons over Tailscale. Each release pins a minimum
compatible alpi version.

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

- Adding an MCP server now tells you when the daemon could not reach the malware lookup: the server is added, and the toast says it went in without the check instead of a plain "added".
- Provider keys and MCP values are no longer described as "stored encrypted". The screens now say they are kept in the daemon's `.env`, which is a plain file only the daemon's user can read.
- Pairing with a code for a connection that is past its end says the connection has ended, not that the link was already used.
- The unchecked-server message needs alpi v0.20.13 or newer; with an older daemon nothing changes.

## v0.10.33 — 2026-12-16 — an ended connection says so

- When a connection is past its end, the banner, the toast, the home header and the Connection sheet say it ended and that an admin can give it a new end. Before, they said it was disabled and asked to have it enabled, which was not the cure.
- A connection an admin disabled keeps its wording.
- Needs alpi v0.20.10 or newer to tell the two apart; with an older daemon nothing changes.

## v0.10.32 — 2026-12-16 — the chat header fits its space

- The chat header is tighter at rest: the agent's mark is a little smaller and sits right on its name, giving the thread back 14 pt.
- While the keyboard is up, in landscape and at the largest text sizes, the header folds into one row with the mark inside the name pill, giving the thread back 44 pt; it grows back when the keyboard leaves.
- The change animates, and is instant with reduce motion.
- Needs alpi v0.20.11 or newer, the same as v0.10.31; nothing here needs a newer daemon.

## v0.10.31 — 2026-12-13 — GPT-6.3 Astra

- The OpenAI model picker offers GPT-6.3 Astra as the flagship, in place of GPT-6.2 Astra.
- Model details show the newest models with their window, inputs and price.
- Needs alpi v0.20.11 for GPT-6.3 Astra in the curated list; older daemons keep offering GPT-6.2 Astra.

## v0.10.30 — 2026-12-13 — the chat header puts the agent first

- The phone's chat header no longer looks like a toolbar: Back sits in a round button, Sessions and More share one capsule, and both use the composer's surface.
- The agent's mark leads the header at a larger size with its live state, so you can see it think and work, and its name sits in a pill beneath it.
- Tapping the mark or the name opens the details; on a workgroup they now hold the hub, members, status and budget that used to crowd a line under the name, and the tasks button joins the capsule.
- A long workgroup name gets the whole width instead of being cut between the buttons.
- Needs the same alpi as v0.10.29; nothing here needs a newer daemon.

## v0.10.29 — 2026-12-12 — the composer lights in the agent's colour

- The composer's edge lights in the profile's colour: a light travels round it while a turn runs, it breathes while you dictate and it holds steady, in the warning colour, while the agent waits for you; with reduced motion it holds still.
- A paused profile's mark wakes up when you resume it, the outline filling in and the eyes opening, and a profile you just created is born the same way.
- In light mode, posts, marker cards and the usage chart tint with a lifted version of the profile's colour, so pale colours stay luminous instead of muddy.
- An idle Activity, an empty Notifications inbox, a profile's Schedules, an unreachable daemon and a list that failed to load show the agent's mark in a calm pose instead of a blank.
- The workflow strip, in chat and in a workgroup's Pipelines, separates phases with the icon set's chevron, a finished phase no longer paints green, a waiting phase goes quiet and a blocked one gets a red ring.
- Needs the same alpi as v0.10.28; nothing here needs a newer daemon.

## v0.10.28 — 2026-12-09 — a connection can end on a date

- New connection offers Access ends: never, or 1, 7, 30 or 90 days, with the date it lands on.
- A connection's page shows its end and changes or removes it from a picker, for connections made before too; giving an ended connection a new end brings its devices back without pairing again.
- The Connections list adds the end to each row ("ends in 7 days", "ended 2 Dec") and marks an ended connection.
- Needs alpi ≥ 0.20.10; with an older daemon the end is hidden.

## v0.10.27 — 2026-12-08 — turn tools and skills off from the app

- On a tool's or a skill's page, an admin connection turns it off and back on with one wide Disable or Enable button, as a job page pauses a job; off rows read off, a tool a config pattern denies stays read-only and names the entry, and turning off something risky or a skill that jobs use asks first. The Tools list shows the Knowledge category in its place.
- With the daemon unreachable, the offline banner, the composer and the inbox hold still between retries instead of blinking every four seconds; retries slow to every 30 seconds and pause while the app is in the background.
- With biometric unlock on, "Allow once" or "Deny" on a notification asks for Face ID or the fingerprint before it answers; refused, the app opens on the request behind the lock.
- The app locks again after five minutes in the background, keeping the open chat underneath; on iOS the app switcher shows only its mark. Turning the lock on or off takes effect at once, and toasts stay off the lock screen.
- Needs alpi ≥ 0.20.8 for the switches (with an older daemon the pages stay read-only) and ≥ 0.19.66 for the mic.

## v0.10.26 — 2026-12-04 — profile settings without Fallbacks

- The Fallbacks row and its sheet are gone from a profile's settings: alpi no longer switches a turn to another model when the main one fails; it shows the error.
- Needs alpi ≥ 0.19.66 for the mic; everything else as before.

## v0.10.25 — 2026-12-04 — the recording stays in view while it turns into text

- After Stop, the wave you recorded stays where it was, dimmed, while a band of light sweeps across it; Send steps away and the spinner takes Stop's place. After five seconds a quiet line says how long the recording is, so a slow daemon never looks stuck.
- Needs alpi ≥ 0.19.66 for the mic.

## v0.10.24 — 2026-12-03 — dictate into the composer, motion that settles

- A mic beside Send records your voice and the daemon turns it into text in the field, ready to edit and never sent on its own. While it records, the pill shows Cancel, a level wave and Stop; leaving the app stops and transcribes what was captured. The app asks for the microphone the first time.
- The model sheet shows each model's context window, input modes and price under its name.
- Opening a chat from the roster flies its mark into the chat header and back on the back swipe; segmented controls slide their thumb, the roster's rows move to their new place, and counts and the connection status cross over instead of cutting. Nothing moves under reduce motion.
- Needs alpi ≥ 0.19.66 for the mic (older daemons simply hide it); everything else needs ≥ 0.19.47.

## v0.10.23 — 2026-12-03 — toasts like the desktop's, Twin in the pull, replies that settle in

- Toasts match the desktop: the same titles, hints, actions, timings and pile, shown above open sheets and dialogs without blocking taps around them; Android's back button dismisses the front one.
- Pulling a list to refresh shows Twin in the gap on iOS (it stretches as the pull triggers, works while refreshing and smiles when the rows land); Android keeps its spinner, in ink. The home screen's Twin is drawn in full ink.
- Streamed reply text fades in over 150 ms, paragraph by paragraph, like the desktop.
- Pressing sinks and springs back, a long-pressed roster row lifts in place with its actions right under it, and sheets, dialogs and toasts rise and settle on the desktop's springs. The approval sheet's mark waits in needs and turns done after an allow, and the question sheet names who asks.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57.

## v0.10.22 — 2026-12-02 — quiet in the background, still notifying at once

- With the app in the background an approval, a question or an agent message still notifies at once, but the events no longer reload the inbox, the notifications list and the open chat behind your back: each screen catches up once when you return.
- The timers that only redraw the screen (running-step clocks, countdowns, the inbox's activity sweep) stop in the background and resume on return.
- Why: the phone keeps one connection open to notify without a push service; that connection was also driving every screen's refreshes while nobody was looking.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57.

## v0.10.21 — 2026-12-02 — fewer requests on every screen

- The unread count and the notifications list ask the daemon once for every profile instead of once per profile, and share that answer between the screens that show it.
- Coming back to the app, opening the connection sheet or renaming a connection no longer repeats requests already answered; a finished turn reads its session once, and another chat's activity no longer reloads the one you have open.
- An open workgroup fetches only the posts it does not have and redraws only those, instead of the last 200 on every post.
- The unread dot of a chat clears as soon as you read it, without waiting for the next refresh.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57. A daemon that cannot list every profile's notifications at once is asked per profile, as before.

## v0.10.20 — 2026-12-02 — no hitch when an answer finishes

- When a turn ends the chat reads only that turn instead of downloading the last sixty again, and messages that did not change are not redrawn.
- Needs alpi ≥ 0.19.47; the live trace of a running turn needs ≥ 0.19.57.

## v0.10.19 — 2026-12-01 — a running turn keeps its trace when you come back to it

- Opening a chat whose turn is still running (after leaving it, changing connection or losing the network) shows the turn as it happens: its steps, its reasoning and the reply streaming in, instead of only "Still working…".
- Stop works on a turn you came back to, a dropped or frozen stream reopens where it left off, and a turn whose own stream was cut is picked up again instead of ending in an error.
- Recovering a long turn after a network drop reads every frame instead of stopping at the first thousand, which used to leave the turn unfinished on screen.
- Needs alpi ≥ 0.19.47; the live trace needs ≥ 0.19.57 (an older daemon is polled about once a second).

## v0.10.18 — 2026-12-01 — reasoning effort as a slider, and sheets on one edge

- The reasoning effort sheet (the composer's, and the profile and tier ones in settings) is one slider: the level's name above, one stop per level, the track filled in the profile's colour, the level's caption under it and Use default to clear it. Drag or tap a stop, or swipe up and down with VoiceOver; each pick saves at once and the sheet stays open.
- The levels read shorter: "provider decides", "fastest, cheapest", "balanced", "more thorough", "deeper", "deepest, slowest".
- Sheets start their fields on the same edge as their title and button, a settings section's label starts where its rows' text starts, the new-connection roles no longer spill past the sheet, the wide identity editor keeps off the card edge, a long action detail stays on one line, and the default profile reads "alpi" in sheet subtitles, settings screens and the workgroup composer.
- Needs alpi ≥ 0.19.47; Extra high and Max need ≥ 0.19.56.

## v0.10.17 — 2026-12-01 — Extra high and Max reasoning effort

- The reasoning effort sheets (the profile's model and the Fast and Deep tiers in settings, and the composer) list the levels the daemon accepts, Extra high and Max included; Max is captioned "deepest; slow and costly".
- The settings rows name the level ("Extra high", "Default") instead of showing its raw key.
- With a daemon older than 0.19.56 the sheets keep Default, Low, Medium and High, so a pick never reaches a daemon that would drop it.
- Needs alpi ≥ 0.19.47; Extra high and Max need ≥ 0.19.56.

## v0.10.16 — 2026-12-01 — an unset model reads "Profile model", and smaller row hints

- Fast, Deep and Vision model read "Profile model" when they follow the profile's model, and the model sheet's first option is "Profile model" with the model it resolves to.
- Their hints are shorter and no longer name internal tools.
- Hints under settings rows use the smaller meta size, so rows read shorter.
- Needs alpi ≥ 0.19.47.

## v0.10.15 — 2026-11-27 — ChatGPT plan: confirmation and usage where you pick the model

- The first time a sign-in turns plan use on, the ChatGPT plan screen says "You're using your ChatGPT plan" until you tap Got it, and a screen reader hears it. Later sign-ins only name the account.
- The model picker has a Manage usage row under the plan's models, and says "Using ChatGPT plan" while the chosen model runs on it.
- The ChatGPT plan screen shows the account as soon as the sign-in ends, and no longer asks you to update alpi for a moment while it opens.
- Needs alpi ≥ 0.19.47.

## v0.10.14 — 2026-11-27 — sign in with ChatGPT, and Groq in Providers

- Providers lists **ChatGPT plan** after OpenAI. Its screen opens the browser to sign in, and the profile then runs on your ChatGPT plan instead of an API key. OpenAI answers to an address the phone cannot open, so the screen says up front what to do: the last page will not load, copy its address and paste it in the app. Once signed in it shows the account, Manage usage and Sign out.
- Providers lists Groq with its own key screen, and its models are grouped under Groq in the model picker. Before, the key could only be set from the console.
- The model picker offers GPT-6.1 Terra and groups plan models under "ChatGPT plan"; on a plan profile, Budget says that plan turns are not counted.
- Needs alpi ≥ 0.19.47.

## v0.10.13 — 2026-11-26 — pairing never replaces a connection unseen

- Pairing no longer replaces a saved connection just because the daemon that answers reports the same identity. A new pairing of a saved connection at its address replaces its sign-in in place, without leaving a second copy in the list; from another address it shows the old and the new address before anything is saved and moves it only when you agree, for a scanned and for a pasted code; anything else is added beside it, and the saved one keeps its address and its token.
- Scanning a code for a daemon this phone has no connection to asks before pairing and shows its name and address. A scanned code that carries a device token is refused; pasting the pairing JSON still works.
- The Workgroups header says how many are working and how many need you ("59 · 2 working · 1 needs you"). It used to count a blocked or failed workgroup as working. The filter that holds both is now called Active.
- Needs alpi ≥ 0.19.20.

## v0.10.12 — 2026-11-25 — a page for every workgroup

- The Workgroups section of the list shows what needs you, is working or is queued, then your most recent other workgroups up to five rows. It ends in "All workgroups" with the total count, so 59 workgroups no longer take a long scroll under your profiles. A search still lists every match.
- All workgroups opens a page with search, the filters All, Working, Queued and Paused with their counts, and the workgroups grouped by state. On an unfolded phone or a tablet it opens beside the list.
- A workgroup's second line now says its status ("Working · build · @pixel", "Queued · #2", "Needs you" in orange). An idle one shows its last note, or its last post.
- Needs alpi ≥ 0.19.20.

## v0.10.11 — 2026-11-25 — unread, said once

- A workgroup no longer turns bold in the list, or shows a dot on its pinned tile, when something is posted in it. With many workgroups working on their own, every row was bold; their order and the time beside each already say which moved last.
- A profile with a reply you have not opened keeps its name in bold; the time beside it stays at its normal weight.
- Needs alpi ≥ 0.19.20.

## v0.10.10 — 2026-11-19 — the admin role says what it grants

- The Admin role now reads "full control: can run commands where alpi runs" when you create or open a connection, and promoting one says the same, so admin is kept for your own devices.
- Needs alpi ≥ 0.19.20 to be asked for the password when an email account's servers change.

## v0.10.9 — 2026-11-19 — clearer details and a quieter working line

- A sentence alpi writes before using a tool, such as "Sweeping Bitbucket now", shows as the current step of the work line instead of looking like the answer; once the tool starts it stays among the steps, and only the last message is the reply.
- The profile details sheet is wider, every label stays on one line, and a Provider row replaces the raw model id.
- Needs alpi ≥ 0.19.18 for the working-line change; with an older daemon the sentence still shows as before.

## v0.10.8 — 2026-11-19 — newer recommended models

- The model picker offers GPT-6.2 Astra and GPT-6.2 Sol for OpenAI and Claude Fable 5.2 for Anthropic, and a new profile on an OpenAI key starts on GPT-6.2 Sol.
- Needs alpi ≥ 0.19.17: an earlier daemon that cannot download its price list does not know these models' window, price or tool support.

## v0.10.7 — 2026-11-19 — fixes after the new identity

- Opening a file from a skill's page shows the file again; since 0.10.0 it replaced the whole app with an error screen.
- Stop cancels a running reply even while the profile is paused or the daemon is unreachable; it stays dimmed but answers.
- Changing only a new peer's permissions now asks before going back, like any other unsaved change.
- Needs alpi ≥ 0.19.0: earlier daemons do not send the profile marks, so every profile draws the same.

## v0.10.6 — 2026-11-17 — who reaches what

- Connections show the profiles each one can reach as their marks and names in their own colours, in the list and in the Profiles row of a connection.
- On a foldable, the connections list and a connection's page sit centred; the sessions count moves to the connection's page.
- A working workgroup lights its honeycomb in the colour of the profile doing the current phase.
- Needs alpi ≥ 0.17.0.

## v0.10.5 — 2026-11-17 — current with its SDK

- Expo SDK 55 and React Native are on the latest patch releases the SDK supports (React Native 0.83.10), picking up their upstream fixes.
- Needs alpi ≥ 0.17.0.

## v0.10.4 — 2026-11-17 — a blank chat that introduces the profile

- A new thread shows the profile's bio under "Start a new thread", up to five lines.
- A Continue button reopens the profile's latest chat, titled by its first message and how long ago it was.
- Each appears only when the profile has one.
- Needs alpi ≥ 0.17.0.

## v0.10.3 — 2026-11-16 — nothing lost on the way back

- Adding a provider key, an MCP server, an email account or a peer, and accepting a peer, ask before back drops what you typed.
- A loaded list no longer flashes back to its loading placeholder.
- Needs alpi ≥ 0.17.0.

## v0.10.2 — 2026-11-16 — one line of work

- A turn's thinking and tool calls are one line above the answer: the profile's mark, "Working" with what it is doing now and a clock, then "Worked for 34s · 6 steps" with any failures.
- A tap opens the steps in place; a step still opens its detail sheet.
- Needs alpi ≥ 0.17.0.

## v0.10.1 — 2026-11-16 — a fuller icon

- The app icon fills its tile edge to edge instead of showing a white margin around the mark.
- Needs alpi ≥ 0.17.0.

## v0.10.0 — 2026-11-15 — a new identity

- Profiles are twelve shapes with eyes in one palette, workgroups are neutral, and banners are flat.
- Surfaces, chips and panel rows follow the new flat design system, in light and dark.
- Section headers honour their first-on-screen spacing, workgroup member names use the profile colour, and the device revoke button is a full 44 pt target.
- On a foldable, the sidebar's pinned profiles fill the width in three equal columns, as on desktop, and the version in its footer is medium weight.
- The chat header is one row with the profile chip centred; tapping it shows model, context and cost today.
- Needs alpi ≥ 0.17.0.

## v0.9.17 — 2026-11-12 — one chip rule

- State pills match desktop's chip: 24 pt tall, an 8 pt dot and an 11 pt mono label; the count badge is mono semibold, as on desktop.
- Needs alpi ≥ 0.17.0.

## v0.9.16 — 2026-11-12 — the selected segment reads in dark

- The Theme and Text size selectors in Settings fill the chosen option with the text colour and draw its label in the background tone, as on desktop; in dark mode the choice no longer melts into the card.
- Needs alpi ≥ 0.17.0.

## v0.9.15 — 2026-11-12 — the footer holds destinations only

- The footer is Settings, Notifications and Activity; the theme entry is gone (the theme stays in Settings → Appearance), so a stray tap no longer switches the whole app.
- With three entries the labels stay visible at 320 pt even at the largest text size.
- Needs alpi ≥ 0.17.0.

## v0.9.14 — 2026-11-11 — the phone trusts only what pairing established

- Tapping a notification opens only one of the app's own pages; a link a daemon puts in a notification that points anywhere else (a website, a phone number, the pairing page) opens the inbox instead.
- An `alpi://` pairing link must carry a one-time pairing code; a link with a device token is refused (paste the pairing JSON instead), and a link opened from outside the app shows the daemon's address and asks you to confirm before pairing.
- Device tokens, notification state and used pairing codes stay on this phone: after updating they move to keychain items that a device backup does not carry to another phone, and Android backup is off. Installing an older build afterwards asks you to pair again.
- A daemon can no longer make the app hold unbounded data: an oversized message is discarded unread, a streaming reply stops at 2 MB, tool output kept for a turn is capped, and notifications are kept short.
- Needs alpi ≥ 0.17.0.

## v0.9.13 — 2026-11-11 — a missing profile, workgroup or connection shows a way out

- Opening a profile, workgroup, connection, provider or tool that no longer exists (deleted from another device, or an old link) now says so and offers Back to inbox, instead of an empty screen.
- A chat or workgroup opened before the phone is paired offers Pair this phone, and a notification from a daemon that is not the active one offers Switch connection.
- Needs alpi ≥ 0.17.0.

## v0.9.12 — 2026-11-11 — busy workgroups stay current on the phone

- The inbox and an open workgroup catch up on their own after the connection drops and comes back, after a workgroup is blocked or changed elsewhere, and after events arrive while a read is still on its way, instead of waiting for the next event or a pull to refresh.
- A read that fails on a flaky network is retried a few times with growing pauses, and the cached rows stay on screen meanwhile.
- While the app is in front, the roster and the open workgroup re-check the daemon once a minute; nothing runs in the background, and returning to the app reads them at once.
- Needs alpi ≥ 0.17.0.

## v0.9.11 — 2026-11-10 — the camera page asks you to continue

- The page shown before the camera permission now has a Continue button instead of Grant access, as App Store review asks; Open settings stays when the system will not ask again, and Paste link stays as the way around the camera.
- Needs alpi ≥ 0.17.0.

## v0.9.10 — 2026-11-06 — buttons and fields look and behave the same on both apps

- A pressed button changes by the same mix as on desktop, and a disabled one fades to 45 % keeping its colours instead of turning grey.
- A button that is working shows its label beside the spinner, as on desktop.
- A field in error is ringed in the danger red, as on desktop.
- Needs alpi ≥ 0.17.0.

## v0.9.9 — 2026-11-06 — links in a notification open in the browser

- A markdown link or a bare URL in a notification body is a link that opens in the browser; a URL inside code stays code. Needs alpi ≥ 0.17.51 for markdown links (older daemons keep only the bare URL).

## v0.9.8 — 2026-11-02 — fallback models are set and ordered from the app

- A profile's Overview has a Fallbacks row under the vision model: how many models are tried when the main model's provider fails, or none.
- The row opens a sheet listing them in order, each with move up, move down and remove, and Add model… picks from the profile's models except the main one and those already listed.
- A change the daemon refuses shows as a toast and the list stays as it was.
- Why: only `alpi setup` could set fallbacks, so a profile on one provider had no cover for an outage unless its owner knew to open the console.
- Requires alpi 0.17.46; an older daemon, or a member connection, hides the row.

## v0.9.7 — 2026-11-02 — a new workgroup sets its wait and spend cap

- New workgroup has a Limits group: Waits for members (2 to 60 min, 10 min by default) and Spend cap (No cap, or $1 to $100 for the workgroup's whole life), each sent to the daemon only when you change it.
- A workgroup's settings show how long its hub waits for members before a round goes on, when the daemon reports it.
- Why: the daemon and the console already took both, but every workgroup made from the app started with the default wait and no cap.
- Requires alpi 0.17.28.

## v0.9.6 — 2026-11-02 — readable grey text and clearer ALP scopes

- Secondary text that was too faint to read (the app version, empty members line, session, peer and email details, chart notes) now uses the darker secondary grey, about 4.7:1 in light and 5.7:1 in dark.
- Add peer and Accept peer list the ALP scopes as checkbox rows at least 44 pt tall, each with its cost line, and screen readers say whether a scope is allowed.
- Tools, skills, email accounts, MCP servers, workgroup members and tasks announce their rows as buttons, and Remove account is a full-height button.
  Requires alpi 0.17.28.

## v0.9.5 — 2026-11-02 — the keyboard and back behave on a foldable

- The composer sits on the keyboard after a fold or unfold, a sheet opening over it or a return from the background, instead of hiding under the keyboard or floating over a gap where the keyboard was.
- Opening the chat or workgroup menu, the sessions picker, the model chip or a message's actions closes the keyboard first.
- A tap on an empty or loading thread closes the keyboard, and so does picking a chat while the roster search is open.
- After folding to one pane, Android's back button returns to the list (or to the screen above a nested one) instead of closing the app.
- Why: on Android a keyboard that appears or disappears without its animation left the old height behind.
  Requires alpi 0.17.28.

## v0.9.4 — 2026-10-27 — white inputs

- Every input, the composer included, now rests on the raised surface (white in light) with a hairline edge instead of a grey well.
- Focus keeps the fill and only darkens the edge, so typing no longer turns the box into a dark slab.
- Grey now means disabled: a paused or offline composer and a read-only field turn grey with no edge.
  Requires alpi 0.17.28.

## v0.9.3 — 2026-10-27 — a calmer Activity

- A filter chip appears only while it has something in it, and the row goes away when everything is one kind.
- When nothing needs you, one line says so and names the next run.
- The first ten upcoming runs show and Show more reveals the rest.
  Requires alpi 0.17.28.

## v0.9.2 — 2026-10-27 — a console first run

- Welcome, pairing and paired read like a terminal session: one left edge, a terse title, the host and role in mono, and one primary button anchored above the safe area, so there is never a second primary on the screen.
- A camera that is not allowed has its own page with Grant access, or Open settings when the system will not ask again; a link that was already used now says so instead of dropping you into the inbox, and a failure that left the connection saved keeps Open inbox as the primary.
- With a connection already saved, the pairing page offers Open inbox beside Scan QR, and scanning the same code twice no longer starts two exchanges.
- Paired lists two optional rows: Face ID unlock, and Notifications with Enable, which asks the system, shows Open settings after a denial and keeps the first-inbox prompt when you skip it.
- An empty roster is a first-profile page with New profile for an admin and a plain note for a member; on a fold the detail pane only says Their chats open here, and the sidebar is 280 pt.
  Requires alpi 0.17.28.

## v0.9.1 — 2026-10-27 — the exported PDF footer actually prints

- A message or report exported to PDF now shows the alpi footer (mark, profile, server, date): it never printed on iOS, because the system print engine there silently drops a repeating table footer.
- The footer prints once, at the end of the document, instead of repeating on every page.
- An untitled export is now named `alpi-<profile>-<fingerprint>-<day>` instead of just `<profile>-<day>`, so two untitled messages from the same profile on the same day no longer share a file name.
  Requires alpi 0.17.28.

## v0.9.0 — 2026-10-27 — a new icon, an Activity that triages, one scale

- Activity (the phone page and the fold's detail pane) opens on chips with counts and groups failing jobs per profile under sticky headers, with `last ok` when the daemon sends it, a Retry per job and a confirmed Retry all for admins; Upcoming lists only future runs.
- The app icon and the large alpaca wear three paper tones with a bigger mark, and the tinted icon and favicon match.
- The footer is four entries sharing the full width, with a plain dot on the bell and on Activity instead of a count and no version on the phone (Settings > About shows it); an entry hides its label, keeping its accessibility label, when it would not fit, and the Fold sidebar footer is icon-only like desktop's, with the version as plain text; the connection status dot sits on the connection icon's corner.
- Headers and rows line up: the roster alpaca is exactly 20 pt on whole points, conversation rows round their line heights, the back chevron's ink sits on the 16 pt edge, the connection header's search icon and trigger chevron share one right edge, both two-pane headers pad 16 pt with the show-sidebar icon at the same x, the image viewer's close button clears the status bar, and a paused profile asks you to resume in one place, the banner, not again in the composer.
- Every settings row reserves one trailing lane, the fold shows the same grouped cards as the phone, the app settings gain a 3-way theme control, a 4-step text size and a biometric unlock switch, sheets, dialogs, popovers and toasts get thinner edges, and a profile screen the connection does not list closes instead of asking the daemon about it.
  Requires alpi 0.17.28; `last ok` needs 0.17.39, and older daemons simply omit it.


## v0.8.7 — 2026-10-26 — one dialog, one empty state, errors that wait for you

- The model chip opens the effort picker straight away and an effort applies on tap; the chip never cuts the effort.
- A paused or offline composer says why at full contrast, a paused profile offers Resume, and the Connection sheet no longer opens by itself.
- One confirmation dialog for every destructive action, one empty state everywhere, and toasts that sit at the bottom, wrap to two lines and keep an error you can retry until you dismiss it.
- Menus and pickers share one row, a toggle in a menu keeps it open, and the last agent message shows a visible ‘…’ for its actions.
- Floating surfaces get a clear edge, loading states draw the shape of what is coming instead of a grey slab, the selected profile has an accent bar in its own colour, and the footer entries are labelled.
  Requires alpi 0.17.28.


## v0.8.6 — 2026-10-26 — tidier settings, headers and usage figures

- The usage figures stop colliding on a phone: today and the cap share one line, input and output sit on the next.
- A setting's explanation wraps to two lines instead of being cut at the value.
- The section chips fade at the edge that has more; in two panes the back button leads the title, as on the phone.
- Titles, section labels, cards, sheets and notification rows share one 16 pt gutter; the text inside a card does not move.
- On the phone the chat header says model, context used and spend as short text; two panes keep the bars.
  Requires alpi 0.17.28.

## v0.8.5 — 2026-10-25 — failed tool calls stay closed

- A group with a failed tool call no longer opens by itself: it still shows `N failed` and you tap it to read the error.
  Requires alpi 0.17.28.


## v0.8.4 — 2026-10-23 — export any message to a PDF

- **A notification, an assistant reply or a workgroup post can be shared as a PDF, charts and tables included**, or downloaded as Markdown, from the notification menu and the long-press sheet.
- Every page of the PDF carries a footer naming alpi, the profile, the server and the date.
- Workgroup status cards now open the same long-press sheet as other posts.

  Needs a new build (adds a print module). Requires alpi 0.17.28.

## v0.8.3 — 2026-10-13 — charts in chats, notifications and workgroups

- **Charts drawn by your agents appear in the chat, the notification page and workgroup posts**, fitted to the phone's width, in the profile's colour, with a spoken description for the screen reader.

  Requires alpi 0.17.18 for agents to draw them; older daemons' messages are unchanged.

## v0.8.2 — 2026-10-11 — a notification reads as a title, a summary and the detail

- **The push shows who sent it and the title, then the summary,** instead of raw markdown; warnings and failures open with Warning or Failed.
- **A notification's page reads like the desktop's:** @handle · connection · time on top (no more "now ago"), then the title, the summary and the detail at 15 pt, which you can now select. A long bold line is no longer drawn in capitals.
- **The list shows the title on one line and the summary on two,** a clock on every row of a day group, and @alpi for the default profile.
- **Pills follow the desktop chips:** a warning stays neutral with an orange dot instead of an orange tag, and every state pill draws its dot.

  Requires alpi 0.17.5; the summary comes from alpi 0.17.17, and older daemons get one worked out on the phone.

## v0.8.1 — 2026-10-09 — fixes after the first device pass and a sweep

- **Activity stays true after a reconnect and says when it cannot load.** A job that finished while the connection was down no longer shows as running, and a failed first load offers Retry instead of a blank screen.
- **The screen reader and reduced motion are respected.** Toasts are read aloud and Back dismisses them; pulses, sync bars and sheets stop moving; the biometric switch, the key eye and the pairing Back button have names; small controls in the chat reach 44 pt.
- **Long screens fit.** The Needs you band shows one row on a short screen or at large text, the memory editor rises above the keyboard, the typed-confirm dialog scrolls, the settings chips follow the section you land on, and on a fold Notifications and Memories open their page beside the list, like Schedule, Skills and Tools.
- **Smaller fixes:** the notifications count shows its number, a job page holds still while it runs, the default profile is called alpi everywhere, an approval waiting on you stays when the connection details refresh, and a pairing link the system hands over again after it was used no longer reopens the pairing screen.
- **Links and notifications land where they should.** A failed-job notification opens that job's page, an approval or question tap no longer stacks a second inbox, and a draft carried by a link from another app is ignored.

  Requires alpi 0.17.5.

## v0.8.0 — 2026-10-09 — the schedule is on the first screens

- **Activity answers what runs next and what failed.** The Scheduled group becomes Next up, grouped by day with the time on the right. A job that failed is a Needs you row with Run again, and every row opens its job, a running one included, instead of the profile's chat.
- **The inbox shows what waits on you.** A band above the roster lists up to three approvals, questions and failed jobs with their actions, and its title opens Activity.
- **The job page says what is happening.** Its status reads failed, paused or running; Run now becomes Running · m:ss and ends in a toast with View. Ask the agent to change this opens the chat with the job named, and More holds the last output, the id and a typed delete. The list shows each job's last result, marks the running one, searches, retries a failed load and offers New schedule when empty.
- **On a fold, Schedule, Skills and Tools open their page beside the list** once the pane is 760 pt wide; below that they push as before.
- **Smaller changes.** Sessions in the chat header has its own icon and a failed job puts a dot on the menu; profile settings opens on what needs you with a row of chips that jump between sections; Accept, Discard and the Retry buttons reach 44 pt.

  Requires alpi 0.17.5.

## v0.7.6 — 2026-10-08 — a run of deletes keeps one Undo for all of them

- **Deleting several notifications in a row no longer loses the earlier Undo.** Each delete used to replace the toast, so after three quick swipes only the last could be undone while the first two went through anyway.
- **One toast now counts the batch** — “Deleted N notifications” — and its Undo restores every pending row. Each delete restarts the same 5 s window and the rows are deleted together when it ends, matching the desktop wording; an Undo tapped after the window ended says “Already deleted”.

  Requires alpi 0.17.5.

## v0.7.5 — 2026-10-07 — the inbox of every connection stays current

- **Notifications from a connection that is not open refresh the inbox.** Before, a row from another connection, or a warning the daemon files itself, appeared only after reopening the screen or pulling to refresh; with notifications allowed, the notification poll now refreshes the inbox whenever it finds a change, and inbox changes never raise a banner.

  Requires alpi 0.17.5.

## v0.7.4 — 2026-10-07 — the current Anthropic and OpenAI models

- The model picker offers Claude Fable 5.1, Opus 5.5, Sonnet 5.5 and Haiku 4.5, and GPT-6 Astra, GPT-6.1 Sol and GPT-6 Luna; a new profile on an Anthropic or OpenAI key starts on Sonnet 5.5 or GPT-6.1 Sol. A profile that already uses an older model keeps it.

  Requires alpi 0.17.5.

## v0.7.3 — 2026-10-07 — waiting is quiet and in ink

- **The platform spinner is gone** (pull to refresh keeps the system gesture). A page or section that waits shows the alpaca in flat brand ink with what it waits for in words, after 300 ms and for at least 400 ms; controls share one ink arc; still under reduce motion.
- **Lists and readers draw placeholder rows inside the cards they will fill,** and headers no longer say “loading”: the subtitle holds its place until the data lands.
- **A running pipeline draws its chain at once** from the workgroup row and fills it in place when the run arrives; several pipelines, or a blocked or finished run, show placeholder chips; an idle or queued workgroup, or a failed call, shows nothing, as before.

  Requires alpi 0.17.5.

## v0.7.2 — 2026-10-07 — schedules with a description, and counts on what needs you

- **The schedule list and page read like the rest of the app.** Jobs show their title, one line of what they do, their state and the next run, grouped as Needs you, Active and Paused with no cron string in the rows. The page opens on the failure banner when the last run failed, then About, When (the sentence with the cron as a chip), Next, Last run and Runs, and the prompt in its own box.
- **Profile settings flag what needs you.** The Skills, Memories and Cron jobs rows carry a red count and a line saying why ("1 fails lint", "2 over their limit", "1 failed"); the skill and memory pages open on a banner that names the problem and list the flagged ones first.
- Against an older daemon nothing new appears and the rows stay as they were.

  Requires alpi 0.17.5.

## v0.7.1 — 2026-10-05 — pipeline strips show only steps

- Phase chips show completed in green and blocked in red; running keeps its folding object and skipped is struck through, without checks or state words.
- The chat strip shows only the steps, with no pipeline label or run-status suffix. Each step keeps its state and details on hover or tap.

  Requires alpi 0.17.0.

## v0.7.0 — 2026-10-02 — profiles wear their origami

- **A profile wears an origami object in its colour** in the inbox, lists, headers and every empty chat at hero size;
  one that has not chosen shows the kite-base diamond. The appearance sheet picks an object and one of twelve colours
  in a six-by-two grid; the app, adaptive, splash and favicon icons are the alpaca in one flat ink (nine facets for
  the favicon, the iOS tinted icon single-ink). The default profile is always the first row of the roster on the phone
  and the Fold, above Pinned and never pinned. Names in the chat and settings headers take the crease type with a font
  that ships in the app. Workgroup settings show who owns what: every pipeline phase carries its owner's object and
  the current run's state, and each member card lists the phases it owns, with Open, Copy and Remove behind its menu.
  The chat's pipeline strip does the same: it centres on the live phase, every phase is a full-size target that opens
  its owner, task and cost with a jump to the post, a routed repair reads `→ @member`, and the header button shows the
  live phase's owner and the run's progress. Memories, skills, tools and schedules are lists that open pages headed
  by the profile's object: a schedule is a page with Run now and Pause instead of an action sheet and a typed id,
  skill files open, and a memory reads as entries with when each was captured and reinforced.
- **Pairing names each step:** Scan QR opens the camera at once and the first screen says where a link comes from;
  reading the link, reaching the host and signing in are named steps, and each failure says what to do (a used link is
  cleared, any other kept). Paired names the host and the role, Open inbox leaves nothing behind it, a member with
  nothing shared sees whom to ask, and a dropped call or a return to the app re-checks the daemon so offline shows at once.
- **A working profile ripples its own object facet by facet**, its thinking line leads with that object and its colour, and a workgroup is a honeycomb in its hub's colour that
  ripples the same way, outlined when paused; every ripple stops under reduced motion; a paused profile or workgroup, and every object while its daemon is away, unfolds into its grey dashed crease pattern, and a paused name reads in grey; a profile running a job again after it failed reads working, not failed.
- **The accent is ink** (cream on dark, black on light) on neutral greys and flat surfaces (headers end on their seam without a coloured stripe, your messages are a neutral 4 pt sheet without the profile's tint, toasts are flat cards, an approval opens with the asking profile's object and name and keeps red for the warning mark, activity rows lead with the profile's object, settings rows sit in inset tonal groups, the selected roster row on the Fold is the pane's own sheet, pills are tags; buttons, cards, images and code blocks are 4 pt sheets and buttons press by tone, borderless wells for fields and the composer, 4 pt sheets on a paper veil with a seam instead of a shadow), splash included, and the default profile is
  the alpaca in it, also on older daemons.
- **Notifications triage at a glance:** All / Needs you / Unread filters, unread errors and warnings pinned
  on top, swipe a row to mark it unread or delete it with Undo; the page steps up and down the list, keeps Reply (a new
  chat quoting it) and Open job at the thumb, draws digests as entries and a failed run as a card with Run again.

  Requires alpi 0.17.0.

## v0.6.7 — 2026-10-01 — empty states speak in one voice

- **Every empty state now has a sentence-case title and at most one hint sentence ending in a full stop,**
  with no lowercase headings, "none" or dash joining them: "No posts yet", "Start a thread with doc",
  "No profiles or workgroups yet". The same absence reads the same on desktop.
- **The notifications inbox says "No notifications yet"** instead of "Nothing here yet".

  Requires alpi 0.16.1.

## v0.6.6 — 2026-10-01 — no Update button on a daemon that cannot update itself

- **Profile settings shows the manual step instead of an Update button for a daemon that reports it
  cannot update itself** (a Docker or source install): the image tag to set in `docker-compose.yml`,
  or `git pull` and a restart.
- **The connection action sheet drops "Update to …" for such a daemon,** and a failed update names
  the install kind's step instead of listing both.

  Requires alpi 0.16.1; alpi 0.16.19 is what reports the install kind.

## v0.6.5 — 2026-10-01 — a failed refresh says so

- **Pulling to refresh a list that is already on screen now tells you when it failed,** on the
  home list, the sidebar and every settings page that refreshes from the daemon. Before, the
  spinner ended in silence and the old data looked current.
- **A refresh that fails after a save or a create no longer turns that action into an error:**
  saving a profile field, adding a provider, creating a profile or a workgroup and the
  connection actions report their own result only.

  Requires alpi 0.16.1.

## v0.6.4 — 2026-10-01 — Activity comes back after a daemon upgrade

- **Activity reappears after the daemon is upgraded,** without restarting the app. If the daemon
  did not know the Activity list when the app first asked, the app used to stop asking for good;
  it now asks again when the app returns to the foreground, when the event stream reconnects and
  when you pull to refresh on the Activity screen.

  Requires alpi 0.16.1.

## v0.6.3 — 2026-10-01 — errors in plain words

- **The app's own errors read as sentences.** `too-many-connections`, `forbidden`, the closed or
  unreachable connection messages and the rest of the daemon's protocol slugs show as a short
  sentence in the chat, the approval and question sheets, the memory editor and toasts; an error
  the app does not know is shown unchanged.
- **A chat or request refused for too many connections tries again once,** a moment later,
  before the error shows.
- **Model failures arrive as a sentence from the daemon** (rate limit, rejected key, empty
  balance, conversation too long), shown as sent.

  Requires alpi 0.16.1; the model-failure sentences need alpi 0.16.9.

## v0.6.2 — 2026-09-30 — one way into Activity

- **Activity has one entry, in the footer beside the bell,** on the phone and the open Fold alike;
  the duplicate icon in the roster header is gone, matching desktop.
- **The Activity screen says what it shows:** across profiles, not only what is running.
- **Settings, notifications and Activity use the same icons as desktop,** taken from one shared
  map.
- **Unread and Activity counts share one red badge on the icon's corner,** as on desktop, clear of the
  next icon; above nine it reads 9+ and VoiceOver and TalkBack still say the exact number.

  Requires alpi 0.16.1, as v0.6.1.

## v0.6.1 — 2026-09-30 — alpi's process, apart from the answer

- **Thinking and tool steps read as one compact block.** Rows sit close together in one mono
  style, in the order they happened, clearly apart from the answer, and a reloaded conversation
  shows each "Thought for Xs" where it happened with its own text.
- **The process block matches desktop** at 12 pt, flush with the answer.
- **Motion where it was missing.** The Fold and tablet sidebar slides open and closed, thoughts
  and tool groups open smoothly, and the Latest button fades in; all of it respects reduce motion.
- **Tapping a message no longer moves it.** Only a real long press answers, with a short pulse and
  a tick as the menu opens.
- **The notification count shows its number again** at every text size.
- **Opening a tool while it streams no longer closes itself** when the next thought arrives.
- **"Needs you" no longer looks like "working".** Warnings use their own orange.
- **Small buttons are full touch size** (44 pt).

  Requires alpi 0.16.1 to place replayed thoughts exactly; with 0.16.0 they show as one row.

## v0.6.0 — 2026-09-30 — made for the thumb

- **Write real prompts.** Return adds a line and the send button sends. The model and reasoning
  effort sit in a chip in the composer, one tap from any chat.
- **Steps you can open.** Tap a tool step to see its full arguments, its output and how long it
  took, with copy buttons. Reasoning shows "Thinking…" and then folds into "Thought for 7s".
- **Agents at work.** Every profile and workgroup shows when it is working, failed or needs you,
  and Activity lists what waits on you first. Approval notifications carry Deny and Allow once.
- **Feels native.** Haptics on send, long press and approvals, larger touch targets, 16 pt chat
  text, Select text in the long-press menu, and a composer that rides the keyboard smoothly.
- **Tablets and the open Fold** rotate, show the roster in landscape and move between panes with a
  short crossfade.

  Requires alpi 0.16.0 for Activity, step durations and "Thought for Xs"; with an older daemon
  those stay hidden.

## v0.5.8 — 2026-09-30 — one way to show what you picked

- **Every single choice marks the pick the same way**, with the dot the model and voice pickers
  already use. The provider in New profile, the role in New connection and the route in the
  pairing sheet now look and read alike.
- **MCP servers, skills and tools say when they could not load**, with a Retry, instead of an
  empty list. A failed MCP handshake keeps its reason and retries in place.

  Requires alpi 0.15.20.

## v0.5.7 — 2026-09-29 — empty says the same thing everywhere

- **Empty lists and settings use the desktop's wording**, a short sentence with a hint, so both
  apps say the same thing when there is nothing yet.

## v0.5.6 — 2026-09-29 — the unread badge fits its number

- **The bell badge grows with the count** instead of cutting a two-digit number in half; it still
  caps at 99+.

## v0.5.5 — 2026-09-29 — every screen says what happened

- **A chat or workgroup that fails to load says so**, with the reason and a Retry, instead of a
  false "start a thread" or "no posts yet".
- **Offline reads as offline.** The composer says the daemon is unreachable instead of "paused",
  and the home roster says so too instead of claiming the daemon has no profiles; a failed roster
  load shows the reason with a Retry.
- **Jump to latest** appears once you scroll far back in a chat or workgroup.
- **Pull to refresh** on email, MCP, memories, skills, tools and schedule, and a failed pull now
  says so. Email accounts, memories and connections show "couldn't load" with a Retry when the
  read fails.
- **A crash shows a reload screen** instead of a blank app.

## v0.5.4 — 2026-09-29 — sheets that tell the truth

- **A failed save says so.** Model, reasoning, budget, workspace and accent sheets stay open and
  report the error instead of announcing "saved"; every Save shows a spinner while it works.
- **Switches snap back** when the daemon refuses the change or a confirmation is cancelled.
- **The notifications primer shows "Not now" again**, and approvals, questions, pairing and the
  primer no longer treat a stray swipe or a tap outside as an answer.
- **Confirmations match the stakes.** Reversible actions (role, session scope, restart, update,
  email removal) get a plain confirm; only irreversible deletes ask you to type.
- **Budgets validate** and the daily cap can be cleared; the custom accent checks its hex.
- **On the fold and tablets** sheets open as centred dialogs, approvals and questions follow the
  wide layout, and toasts keep a readable width.

## v0.5.3 — 2026-09-29 — settings that load, refresh and answer the hand

Client-only change; the minimum compatible alpi stays 0.15.20.

- **Settings screens draw a skeleton while the first snapshot arrives** instead of a lone spinner,
  and pull down to refresh a profile, a workgroup, the connections list or a connection.
- **Empty counts say what to do next.** No providers, peers or workgroups reads as an invitation
  with the action in the row instead of a bare zero.
- **The phone answers the hand.** A switch ticks, and a typed confirmation buzzes before it
  deletes, revokes or restarts.
- On a narrow screen the usage tiles drop their units so the daily cap and what is left of it
  stay whole instead of being cut off.

## v0.5.2 — 2026-09-29 — a switch where the desktop has a button

Client-only change; the minimum compatible alpi stays 0.15.20.

- **Every on/off setting of a profile, a workgroup or a connection is a switch.** Paused,
  terminal sandbox, sandbox network, auto-read replies, a workgroup's auto-read and a connection's
  enabled state flip from a real switch in the row; the row itself no longer toggles when tapped. Disabling the connection this phone is
  paired through still asks for a typed confirmation.
- **On a fold or tablet the identity is edited in place**, with Draft from AGENT.md, Save and
  Discard beside the text, as on the desktop. The phone keeps its own screen, which drafts and
  saves through the same path.
- **A workgroup's cap is edited from the amount line.** The hub's Edit button sits next to the
  spend; the separate cap row is gone.
- **Providers and MCP servers show as chips on a wide screen**, named in the row instead of counted.

## v0.5.1 — 2026-09-29 — the fold reads like the desktop

Client-only change; the minimum compatible alpi stays 0.15.20.

- **The roster on a fold or tablet takes the desktop's measures.** The sidebar is narrower and its
  names one step smaller, so the pane beside it keeps more room, and its footer gains the theme
  switch the desktop has.
- **On a wide screen the settings header carries the model and the budget** under the title, and
  the chat's meta row separates model, context and budget with the same thin rules as the desktop.
- **Every value in a wide settings row shares one right edge**, whether or not the row opens
  something.
- **The daemon's two actions read as they do on the desktop:** Update alpi and Restart daemon,
  side by side on a wide screen.
- **Tap the model in a chat header to change it.** The picker opens straight away in the
  profile's settings.
- **Connections list the local host first**, with each connection's session count, and an empty
  usage range says so in one line instead of showing a blank chart.

## v0.5.0 — 2026-09-29 — settings as complete as the desktop, a fold that opens into two panes

Requires alpi 0.15.20 for per-device session scope; everything else works with 0.15.x.

- **Profile and workgroup settings now show what the desktop shows.** Usage is a chart, not two
  lines: today's spend, input and output tokens, the daily cap with what is left, fourteen days of
  bars you can tap for the day's numbers, and the 14- or 30-day total. The budget row carries its
  meter, providers are named in place, the ALP section gains the public key with copy, the
  listener port, the pipeline concurrency cap and the profile's workgroups as rows you can open,
  (the port and the network address stay read-only: the daemon accepts those only from its own
  machine),
  and the service section can update the daemon (a Docker or source install is told how to do it
  by hand instead of being reported as updated). A workgroup adds
  its own usage chart, a visible remove button on every member and, while invites are pending, an
  Invitations section with the join command ready to copy.
- **Connections and devices are managed from the phone.** Settings → Connections lists every
  paired app with its role, profiles, devices and 14-day spend. A connection can be renamed,
  promoted or demoted, scoped to profiles, disabled, deleted, or switched to per-device sessions;
  each device can be revoked, and a new device gets a one-time pairing link to copy or share, with
  a provisioning variant that may enrol and revoke its siblings. The local host appears with its
  own usage.
- **A folding phone opens into the two-pane layout.** Two panes start at 600 points wide instead
  of 700, so a Galaxy Z Fold or a Pixel Fold opened flat gets the tablet layout. The roster can
  be hidden from its own header and brought back from the pane it leaves behind; it starts
  hidden on a fold and shown on a tablet, and the choice is remembered. On a wide screen the settings
  screens use the desktop layout: a label column beside each field, section titles with their
  kicker, and a centred column with the desktop's header and accent stripe.
- **What you were typing survives opening or closing the phone.** Two things lost it. The
  composer was remounted when the layout switched between one and two panes; it stays put now, in
  profile chats and in workgroups. And the Android activity now declares the density and size changes a fold
  triggers, so a device whose two screens differ in density resizes instead of relaunching.
- Rows on the narrow cover screen of a fold drop their value under the label at full width
  instead of cutting it in the middle.

## v0.4.11 — 2026-09-21 — a daemon can be renamed on the phone

- **Long-press a daemon → Rename.** The name shown for each daemon was whatever the pairing
  QR carried and could not be changed afterwards without forgetting the daemon and scanning
  again. The connection action sheet now has *Rename* next to *Forget*: a small prompt with
  the current name, save disabled until it is non-empty and different, capped at 64
  characters.
- **Phone-only, like the name always was.** The alias lives in the phone's secure store and
  is never sent to the daemon, which knows this phone by its device token. Renaming keeps
  the token, the active daemon and the pooled socket exactly as they were; outputs and
  notifications re-tag themselves with the new name on the next refresh.
- **No `update` chip on the daemon list.** It sat next to `current` and `offline` without
  being something you could act on from the row. An available update still shows where it
  is acted on: long-press the daemon and the sheet offers *Update to vX*.
  Client-only change: the minimum compatible alpi is unchanged.

## v0.4.10 — 2026-09-20 — readable status, one palette with the desktop

- **The accent is the brand's amber.** `#f0b447` in dark, darkened to `#8a5a0a` in light.
  Mobile no longer darkens it further on its own — the shared value already clears contrast
  on the light ground, so there is one accent across both apps again. The greys, grounds,
  lines and splash screens are exactly the values they were.
- **Your own messages are legible whatever colour the profile is.** They were a solid fill
  in the profile's accent with white text, which a gold or pale accent made hard to read.
  They now sit on a 12% tint of that accent with normal text, so the profile still colours
  the message and the message still reads. Buttons, the send control and selected
  clarification checks pick a foreground that contrasts with whatever accent they are given.
- **Status labels stopped borrowing the colour of status dots.** A dot and a label do not
  need the same contrast; success, warning and danger each gained a text tone that clears
  4.5:1 in both themes, while the dots and tints keep the colour they had.
- **Chat text matches the desktop app.** Same base size and line height for both your
  messages and the agent's, and the same title size across sheets, action sheets and
  confirmations. Sizes still come from your text-size preference, so larger text keeps
  working.
- **The text is Geist and Geist Mono, and the app loads four fewer font faces.** It was
  loading Inter, Geist and JetBrains Mono at startup and drawing only two of the three.
  It now loads the seven it uses, and the pair shares one set of vertical metrics.
- **The home-screen icon is untouched.** The palette applies inside the app; the icon stays
  a black alpaca on white.
- Pipeline runs shown in the app carry their spend, with no change here: alpi 0.15.0 puts
  it in the same payload the app already reads.
  Client-only change: the minimum compatible alpi is unchanged.

## v0.4.9 — 2026-09-15 — a throttled connection says so

- **A daemon that throttles this phone's IP is shown as a temporary block, not as
  a dead daemon or a rejected token.** alpi 0.14.41 closes a socket it is
  rate-limiting with WebSocket code 1013 and the reason `auth-rate-limited`. The RPC
  transport keeps that close code and reason on pooled and streaming sockets, maps
  only that exact pair to a `rate-limited` error and connection state, and lets any
  other 1013 stay a generic close. The daemon banner explains it as a warning with one
  message: *Too many authentication attempts from this IP. Wait a minute and try
  again.* The pairing token and the cached data stay, nothing is forgotten or
  re-paired, and the reason survives whichever order the socket events arrive in: a
  generic `error` before the close no longer wins, and each call or stream ends
  exactly once however many error and close events follow. While the block stands the
  transport itself refuses to open a new socket for that endpoint for a minute and
  answers every caller with the same notice, so data hooks, probes and retries cannot
  hammer the daemon and extend its window. A socket that is already authenticated keeps
  working throughout — cancelling a turn still gets through — because the block stops
  new sockets, not live ones, and only time or unpairing lifts it. A refused socket is
  not a dead daemon: while another *authenticated* socket of that endpoint is still
  carrying frames the banner stays quiet, and the refused socket itself is retired
  before anything asks, so it can never vouch for itself. Every stream exit, including
  an open timeout, runs through one cleanup, so nothing stays counted as live. Dropping or switching an endpoint clears its block and its late close cannot
  touch another one. A throttled pairing shows the notice and keeps the pasted link; a
  throttled chat turn shows it without resending the message. With daemons older than
  0.14.41 the generic behaviour is unchanged. Tests cover the transport mapping in both
  event orders, settle-once, the one-attempt-per-window hold, live-socket awareness,
  endpoint isolation, the probe status, the banner, the pair screen, the chat turn and
  the one-minute reprobe with fake timers. Build 33.

## v0.4.8 — 2026-09-07 — cleanup counts items

- **Reclaim space offers categories that weigh nothing.** The sheet listed a
  category only when it had bytes to free, so a profile with thousands of
  expired workgroup tombstones (empty marker files) read as tidy. Every row now
  shows bytes and items, the confirmation toast counts what it removed, and a
  zero-byte category with items is offered like any other. Requires alpi
  0.14.27 for the tombstones category.

## v0.4.7 — 2026-08-31 — notifications arrive while you are looking at the app

- **Live events now notify.** The app already held an authenticated event stream
  while open and used it only to update the UI; it now also raises the
  notification, so notifiable events from the active daemon land in about a
  second instead of waiting for the next OS-scheduled background check.
- **Catch-up on open and on resume.** Returning to the app checks every paired
  daemon, and keeps checking while it stays open, so the other daemons are no
  longer stuck behind the background schedule either.
- **Notifications are no longer dropped on a failed delivery.** Each event is
  raised first and only then marked delivered, one at a time, so a failure or
  an OS kill mid-batch leaves the rest to be retried rather than discarded —
  where before a whole batch was marked delivered before the first
  notification was attempted.
- **Pairing a busy daemon no longer floods you.** The first check anchors to
  the daemon's current position instead of replaying its retained history.
- **A member pairing no longer costs you admin-only alerts.** When a daemon is
  reachable both as admin and as member, only the admin view advances the read
  position, so events a member is not shown are still delivered later.
- **Delivery starts when you enable notifications.** Nothing is consumed while
  permission is off, so turning it on later works — but it begins from that
  moment rather than replaying what happened before.
- **Member-only pairings notify again.** They were skipped entirely; they now
  poll behind admin routes for the kinds the daemon permits them.
- **Daemons stop starving each other.** The wake budget used to cut the same
  daemons off every time; the starting daemon now rotates between checks and
  a small number of them are checked at once.
- **Approvals that already expired stay silent.** The daemon auto-denies at its
  own deadline, and a banner for a decision already made is worse than none.
- **Notification permission now explains itself before it asks.** After pairing
  you get a short note on what alpi will tell you and that nothing routes
  through a push service, with Enable notifications or Not now; Not now is
  remembered and Settings stays open as the way in later.
- **Settings reports whether delivery actually works** — the worst of your
  paired daemons, not the best, plus when the last successful check ran.

Requires alpi >= 0.14.11, unchanged from 0.4.6. Store builds advance to iOS 31 and Android 31.

## v0.4.6 — 2026-08-28 — conversations lose an implementation detail

- **Profile menus expose user concepts, not execution internals.** The Runs
  sheet is gone; durable runs remain an implementation detail used to keep
  turns resumable and cancellable.

Requires alpi >= 0.14.11, unchanged from 0.4.5. Store builds advance to iOS 30
and Android 30.

## v0.4.5 — 2026-08-26 — choose the image reader

- **Profile Settings now exposes Vision model.** The picker configures
  `read_image` and browser screenshot analysis while ordinary chat remains on
  the profile model; Use main model clears the override.
- **The row is daemon-capability gated.** Connections to older hosts do not
  show a control they cannot persist and read back.

Requires alpi ≥ 0.14.11. Store builds advance to iOS 29 and Android 29.

## v0.4.4 — 2026-08-23 — runs travel with the conversation

- **Streaming turns retain their durable run id.** The phone tracks the same
  execution identity as the daemon instead of treating the transport request
  or saved session as the run.
- **Recent runs are inspectable and stoppable.** A Runs sheet in the profile
  menu shows source, model, status and event count; tapping an active row sends
  the scoped cancellation request and refreshes its state.

Requires alpi ≥ 0.14.8 for `host.runs.list`, `host.run.cancel`, and run ids on
chat stream frames. Store builds advance to iOS 28 and Android 28.

## v0.4.3 — 2026-08-22 — one copy of the shared logic

Internal only — nothing in the interface changes.

- The workgroup marker parsers, the notification body parser, the icon paths,
  the reasoning labels and a dozen small formatters now live once in
  ``common/``, read by both this app and the desktop client, instead of being
  maintained twice. Where the two copies had quietly drifted apart, the
  surviving version is the one the daemon's own vocabulary supports.
- The cloud-provider table existed in three screens with one field already
  disagreeing between them; the approval and clarification queues were the same
  hook written twice. Each is now one.
- The colour, spacing, type and radius scales are now one shared table rather
  than a copy per client, so a scale edited on the desktop can no longer drift
  away from here unnoticed — the four places the two deliberately differ are
  written down and checked.
- A change to either client, or to the shared source, now runs both test suites
  before it can be committed, and for the first time the JavaScript suites run
  in CI at all.

Requires alpi >= 0.12.11, unchanged from 0.3.1.

## v0.4.2 — 2026-08-19 — folding no longer strands you

- **Back works after the screen changes shape.** Opening a conversation on an
  unfolded device and then folding it left you looking at a back chevron that
  did nothing: the two panes had replaced the list rather than stacking on top
  of it, so there was no longer anywhere to go back to and no way to reach the
  roster at all. Back now always moves, and it lands on the place that route
  belongs to — a workgroup's settings returns to the workgroup, a memory file to
  the memory list, a conversation to the list of profiles — in either shape and
  after any number of folds. The edge-swipe back gesture is also switched off
  where the sidebar already shows what you would swipe back to.
- **A profile with nothing in it says so.** A profile you have never written to
  showed a name and an empty line. It now invites you to start, while the
  profiles that need a provider, a model, or that are paused keep their own more
  useful message.
- **A rejected token is explained wherever you land.** When a daemon refused this
  device's token, the chat and workgroup screens said so but both roster surfaces
  stayed silent — and they already knew, since they used that same status to pop
  the connection sheet open. Every surface now draws its wording from one place,
  so a status cannot be explained on one screen and forgotten on the others.
- **A selected row no longer reads as strongly as the line under it.** In dark
  mode the selection fill had exactly the weight of the hairline that separates
  rows, so highlight and divider competed; hover, selection and line now step
  apart as they do in light mode.

Requires alpi >= 0.12.11, unchanged from 0.3.1.

## v0.4.1 — 2026-08-19 — the header stops offering what it cannot finish

- **Pipelines are read from the workgroup, not driven from it.** The launcher in
  the conversation header is gone: as on the desktop client, the phase strip
  reports the run and nothing more. A phase you can reach still jumps to its
  message, and one you cannot now says why — before, any phase looked tappable
  and the jump quietly did nothing when that message was not loaded. The strip
  also names the pipeline, shows whether the run is between phases, blocked or
  completed, and fades its edge where a long chain continues past it, on
  whichever side is actually hiding something.
- **The composer is the desktop composer.** One white card ruled off from the
  transcript, with the attachment and send controls inside its border instead of
  crowding it from either side, so the text runs the full width. Send is a
  rounded square of the same size desktop uses, the border brightens while you
  type, and a tappable **@ mention** sits where desktop puts its hint — the
  keyboard shortcut does not come along, since a phone has no modifier key.
- **The composer no longer double-counts the space above the gesture bar.** It
  was adding its own padding on top of the inset the system already reserves.
- **The workgroup says when its own state is out of date.** If the daemon does
  not answer, a warning now sits above the phase strip and the blocked banner
  rather than leaving both quietly stale, and it stays up while the retry is in
  flight instead of blinking off on every attempt. That last part fixes every
  warning in the app, not only this one.
- **Settings stop pointing at a control that no longer exists.** A hub with no
  launch pipeline explains that nothing starts on its own, and a workgroup whose
  pipeline shape the daemon has retired says so instead of passing for an
  ordinary deliberation group.
- **Corners, sizes and spacing now mean the same thing they mean on desktop.**
  The radius scale had drifted a step out of line, so a component ported from
  the desktop client came out visibly rounder than its twin. Every shared step
  now carries the desktop value, the mobile-only steps say what they are for,
  and a test reads the desktop tokens directly so the two cannot drift again.

Requires alpi >= 0.12.11, unchanged from 0.3.1.

## v0.4.0 — 2026-08-18 — the roster stays on screen

- **Tablets and folds run a two-pane shell.** The app now installs as a real iPad
  app: your daemon, the list of profiles and workgroups, and the Settings /
  Notifications entries live in a sidebar that never goes away, while the
  conversation fills the pane beside it — tapping a row swaps that pane instead
  of pushing a screen over the list, and the back chevron only appears when
  there is somewhere to go back to. The threshold for the second pane holds a
  little slack, so a fold sitting near the boundary doesn't flap between layouts
  as you nudge it. On a tablet, launching the app also opens your most recent
  conversation so the second pane is never empty; a phone stays on the roster.
  Settings and Notifications are now full screens rather than sheets, and the
  connection block, its heading and the chat header now read the same on both.
- **The list is a roster of sections.** PINNED, PROFILES and WORKGROUPS replace
  the All / Alpis / Workgroups chips; the filter field is behind a button
  instead of eating a row of space; and the **+** on a section heading creates a
  profile or a workgroup in a sheet, without leaving the list — the floating
  compose button and the swipe-to-pin gesture are gone (long-press still pins
  and opens settings). Inside a section rows run most-recent-first, with
  profiles still waiting for a provider at the bottom, and an unread row is
  marked by its weight instead of a dot; in the sidebar a workgroup that is
  working right now says so in its row. Everything the app used to call an
  "alpi" it now calls a profile.
- **Opening a profile lands you in the conversation.** You arrive at its most
  recent session; profiles with no history at all are finally listed (they were
  filtered out and only reachable through compose) and open on a composer with
  the model named, not on rows of history that never fill in. If the newest
  session belongs to a connection this device can't read, the app opens a fresh
  thread instead of a permanent loading state. The header names the model
  without its provider prefix, shows context and daily budget as meters you can
  scroll sideways, and its **⋯** now offers pause / resume, auto-read, skills,
  memory, tools, schedule and a manual refresh instead of jumping straight to
  settings.
- **Text size is yours, and it moves the whole app.** Appearance → Text size
  steps through four sizes on top of your OS setting, long-press to reset. Most
  of the type scale used to be fixed when the app launched, so the chat
  transcript, the roster and the marker cards would have ignored the control
  entirely; they follow it now, letter-spacing included. Icons come from one
  size scale at one stroke weight, and the glyphs are the desktop client's own,
  so the two apps read as one family.
- **The keyboard no longer covers what you are typing.** Every text-entry
  screen — chat, pairing, identity, providers, MCP, peers, email, briefings —
  sat behind the on-screen keyboard on Android, and the field moved back into
  place only after you dismissed it. Pressing enter now sends the message
  instead of inserting a line break, the composer's own controls take less room
  than the text does, and the placeholder voice-message button is gone.
- **An answer that finished no longer disappears.** Opening a fresh thread could
  show the reply and then blank it, because the app cleared its own copy as soon
  as a refresh call returned rather than when the saved answer was actually
  there. It now waits for the right conversation to load, recovers a workgroup
  post the same way, and if the transcript truly cannot be read it says so
  instead of leaving an empty turn behind. Sending while a turn is still running
  is refused rather than silently replacing it, and stopping one keeps whatever
  had already arrived.
- **Every sheet closes the same way.** A close icon in the corner plus swipe-down
  — no more hunting for the word "Cancel" — and the sheet slides out over its
  full animation instead of vanishing in a single frame, keeping its contents
  until it's gone. On a tablet, sheets settle as centred dialogs.
- **A daemon you can't reach says so.** Chat and workgroup screens raise a banner
  with a retry, and the composer stays disabled while it's down rather than
  accepting a message that has nowhere to go. Notifications no longer claim
  inbox zero when nobody answered: it reports UNREACHABLE, or PARTIAL with how
  many daemons went missing. A connection that has stopped answering — a
  silently dropped Tailscale path — is retired instead of hanging the next call.
  Pairing links (``alpi://device…``) open the pairing screen with the link
  already filled in.

Requires alpi ≥ 0.12.11 for one-time pairing, unchanged from 0.3.1 — this
release calls no new daemon verb, and the two-pane shell, text size and roster
sections are all client-side. Existing connections and pairings keep working.

## v0.3.1 — 2026-08-07 — keep the key off the camera roll

- **Mobile exchanges a scanned one-time grant before saving anything.** The
  daemon returns a separate permanent device token; only that final token
  reaches SecureStore, while the QR credential becomes unusable immediately.
  Mobile writes that returned credential before probing or registering client
  metadata, so a transient post-exchange failure cannot burn the QR and lose
  the permanent token.
- **Expired, reused and invalid grants fail explicitly.** The user can generate
  a fresh Add device code without deleting the parent connection or affecting
  its other devices.
- **Legacy QR codes still work.** Payloads from older daemons containing a
  final `token` follow the existing probe and registration path.

Requires alpi ≥ 0.12.11 for one-time pairing. Existing connections remain
compatible. Mobile releases before 0.3.1 cannot pair from a new grant emitted
by alpi 0.12.11; update Mobile first.

## v0.3.0 — 2026-07-31 — the recipe declares, the chat runs

- **Workgroup settings now list every declared pipeline**, with the launch chain
  marked. They are read-only: pipelines come from the recipe, so the stage editor
  is gone — changing a chain means editing the recipe and launching again.
- **Start a pipeline from the chat**, where the workgroup is actually driven. The
  daemon writes the opener from the recipe; the app only names the chain.
- **The phase strip follows the chain that is actually running**, names it, and
  disappears when the latest work is not part of a chain.
- **A skipped phase looks skipped**, not completed, and a blocked close no longer
  reads as a green tick.
- **Manual create makes a deliberation workgroup** — it no longer offers a
  pipeline field, because only a recipe can declare one.

Requires alpi ≥ 0.12.0. This release reads only `pipelines` / `launch_pipeline` /
`phase_map`; the retired `pipeline` field is gone from the daemon, so an older
build shows no phase strip against a 0.12 daemon.

## v0.2.20 — 2026-07-29 — cleaner tool calls in chat

- **Tool calls are now one tidy module.** While the agent works you see the
  active call — in the profile colour, gently pulsing — with any earlier calls
  tucked into a collapsible **"+N previous tool calls"**. Once it answers, the
  calls fold into a single **"N tool calls"** line (a lone call stays inline).
- **Reasoning moved below the tools** as one "thinking" block with a one-line
  peek you can expand.
- **Failed calls stand out**: the collapsed bucket shows **"△ N failed"**.

Presentation only — no daemon contract changes. Requires alpi ≥ 0.11.10.

## v0.2.19 — 2026-07-22 — reliable large attachments

- **Attaching a big file no longer drops the session.** Files are size-checked
  before upload — 20 MB general, 2 MB for text files — with a clear "too large"
  message instead of a dead connection, and uploads get the same 60-second
  window as downloads, so a multi-megabyte PDF over Tailscale doesn't time out
  halfway. Requires alpi ≥ 0.11.6 on the daemon for the transport-side fix.

## v0.2.18 — 2026-07-15 — attach any file type

- **The file picker no longer filters by type**: attach any file — a `.fit`,
  an export, an archive — not just images, PDFs and text. The agent opens
  what it can and tells you when a file needs a tool or skill to read.

_Requires alpi v0.10.35+ for opaque-file attachments._

## v0.2.17 — 2026-07-15 — new profiles start on current models

- Creating a profile with an Anthropic or OpenAI key now pins a current model
  (Claude Sonnet 5 / GPT-5.6 Terra) instead of a retired one, and the model
  picker lists the current GPT-5.6 and Claude 5 lineups.

_Requires alpi v0.10.31+ for the refreshed model catalog._

## v0.2.16 — 2026-07-15 — notifications are for admins

- **The notifications inbox is admin-only.** The bell is hidden on member
  connections, and the inbox only queries — and marks read — the daemons where
  this device is an admin. Each connection's role is remembered between
  launches, so admin inboxes from other daemons appear immediately at startup
  instead of only after you open the connection switcher.
- **Background notifications skip member routes.** When one daemon is reachable
  by both an admin and a member credential, alerts now come from the admin
  route instead of being silenced by the member's empty inbox. The "member"
  empty state only shows once a connection's role is actually known — not while
  it's still connecting.

_Requires alpi v0.10.30+ — the member boundary is enforced daemon-side._

## v0.2.15 — 2026-07-14 — devices identify themselves

- Pairing now registers the phone model and app version as its own credential
  under the selected connection, so it appears separately and can be revoked
  without disconnecting the connection's other devices.
- A connection disabled by its host stays paired and is shown as disabled;
  only an invalid or revoked token asks you to pair again.

_Requires alpi v0.10.29+ for connection/device management._

## v0.2.14 — 2026-07-14 — large documents download reliably

- Sharing or viewing a generated file no longer times out on slow
  connections: attachment downloads get their own 60-second window.

_Requires alpi v0.10.28+ for generated files under profile `out/`._

## v0.2.13 — 2026-07-13 — read and edit memory

- **The memory list shows each file's budget %** — AGENT.md, MEMORY.md and
  USER.md report how full they are instead of a raw size.
- **Edit a memory file from your phone** — tap Edit on a file, change it, Save;
  it's live on your next message.

_Needs alpi v0.10.26 for budgets and editing; older daemons show sizes and can't save._

## v0.2.12 — 2026-07-11 — tidy profiles from your pocket

- **Reclaim space on any daemon.** Profile settings gain a "Reclaim space"
  sheet listing what's cleanable — caches, logs, old transcripts — with
  per-category cleanup; destructive categories ask for confirmation first.
  Requires alpi ≥ 0.10.24 on the daemon.

## v0.2.11 — 2026-07-11 — read aloud behaves

- **Stopping read-aloud mid-load can't leak audio anymore.** A slow synthesis
  finishing after you stopped it no longer starts playing on its own.

## v0.2.10 — 2026-07-10 — model tiers from your pocket

- **Fast and deep model rows in profile settings.** Pick a cheap model for
  routine work and a strong one for hard problems, each with its own
  reasoning level; "Use main model" clears a tier back to the default.
- **Replies show which model produced them** when routing sent a turn to a
  different model than the session's.

## v0.2.9 — 2026-07-10 — open attached files

- **Open or share files an assistant attaches to a message.** Tap the file chip
  to fetch it and hand it straight to the system share sheet.

## v0.2.8 — 2026-07-09 — common Markdown stays formatted

- **Messages you send now render common Markdown in the chat transcript.**
  Quotes, inline code, code blocks, tables, headings, and bullet lists now
  appear in your own message bubble instead of as raw Markdown text.

_Client-only rendering fix; works with any daemon version._

## v0.2.7 — 2026-07-06 — read aloud sounds like a person

_Spoken scripts need alpi v0.10.16+; older daemons fall back to plain cleanup._

- **Read aloud and auto-read now speak a real script, not raw text.** The
  daemon rewrites each reply as a short spoken summary in the reply's own
  language — emojis, markdown, tables, code and URLs no longer get read out
  loud, in chats and workgroups alike.
- **Long replies finally play.** Reading a message over 280 characters used
  to fail silently; scripts fit the synthesizer, and the daemon now accepts
  longer texts as well.
- **Cleaner audio everywhere**: the local cleanup also drops emojis, arrows
  and table pipes, and reads links as just their domain.

## v0.2.6 — 2026-07-04 — lighter chats over the wire

_Works with older daemons (falls back to full refetches); incremental sync
and history paging need alpi v0.10.14+._

- **Chats now sync incrementally.** Refreshing a conversation — after a
  reply, a daemon event, or pull-to-refresh — fetches only the turns you
  don't have yet, instead of re-downloading the whole visible tail every
  time.
- **Scrolling back loads history in small pages.** Older turns arrive in
  30-turn chunks; each step used to re-ship everything loaded so far, so
  deep scrolls got heavier the further back you went.
- **Reopening a chat you already visited paints instantly** from the kept
  transcript and just tops up whatever is new.

## v0.2.5 — 2026-07-03 — no more crying wolf on long-running turns

_Needs alpi v0.10.13+ to show "Still working…"; older daemons just show nothing until the reply lands._

- **Reopening a chat while the agent is still working no longer says
  "Interrupted before final reply."** Long turns — the kind that make dozens
  of tool calls — used to flash that message the moment you came back,
  because the daemon hadn't written a reply yet. It now shows "Still
  working…" instead, and only shows "Interrupted" when a turn was genuinely
  stopped (Stop button, Ctrl+C, or a peer cancelling it).

## v0.2.4 — 2026-07-03 — snappier and lighter

_Requires alpi v0.10.5+._

- **Live activity no longer bogs down the app.** A busy daemon (workgroups
  posting, sessions updating) used to re-render the whole app on every event;
  now only the parts that care react, keeping scrolling and typing smooth.
- **Sending a message is smoother**, and long streamed replies no longer get
  choppier as they grow.
- **The home inbox appears faster on launch**, reusing what the connection
  check already fetched instead of asking again.
- **Fixed a crash when opening a workgroup.**

## v0.2.3 — 2026-07-02 — chats open fast + schedule health

_Requires alpi v0.10.5+; fast chat opening needs alpi v0.10.11+._

- **Opening a chat now fetches only the latest turns.** Older history loads as
  you scroll back, so a long conversation no longer ships its whole transcript
  over Tailscale before first paint.
- **Profile Settings skip the slow storage scan.** The snapshot returns without
  waiting for disk sizes (they load separately), so Settings open noticeably
  faster on busy profiles.
- **Each schedule shows its last run** — when it ran and whether it succeeded
  or failed — right in the schedule list.
- **Connections are ordered by recency**, so the daemon you used last is always
  at the top when switching.
- **Chat bubbles got a visual refresh** with directional corners for messages,
  workgroup posts and task markers.

## v0.2.2 — 2026-06-29 — Profile Settings open fast over remote connections

_Requires alpi v0.10.5+._

- **Profile Settings now open from one daemon snapshot.** Detail, usage,
  schedules, workgroups, email, and storage are seeded by one
  `host.settings.profile_snapshot` request, with the older section-specific
  calls kept only as fallbacks when a daemon is missing a section.
- **Remote Settings keep showing useful cached data while syncing.** Transient
  timeouts preserve the last good data instead of flashing empty sections; auth
  and permission failures still clear sensitive data.
- **A slim sync bar now marks Settings refreshes.** Cached sections stay on
  screen while the app refreshes in the background, matching the desktop
  "refresh thread/settings" feedback pattern.
- **Usage is visible on mobile.** Profile Settings show a compact 14-day usage
  summary with cost, token totals, and lightweight inline bars instead of the
  desktop chart.

## v0.2.1 — 2026-06-29 — See an MCP server's tools

_Requires alpi v0.10.5+._

- **Open an MCP server in a profile's settings and see the tools it exposes** —
  name and description for each — not just its command and args. The app
  handshakes with the server live, so the list reflects what it actually
  offers right now, with a brief "handshaking…" state while it starts up.
- If the server fails to start, the error shows in place of the list.

## v0.2.0 — 2026-06-26 — Gateways is now Email

_Requires alpi v0.10.0+._

- **The "Gateways" screen is now "Email".** Profile settings show an **Email**
  row (IMAP · Gmail) that opens the email accounts screen.
- **Manage multiple email accounts.** The Email screen lists every configured
  account; tap **+ Add** to connect an IMAP / SMTP mailbox, or open an account
  to view its settings and remove it. Gmail accounts (added on desktop) appear
  here read-only and can be removed.
- **Chat-app gateways are gone.** Telegram and Matrix were removed from alpi —
  email (IMAP and Gmail) is now an on-demand integration the agent reads and
  sends from, not an inbound gateway.
- **No more "Gateway" subsystem toggle.** The per-profile gateway on/off switch
  was retired with the rename; email is configured account-by-account.
- Completing the Gmail OAuth grant stays on the alpi desktop app for now; you
  can still save the client id / secret from your phone.

## v0.1.55 — 2026-06-25 — notification rendering locked in step with desktop

_Requires alpi v0.9.30+._

- **No behaviour change.** Adds a shared parity guard so the notification body
  renderer stays formatting-identical to the desktop client and can't drift
  silently.

## v0.1.54 — 2026-06-24 — notification reports render like reports

_Requires alpi v0.9.30+._

- **Notification detail now uses the same report-grade body renderer as the
  desktop app.** Agent notifications keep headings, labels, status bullets,
  quotes, tables, code blocks, and inline emphasis instead of flattening the
  body through the generic chat markdown renderer.

## v0.1.53 — 2026-06-23 — scheduled-job failure notifications name the schedule and the reason

_Requires alpi v0.9.29+._

- **A failed scheduled job's notification now says which schedule failed and
  why.** Both the foreground toast and the background notification use the
  job's name and the enriched failure reason (the error, or "agent timed out"
  with the timeout) from the daemon's `schedule.failed` event, instead of the
  cryptic job id and a bare one-liner.

## v0.1.52 — 2026-06-23 — attachments & inline images fixed, per-connection pins, fail-closed notification taps

_Requires alpi v0.9.27+._

- **Attachments and inline images work again.** Uploading a file and
  loading attached or agent-produced images called the daemon with the
  wrong argument shape and silently failed; both now go through correctly.
- **Image previews no longer leak between daemons.** A cached image keyed
  only by profile + path could surface on another connection that happened
  to share the profile name; the cache is now scoped per connection.
- **Pinned alpis are per connection.** Pinning `default` on one daemon no
  longer pins it on every daemon that has a profile of the same name.
- **Notification taps fail closed.** Tapping a notification from a
  connection you've since removed no longer opens the same-named profile on
  whatever daemon is active — chat and workgroup screens refuse to render
  the wrong connection, and switching daemons mid-screen no longer carries
  the previous one's session, attachments or pending stream across.
- **"Open chat" opens the chat that fired the notification** — it now keeps
  the originating connection and session instead of falling back to the
  latest chat on the active daemon.
- **Warning and error notifications show their label** in the detail view
  (the badge read a field the daemon never sends).
- **Budget alerts open profile settings** instead of a dead route.
- Dropped a non-functional "Mute" swipe action and corrected the empty-inbox
  hint that told you to create alpis "on desktop" — you can create them here.

## v0.1.51 — 2026-06-22 — scheduler errors visible, agent-set titles, Opus 4.8, richer skill detail, profile-name traversal closed

_Requires alpi v0.9.27+._

- **Scheduler errors no longer disappear.** When alpi cannot read its
  `jobs.json` (corrupt file, parse failure), the schedule screen now
  shows the daemon's exact error instead of pretending the list is
  empty.
- **Agent-set notification titles surface in the inbox and detail.**
  Push notifications already used the title the agent set; the inbox
  row and the notification detail now do the same instead of guessing
  one from the body.
- **Anthropic catalog refreshed.** Claude Opus 4.8 is the new flagship;
  Opus 4.7 stays in the list as "previous flagship". Matches the
  daemon's catalog.
- **Richer skill detail screen.** Each skill now shows its current
  status (active / invalid / inactive) and the daemon's reason when it
  is not active, the resolved-vs-missing list of `requires_env` /
  `requires_bins` / `requires_config`, and the files inside the skill
  directory (with `secrets/` flagged as locked). Opening individual
  files for preview is still desktop-only.
- **Profile names accept dots, single characters, and reject `..`
  everywhere.** The new-profile form matches the daemon's contract
  (e.g. `build.debug`, `a1` pass; `foo..bar` is refused) with helper
  text spelling out the allowed set.

## v0.1.50 — 2026-06-17 — auto-read speaks the new reply

- **Auto-read speaks the reply that was just generated, not the previous one** —
  on a fast turn it could lag a beat and read the prior message.

## v0.1.49 — 2026-06-17 — interrupted turns are marked

_Requires alpi v0.9.14+._

- **An interrupted message no longer looks like it's still loading.** A turn
  that never got a reply now shows a subtle "Interrupted before final reply"
  instead of appearing as if a response is still on its way.

## v0.1.48 — 2026-06-16 — reasoning reads in execution order

- **Thinking and tools now interleave in the order they happened** (think →
  search → think → read → answer) instead of stacking all the reasoning above
  the tools. Earlier thinking steps collapse to a one-line "Thought for Ns" —
  tap to expand.
- **Calmer live thinking** — a single "thinking · Ns" line shows the latest
  thought while the agent works; tap for the full trace. The shimmer
  placeholder is gone.
- **Screen readers** now announce a grouped tool row as expandable, with its
  expanded/collapsed state.

## v0.1.47 — 2026-06-15 — pause a profile

- **Pause a profile** from its settings (the ··· in the chat header). Paused
  profiles sort last and dim in the new-chat picker, and open read-only with a
  "paused" banner — resume to chat again.

## v0.1.46 — 2026-06-15 — reasoning trace + livelier loading

- **Redesigned the reasoning trace** to match desktop: a live thinking window
  while the agent reasons, then a collapsible "Thought for Ns". A very long
  thought caps to half the screen and scrolls.
- **Refreshed the pending-reply placeholder** — thinking dots over animated
  shimmer lines.
- **Cleaner "Thought" on older sessions** — no more "Thought for 0s" when the
  duration wasn't recorded.

## v0.1.45 — 2026-06-15 — connections recover on their own

- **A dropped connection now reconnects by itself.** While a connection is
  offline the app keeps re-probing and flips it back online as soon as the
  daemon is reachable — no need to reopen the connection sheet.
- **Switching connections refreshes status right away** instead of showing a
  stale online/offline state.

## v0.1.44 — 2026-06-14 — update a daemon from your phone

_Requires alpi v0.9.6+._

- **Long-press a connection → "Update"** upgrades that daemon to the latest and
  restarts it (with a clear note when it's an image-pinned Docker install).
- **An "update" badge** marks connections running behind the latest version.

## v0.1.43 — 2026-06-13 — notifications across every connection

- **Your notifications inbox now spans all paired daemons.** Alerts from every
  connection land in one list, each tagged with the daemon it came from — no
  more switching connections to discover one was waiting on you.
- **The unread badge counts all connections**, so the bell tells you when *any*
  of your daemons needs attention, not just the one on screen.
- **Tap a notification to go straight there** — the app switches to the right
  connection and opens the conversation or note, even from a fully-closed app.
- **Dropped the confusing source tag** (`send msg` / `schedule`) from the list
  and detail — it showed an internal delivery detail, not anything useful.

## v0.1.42 — 2026-06-13 — readable schedule names

_Job titles require alpi v0.9.4+._

- **The schedule list shows a job's title** when it has one, instead of the raw
  prompt — easier to tell your jobs apart. Tap a job to read its full
  prompt/command. The timing chip also drops the redundant "cron" label.

## v0.1.41 — 2026-06-12 — auto-read agent voices

_Requires alpi v0.9.1+._

- **Auto-read replies (per profile)** and **auto-read messages (per workgroup)**
  toggles in Settings — the app speaks each agent message aloud as it arrives.
  Your own messages and directives are never read.
- **Animated sound-wave in the chat header** while a reply is being read aloud —
  tap it to stop the current read.

## v0.1.40 — 2026-06-10 — settings apply on their own

Requires alpi v0.8.18+.

- **Saving settings no longer asks you to restart the daemon.** Subsystem
  toggles and gateway changes saved from the phone now take effect within
  seconds on their own — the old "restart daemon for it to apply" note is
  gone because the manual restart is no longer needed.

## v0.1.39 — 2026-06-10 — survives flaky links and backgrounding

Requires alpi v0.8.17+.

- **Half-dead connections heal themselves.** If the event stream goes silent
  (dropped Tailscale link, network switch), the app notices within a minute
  and reconnects — before, it could stay deaf until you restarted it.
- **Coming back from background resyncs immediately** instead of waiting for
  the next event.
- **Busy workgroups use less battery and data.** Event bursts collapse into
  single refreshes — the inbox and open transcripts refresh once per beat,
  not once per post.

## v0.1.38 — 2026-06-10 — tools list without the "Other" pile

Requires alpi v0.8.16+.

- **Every tool shows under a meaningful group.** The dozen tools that piled up
  in "Other" (semantic search, notify, workgroup posting…) now appear under
  Workspace, Memory, Comms, Agent and Collab.

## v0.1.37 — 2026-06-10 — notifications surface even with the app open

Requires alpi v0.8.14+.

- **Notifications no longer get suppressed in the foreground.** When the agent
  notifies you, the banner now fires even while the app is open — not only when
  it's backgrounded.
- **Alert level in the title.** A notification's type (`warning` / `error`)
  shows alongside the title; `info` stays clean.

## v0.1.36 — 2026-06-09 — reasoning block + cleaner tables

Requires alpi v0.8.8+.

- **The agent's reasoning is now a collapsible block.** While it thinks you see
  "Reasoning…"; once it answers it collapses to "Reasoned for 12s" (tap to
  expand), split into paragraphs — instead of getting lost in the message.
- **Tables read cleanly.** Body rows use the chat background (only the header is
  shaded), instead of a grey fill.

## v0.1.35 — 2026-06-09 — images render in chat

Requires alpi v0.8.7+.

- **Images render in chat.** Both the images you attach and the ones an agent
  generates now appear inline in the conversation.
- **Fixed a crash opening a profile.** Tapping into a profile conversation no
  longer crashes.
- **Cleaner replies.** The redundant file path an agent sometimes printed under a
  saved image is hidden — the attachment already carries it.

## v0.1.34 — 2026-06-08 — files an agent makes show up as attachments

Requires alpi v0.8.6+.

- **Generated files arrive as attachments.** An image an agent produces previews
  inline (tap to enlarge); other files — PDF, spreadsheet, doc — show as a
  labelled attachment, even when the agent sends no text.
- **Cleaner tool output.** A step that produced a file shows a compact
  "Generated · name" line instead of the raw result blob.

## v0.1.33 — 2026-06-07 — images show inline in chat

Requires alpi v0.8.5+.

- **Images now appear in the conversation.** When an agent produces an image, it
  renders right in the reply as a captioned card instead of just a file path —
  in both direct chats and workgroups.
- **Tap to enlarge.** Open any chat image full-screen; tap anywhere to close.

## v0.1.32 — 2026-06-04 — consistent iconography

Requires alpi v0.7.2+.

- **One icon set.** Icons now share a single stroke weight and grid across the
  app, so sheets and rows read evenly.
- **Connection icons.** Remote daemons show a server glyph, local ones a chip —
  matching the desktop app.

## v0.1.31 — 2026-06-03 — attach files to chat

Requires alpi v0.7.2+.

- **Attach files.** A paperclip in the composer opens the file picker; images,
  PDFs, and text files upload to the daemon and the model reads them. Pick,
  review the chip, remove if needed, then send.

## v0.1.30 — 2026-06-03 — tables & code in messages

Requires alpi v0.6.35+.

- **Tables and code blocks render now.** Markdown tables show as native tables
  (header, columns, row separators) instead of raw `|` text, and fenced code
  blocks get a language label and their own framed block.

## v0.1.29 — 2026-06-03 — cleaner pipeline strip

Requires alpi v0.6.35+.

- **Quieter pipeline strip.** Upcoming stages show just their name (no hollow
  circle), the active stage is a pulsing dot in the hub's accent, and only a
  blocked stage gets a filled pill — matching desktop.

## v0.1.28 — 2026-06-03 — pipeline at a glance

Requires alpi v0.6.35+.

- **Pipeline strip under the header.** A workgroup with a pipeline shows its
  stages as a horizontal row of chips — done, current, blocked, or pending — and
  auto-scrolls to the active stage.
- **Tap to jump.** Tap a stage chip to jump to that phase's message in the
  transcript.
- **Calmer status banners.** Blocked and paused banners share one consistent
  style under the header.

## v0.1.27 — 2026-06-02 — blocked workgroups show it

Requires alpi v0.6.35+.

- **A blocked workgroup shows it.** When a workgroup's pipeline halts (a `#done
  BLOCKED · …` close), the workgroup screen shows a banner with the phase +
  reason instead of looking idle.

## v0.1.26 — 2026-06-02 — assign a workgroup pipeline

Requires alpi v0.6.32+.

- **Assign a pipeline to a workgroup.** Workgroup settings shows the ordered
  stages as read-only chips with an "Edit pipeline" row that opens a dedicated
  full-screen editor — add, remove, and reorder stages with ↑/↓ (no drag, so
  it never fights the scroll). The create screen takes a pipeline too. Empty =
  a normal deliberation workgroup; the hub then runs the stages in order.

## v0.1.25 — 2026-05-29 — task sheet reads skips correctly

- **Skips read correctly.** One member passing on a round no longer
  marks the whole task as skipped or counts it resolved — the task
  stays active until the hub closes it.
- **No phantom tasks.** A message that both opens and closes a task is
  shown as plain text instead of a stray entry in the sheet.
- **Cleaner working indicator.** Active tasks show a single pulsing dot
  — tasks sheet, header, and `#working` posts — so tasks read as just
  working, done, or skipped.

## v0.1.24 — 2026-05-29 — task slugs + denied tools

- **Composer enforces `#task #<slug>`.** Workgroup composer validates
  as you type: Send button disabled and an inline warning shows
  until a valid `#<slug>` follows. `#task` without a slug is no
  longer treated as a task anywhere in the workgroup UI — parser and
  `buildTasks` match the new alpi protocol gate. TasksSheet reads
  the slug straight from the post.
- **Denied tools shown muted.** Tools blocked by `tools.deny` in the
  profile's `config.yaml` now show up struck-through with a `DENIED`
  label in the profile's tools list. Opening one shows a banner
  explaining the agent doesn't have access. Previously every
  registered tool looked available regardless.

## v0.1.23 — 2026-05-29 — workgroup transcript polish

Brings the workgroup transcript to parity with desktop and fixes the
"WORKING that never ages" bug on mobile.

- `#task` cards now show the full briefing under the title; `#done`,
  `#working`, and `#skip` render the entire body in markdown
  (paragraphs, lists, bold) instead of clipping to the marker line.
- Slug-aware tasks: `#task #my-slug ...` highlights the slug in bold
  and uses it as the task id in the tasks sheet.
- Stale `#working` (later post from same peer **or** a `#done`/`#skip`
  closure) shows a `WORK` label with a static dot; active `#working`
  pulses the hub-colored diamond.
- Workgroup header now puts a hub-colored diamond next to `@hub_id` in
  the meta line.
- Workgroup messages: borderless bubbles, equal tint for hub and
  members, body rendered with markdown — same look as desktop.

## v0.1.22 — 2026-05-28 — member role surface + restart daemon

Closes the member role on mobile and brings the daemon restart button
that landed on desktop. No device management on mobile — that stays a
desktop-only admin console by design.

- New `useActiveRole` / `useCanAdminEarly` / `useIsAdmin` hooks on top
  of `host.version.role`. AdminGuard wraps every host-settings route
  (`profile/[id]/*` layout + `wg/[id]/{settings,briefing,member}` +
  `/profile/new` + `/wg/new`). Pending probe state renders null so
  admin RPCs don't fire on first mount.
- Member visual gates: gear icons in chat headers, "+ New profile / +
  New workgroup" in ComposeSheet, the inbox row Settings action, and
  the chat empty-state CTA all hide. Empty hero swaps copy to "Ask
  the host admin…".
- New **Restart daemon** row in profile `Settings → Service`
  (admin-only), typed-confirm sheet asking for the word `restart`.
- Approval sheet eyebrow renamed `SANDBOX` → `ALERT` in danger red.

Requires alpi ≥ 0.6.29.

## v0.1.21 — 2026-05-28 — alpi 0.6.28 pairing surface

Cosmetic alignment with the alpi 0.6.28 per-device profile scope
rollout. Mobile's role on this surface stays as token consumer —
admin / scope management lives in the TUI and desktop until `UX.5`
brings parity to mobile.

- Pairing URL `v=2` placeholder dropped from the input field hint
  and parser comment; the parser was already version-agnostic so
  existing paired devices keep working.
- A scoped-member token receives `-32001 forbidden` on out-of-scope
  RPCs via the daemon-side gate. No mobile UI change needed; the
  existing error path surfaces it as a toast.

## v0.1.20 — 2026-05-27 — peers screen refreshes on every action

Same fix as desktop 0.3.26 — the peers screen no longer needs a daemon
push event to drop a revoked peer or hide a discarded invite.

- The peers list re-reads `host.profile.detail` on focus, so returning
  from add / revoke / accept reflects the daemon state immediately
  even if the `peers_changed` event is delayed over a flaky Tailscale
  leg.
- Discarding a pending invite forces an in-place refresh of both the
  pending list and the profile detail.
- `useProfile` now exposes `refreshDetail()` for any screen that needs
  to force a re-read of the heavy companion (peers, models, mcps).

## v0.1.19 — 2026-05-27 — design tokens aligned with desktop

Same clothing-size scale as the desktop CSS variables, so a value that
reads as "lg" in one client renders the same in the other. No visible
shift in everyday screens; a handful of sub-px differences in chat
bubbles, headers and badges get rounded to the nearest token.

- Font sizes collapsed from 21 names → 9 (xxs · xs · sm · base · md ·
  lg · xl · 2xl · display). Same scale as desktop `--fs-*` with one
  extra `2xl: 22` for the Locked / empty-chat heading.
- Line heights aligned with desktop multipliers (tight 1, cozy 1.3,
  normal 1.5, relaxed 1.65) and applied as `fontSize · tier` across
  flowing text. Badges and icon-centering keep their raw pixel values
  because they're layout, not typography.
- A few stray `15.5` / `14.5` / `11.5` font sizes and a couple of bug
  `fontWeight` strings (those don't apply to Inter loaded by family)
  are fixed.
- Four unused design-system primitives (`Eyebrow`, `SearchField`,
  `Switch`, `SwitchRow`) and the dead `Geist` fallback font family are
  removed.

## v0.1.18 — 2026-05-27 — ask_user clarification sheet (UX.1)

When the agent calls ``ask_user`` on a daemon paired with this
device, mobile pops a native sheet with one button per choice
instead of asking via numbered chat text.

- New ``ClarificationSheet`` (rendering) + ``useClarificationQueue``
  (state + RPC) under ``src/features/clarification/``. Mirrors the
  approval-sheet pattern.
- Subscribes to ``clarification.request`` /
  ``clarification.resolved`` on the live event stream and fetches
  ``host.clarification.pending`` whenever the active endpoint
  changes so cold-start clients pick up in-flight requests.
- An "Other…" affordance swaps in a text input when the user wants
  to answer outside the enumerated choices; closing the sheet sends
  a clean ``User cancelled clarification.`` so the daemon resolves
  the model's Future cleanly.

Requires alpi ≥ 0.6.18.

## v0.1.17 — 2026-05-26 — drop the TTS autoplay toggle

Audio playback is already a per-message action (the play button in
each bubble). The separate autoplay row in profile settings was
redundant and only made sense when the daemon was the player — now
it's gone.

- Profile → Voice loses the **Autoplay** row. Voice picker stays;
  audio delivery is up to the message UI.
- The mobile client no longer calls ``host.voice.autoplay``. Older
  daemons that still register it are unaffected; new daemons reply
  ``method-not-found`` to anything that calls it.

Requires alpi ≥ 0.6.12.

## v0.1.16 — 2026-05-25 — Outputs inbox replaces Activity

The bell icon now opens a real inbox of proactive messages, not
a transient event log. Every ``send_message`` and every schedule
failure is a durable row you can come back to — survives reboots,
app kills, and the OS clearing the notification tray.

- New ``Outputs`` screen at the bell-icon target. Pull-to-refresh,
  ``Mark all read`` in the header (with a live unread count
  beside the title). Auto-refreshes when the daemon emits
  ``output.created`` / ``output.updated``.
- Tapping a row opens an output detail screen with the full body,
  source (``send_message`` / ``schedule``), severity, delivered
  channels, ``Copy``, and a contextual ``Open chat`` / ``Open
  schedule`` button when applicable.
- Opening a row marks it read; ``Mark all read`` clears every
  ``unread`` across the active daemon's profiles via
  ``host.outputs.mark_all_read``.
- ``agent.message`` and ``schedule.failed`` notifications now
  honour the daemon's ``deep_link`` (``/outputs/<profile>/<id>``)
  and land you on the persisted row instead of a chat window.
- The old ``Activity`` event-history sheet is gone — events are
  internal transport now, the inbox is the surface.

Requires alpi ``v0.6.11`` or later (older daemons don't ship
``host.outputs.*``).

## v0.1.15 — 2026-05-25 — cold-start probes only the active daemon

Cheaper, more honest startup: the cold-start path no longer
probes every saved connection on launch — that was wasted work
since per-row status is only ever shown inside the connection
sheet.

- ``EndpointProvider.refresh()`` loads from SecureStore and
  probes the active endpoint only. New ``probeAllConnections``
  handles the full-list refresh and fires on
  ``ConnectionSheet`` open. Non-active rows stay ``unknown``
  until that surface is visible.
- ``ConnectionSheet`` triggers ``probeAll`` in a ``useEffect``
  gated on ``open`` so the network cost lands at the moment
  the user actually wants to pick.
- Cold-start failure auto-opens the connection sheet once
  (``useFireOnce`` hook) so the user can switch or pair instead
  of landing on an offline-only inbox. Later blips do not
  re-pop the sheet.

## v0.1.14 — 2026-05-24 — stop notification flood

Several independent fixes that together kill the "same
notification fires many times" symptom.

Requires alpi ``v0.6.6`` or newer for the daemon-identity piece;
the rest works against any daemon.

- ALN now claims events in the persisted cursor BEFORE attempting
  to fire the notification. The previous order (fire → on success
  → commit) was fragile: Android Doze can kill the background
  task between ``scheduleNotificationAsync`` (notif already
  delivered to the OS) and ``SecureStore.setItemAsync``, leaving
  the seq uncommitted → next wake re-fetches the same events and
  re-fires. Trade-off: a rare OS kill mid-task may now lose one
  notification rather than dup it forever.
- ``runPollOnce`` dedupes connections by daemon identity
  (``device_id`` from ``host.version``), not by ``(ip, port)``.
  LAN address + Tailscale address pointing at the same daemon
  now collapse to one poll. Re-pairings the user collected
  during cleartext debugging are also collapsed. Same-daemon
  ties resolve to the most recently added connection
  (``added_at``).
- Per-daemon state (``afterSeq`` / ``seenIds``) is keyed by
  ``daemon:<device_id>`` instead of ``connection.id``. Re-pairing
  the same daemon no longer resets the cursor.
- In-memory mutex on ``runPollOnce``: a second wake-up while the
  first is still running returns ``{skipped: 'in-flight'}``
  instead of starting a second concurrent poll.
- ``chat.turn_done`` removed from ``NOTIFIABLE_KINDS``: every
  assistant turn was emitting one, flooding the lock screen
  with redundant noise. Real "user got a message" still fires
  through ``agent.message``.
- Pairing rejects a daemon that answers ``host.version`` without
  a ``device_id`` (instead of saving a half-functional connection
  that ALN would then ignore). ``saveConnection`` refuses entries
  without a ``deviceId`` and ``loadConnections`` filters any
  legacy entry lacking one. ``unpair()`` and ``signOut()`` also
  wipe the legacy ``alpi.endpoint`` SecureStore key for hygiene.

Logic split across pure helpers (``groupConnectionsByDaemon``,
``alnStateKey``); regression tests cover group-by-daemon + route
failover, claim-before-fire ordering, in-flight mutex, no-event
skip, permission bail, no-``chat.turn_done``, and
``alnStateKey`` requiring a ``deviceId``.

## v0.1.13 — 2026-05-24 — your message stops showing twice while streaming

Since alpi v0.6.2 the daemon writes a *stub* turn (with the user
text but an empty assistant) into session.json as soon as the
user message lands, so paired clients see the message
immediately. Mobile didn't account for that: while the agent was
still streaming, the stub from `turns` and the optimistic
`pendingTurn` from useChatSend both rendered → you saw your
prompt twice. As soon as the assistant finished, the stub got
filled in and the duplicate collapsed.

- ChatList's turn merge moved into a pure
  `mergeStreamingTurn(turns, pendingTurn)` helper. Single rule:
  if the last persisted turn has the same `user` and an empty
  `assistant`, treat it as the stub and merge `pendingTurn`
  into it; otherwise just append `pendingTurn`. Text identity
  is not used as a turn id — sending the same text twice in a
  row no longer eats the second message.
- A transient 1-frame visual duplicate during the
  done→pendingTurn-clear swap is accepted; swallowing a
  legitimate repeat is worse.
- 7 regression tests cover the stub merge, the same-text-twice
  case, the post-stream duplicate-is-acceptable case, and the
  defensive null-turns paths.

## v0.1.12 — 2026-05-23 — long-press Edit and Retry actually do something

Both chat and workgroup screens forgot to wire `onEdit` and
`onRetry` on the MessageActionsSheet, so the Edit / Retry /
Ask again rows were no-ops.

- Chat user message → Edit prefills the composer; Retry re-sends
  with `rewrite_from_turn` so the daemon truncates back to that
  turn (matches desktop).
- Chat assistant message → Ask again re-sends the *original
  user prompt* (carried in `target.retryText`) with
  `rewrite_from_turn`. Previously it would have echoed the
  assistant text as the new prompt.
- Workgroup own messages → Edit + Retry (re-post; workgroups
  have no truncate primitive). Workgroup foreign messages →
  only Copy (Ask again hidden — re-posting another peer's text
  on your own account is the wrong default).
- Composer accepts `seedText` + `seedKey` props for external
  seeding without lifting state.
- Action visibility lives in `messageActions.buildMessageActions`
  with regression tests covering each (kind, retryText)
  combination.

## v0.1.11 — 2026-05-23 — workspace edits stick in the sheet

- The workspace sheet now accepts external `initialValue`
  updates only while the user has not typed: if `initialValue`
  arrives async after the sheet opens (e.g. via
  `host.profile.detail`), the field hydrates; once the user
  starts typing, further external updates are ignored until the
  next time the sheet opens. Logic in `lib/sheet-value`,
  covered by five regression tests.

## v0.1.10 — 2026-05-22 — notification deep link lands on the right chat

Requires alpi ``v0.6.5`` or newer for the daemon side of the fix
(older daemons still emit the broken path; the mobile fallback
below covers them).

- Tapping a notification with an ``agent.message`` or
  ``chat.turn_done`` payload now routes to the profile's chat
  (``/chat/<profile>``) instead of a non-existent
  ``/chat/<session_id>`` (the chat route reads ``[id]`` as a
  profile name, so the session-id path resolved to a "profile
  not found" / unmatched-route state).
- The ``session_id`` continues to travel in the notification
  payload so the chat screen can pre-select that session once it
  mounts.

## v0.1.9 — 2026-05-22 — Android cleartext for local daemons

Pairing on Android always returned "Daemon unreachable" against a
daemon on the Tailscale / LAN / Umbrel network. Android 9+ blocks
cleartext WebSocket traffic by default; iOS allowed it, so the
issue only surfaced on Android (e.g. a Samsung S25 on Tailscale).

- ``expo-build-properties@55.0.14`` added; ``usesCleartextTraffic:
  true`` configured inside the plugin entry. Expo SDK 55 routes
  this property exclusively through the plugin — a top-level
  ``android.usesCleartextTraffic`` in ``app.json`` is silently
  ignored. Verified with ``expo config --type introspect`` that
  the AndroidManifest receives ``android:usesCleartextTraffic='true'``.
- Requires a fresh EAS build to land (native manifest change).

## v0.1.8 — 2026-05-22 — pairing fixes

Requires alpi ``v0.6.4`` or newer for the daemon-name fix; the
unreachable bug works against any daemon.

- Pairing no longer always reports "Daemon unreachable" — the
  reachability check was comparing the wrong shape (regression
  since v0.1.0) and every pair attempt fell through to the error
  branch even when the daemon was up. Five regression tests added.
- The connection label is now the daemon's own ``device_name``
  (set via ``alpi setup``), not the label the pairing URL carried
  for the device being paired. So pairing your iPhone to your
  Macbook.Pro daemon shows "Macbook.Pro", not "iPhone".

## v0.1.7 — 2026-05-22 — instant fire feedback

Requires alpi ``v0.6.3`` or newer.

- Tapping "Fire now" on a schedule shows an immediate
  ``Schedule X started`` toast (matched to the desktop style)
  instead of holding the action sheet open until the agent
  finished. The job's result still arrives through the usual
  notification, and failures surface through the existing
  schedule event path.

## v0.1.6 — 2026-05-22 — leaving a chat no longer kills the work, lighter activity UI

Requires alpi ``v0.6.2`` or newer. Long-running tools (research,
deep web fetches, etc.) now survive screen exits, and the chat
view drops a couple of redundant activity indicators.

- Navigating away from a chat closes the local WebSocket but does
  NOT tell the daemon to interrupt. The tool finishes on the
  daemon side; come back later and the full reply is there,
  loaded from the persisted session.
- New ``detach()`` on the stream handle, used by ``useChatSend``
  on unmount. The explicit cancel button keeps cancelling.
- No more spinner inside a running tool row — the existing pulse
  already conveys "this is the one running".
- The "thinking" dots now only appear in the brief window between
  the user message and the first tool call (or first assistant
  text). After that, the pulse / streaming text takes over.

## v0.1.5 — 2026-05-22 — agent.message ambient notifications

Requires alpi ``v0.6.1`` or newer. The mobile app now surfaces the
new ``agent.message`` host event as a local notification, so any
``send_message`` call the agent makes via the default ``alpi``
channel lands as a native banner without any gateway in the middle.

- ``agent.message`` added to ALN's ``NOTIFIABLE_KINDS``. Title is
  the payload's ``title`` (falls back to a connection / profile /
  severity composite). Body is the payload's ``body``.
- Tap deep-link: ``data.deep_link`` wins when present; otherwise
  routes to ``/chat/<session_id>`` if the agent attached one. Falls
  back to the inbox root when neither is available.
- ``schedule.done`` is intentionally NOT in ALN's notifiable set.
  Successful schedules are activity/history only; jobs that need to
  wake the user call ``send_message(channel="alpi")`` explicitly.
  ``schedule.failed`` remains notifiable.
- The dev-only "Test notifications" route under Settings includes
  an ``agent.message`` sample so the deep-link routing can be
  verified locally with a single tap.
- ``wg.mention`` removed from the notifiable kinds list. Peer
  mentions in a workgroup are intermediate activity — waking the
  user breaks the ``#task``/``#done`` autonomy model. The event
  still flows through the live subscription; inbox / unread surfaces
  can use it. Only the native banner is gone.

## v0.1.4 — 2026-05-21 — AX Local Notify (ambient notifications)

Requires alpi ``v0.5.8`` or newer. The mobile app now surfaces
events from your paired daemons as local notifications, even when
the app is closed — without using Apple/Google push infrastructure
and without any Satoshi-operated relay.

- Background polling via ``expo-background-task`` (iOS BGTaskScheduler,
  Android WorkManager) wakes the app every 15–60 min (system-paced).
  Each wake-up calls ``host.events.history`` over Tailscale across all
  paired connections and renders local notifications for new events.
- Notifiable kinds: ``wg.mention``, ``wg.done``, ``chat.turn_done``,
  ``approval.request``, ``schedule.done``, ``schedule.failed``,
  ``budget.threshold``. Everything else (plumbing events) is filtered
  out so the notification stream stays signal-only.
- ``chat.turn_done`` covers the canonical case: you kicked off a
  long-running research / multi-tool task in a profile, closed the
  app, and want a notification when it finishes. Only emitted for
  user-initiated turns that crossed a noise floor (any tool call OR
  ≥5s elapsed), so quick ``hola → hola`` exchanges don't ping.
- Foreground gating: while the app is active, ALN does NOT fire
  native notifications — the existing in-app event stream (toasts,
  modals, inbox refresh) handles those. Background-only delivery
  avoids duplicates and keeps the foreground experience uncluttered.
- Settings shows the OS notification permission as the single
  productive control (tap to request / status pill). The OS-level
  permission is the only gate: granting it activates ambient
  notifications; revoking it from iOS / Android settings is the only
  "off switch". No alpi-side toggle to keep out of sync. Dev builds
  also expose a "Test notifications" route under Settings for sample
  payload / deep-link checks; that route is hidden in production and
  redirects to home if accessed by URL.
- Background polling refuses to advance cursor when the OS
  permission is not granted — events stay re-fetchable until the
  user grants permission, so nothing is lost between revoke and
  re-grant cycles.
- Tapping a notification deep-links into the right screen: workgroup
  screen for mentions/dones, profile schedule for cron results.
- Seq-based cursor with idempotent dedup. Re-pulls of historical
  events do not re-notify. State is per-connection so two paired
  daemons stay independent.
- Dev-only "Test notifications" surface (``__DEV__`` gated, hidden
  from Settings in production, redirects to home if accessed by URL):
  one button per notifiable kind that fires a sample notification with
  a synthetic payload. Verifies styling, permission flow, and deep-
  link routing behavior. Native scheduling errors are NOT silently
  eaten — the dispatch result is surfaced via toast.
- Trade-off documented honestly: latency is 15–60 min on iOS
  (system decides), and delivery is opportunistic, not guaranteed.
  Instant alerts still belong on the Telegram/Matrix gateways.

## v0.1.3 — 2026-05-21 — reasoning effort in profile settings

Requires alpi ``v0.5.4`` or newer. On older daemons the row stays
hidden.

- Profile settings expose a reasoning effort sheet
  (``Default / Low / Medium / High``) right under the model picker,
  for OpenAI o-series, Claude 3.7+ / 4+, Gemini 2.5+, DeepSeek R1,
  and any OpenRouter route.
- The row only appears when the picked model supports reasoning;
  swapping to an unsupported model clears the value automatically.
- Mid-chat model overrides from the composer don't carry effort.

## v0.1.2 — 2026-05-21 — approval sheet for caution commands

Requires alpi ``v0.5.1`` or newer. On older daemons the sheet stays
dormant.

- Caution commands (recursive `rm`, `sudo`, force-push, …) now open a
  sheet with four choices: allow once, allow this session, always,
  deny. Previously these only worked from the TUI.
- Opening the app mid-prompt or switching to a daemon that already
  has a pending prompt shows it immediately.
- The sheet pops automatically if another paired client answers
  first.

## v0.1.1 — 2026-05-21 — endpoint switch hardening + skeleton polish

Requires alpi ``v0.4.52`` or newer. No daemon contract change.

- Endpoint switching no longer renders the new daemon header over the
  previous daemon's data. ``usePolledCall`` resets snapshots
  synchronously on cache-key changes, guards stale listeners, and
  ``useProfile`` clears heavy profile detail when the endpoint changes.
- Inbox, sessions, and chat loading states now use skeletons that match
  the final row/message geometry. ``SkeletonBar`` provides the shared
  native-driver pulse primitive.
- Tool calls now match desktop behavior: adjacent same-name calls group
  behind one ``×N`` row with per-call status dots and expandable
  children.
- Added endpoint-switch tests for stale query data and profile detail
  bleed. 78/78 tests pass.

## v0.1.0 — 2026-05-20 — first cut (SDK 55, design tokens, workgroup flow, 76 tests)

First public mobile release. Expo SDK 55 + React Native 0.83 +
React 19.2 on the New Architecture. Establishes the host-plane
client surface (chat, sessions sheet, workgroup detail), the
design-token system shared in spirit with desktop, and the
endpoint-context plumbing that talks to remote ``alpi`` daemons
over Tailscale-authenticated WebSocket.

Foundations for everything that follows ship in this release:
``EndpointProvider`` with per-endpoint WS pool dropping on
switch, the module-level cache in ``useDaemonData`` keyed by
``(endpoint.id, method, params)``, ``ChatSkeleton``, secure
token storage via ``expo-secure-store``, pairing via QR
scanning, biometric unlock, and the initial 76-test vitest +
node-runner suite covering RPC framing, schedule formatting,
read-state, profile-readiness, and the chat send watchdog.
