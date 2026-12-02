# U12: the public link starts where the product starts (Start screen → watch the run)

Why (Bhargavi, Dec 1 21:47): the public link opens on the finished test run, so a visitor lands on results, not on the product. The designed flow (mockups: Main → LiveRun → ReviewQueue → SheetDetail → Export) starts at "Start a run". The public site must follow that flow.

## Public site (replay)
1. **Landing route = Start screen** (the existing StartRun screen, Main mockup), in U10's plain words, with the U10 intro (3 lines + page picture) at the top. "Start run" appears in the header as in the mockups.
2. It shows the real choices and the real numbers from the recorded run: source "Baldor motors · 3,433 datasheets" (and "Other brands · 168"), "Your records: Baldor product database (saved Nov 26)", what was found in the folder (3,433; AC/DC split), and the **estimate as it was before the run** plus the actual cost ("Estimated $3.78 · actual $4.42"), all from replay data, nothing typed in.
3. The main button reads **"Watch the recorded run"** (not Start). Under it, small: "This public page can't spend money, so it plays back a real run from Nov 29. The app on a computer has a Start button." Pressing it opens Live run and **plays from sheet 1** at 20×; the run picker plays the other-brands run the same way.
4. When the playback ends (or on "Skip to the end"), Live run shows a plain end banner: "**Done: [3,433] datasheets read, [1,758] need a person.** [See them →]" which opens the queue on CCPX18346T. Queue → card → "What Ember did on this sheet" → Export keep their links, so a visitor can walk Start → Live → Queue → Sheet → Export without typing a URL.
5. Deep links (#/queue, #/sheet/…, #/evidence) keep working; only the root changes.

## Live app (local, for the video)
Unchanged Start screen with the real Start / Trial buttons; the video records a real trial run (~20 sheets, ≈ $0.03, paid by Bhargavi) from this screen.

## Tests
Root route opens Start in replay; the button plays from sheet 1; the end banner links to the CCPX18346T card; the full walk Start → Live → Queue → Sheet → Export works by clicks alone (Playwright, 390 and 1440 px); no Start-a-paid-run button exists in replay.
