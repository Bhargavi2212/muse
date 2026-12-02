# Demo video script (~3 min, ~430 spoken words)

Record at 1440×900, browser zoom 110%, your real voice, captions on YouTube. Record scenes in any order and cut them together; scene 6 (upload) can be recorded last. Say Meta's feature names out loud where marked **(say)**. Numbers below are from the committed eval files; check the screen matches before recording.

Before recording: local app running; register = Baldor product database copy (226 motors) loaded; a folder with ~20 Baldor PDFs ready for the trial; VEL11307A.pdf ready for scene 6. Paid cost of the whole recording ≈ $0.04.

---

## 1. The problem (0:00–0:20) · screen: public link, Start screen
> "Every plant keeps a list of its motors and their ratings, typed by hand from manufacturer PDFs. When that list is wrong, the wrong spare gets ordered, or a motor that isn't explosion-proof goes into a hazardous area.
> [Only if true, in your words: I built equipment-health models for plants, and bad nameplate data is where they broke.]
> This is Datasheet Backlog: one Muse Ember agent per datasheet, checking every number."

## 2. Start a real run (0:20–0:45) · screen: LOCAL app, Start
Pick the 20-sheet folder, show the estimate, press **Trial first · 20 sheets**.
> "I point it at a folder of datasheets. It finds 20, compares them with our records, and estimates the cost before spending anything: about three cents. Start."

## 3. Watch Ember work (0:45–1:15) · screen: Live run, then one sheet's "What Ember did"
> "Each sheet is one call to Muse Ember through the **Responses API (say)**. Ember reads the text, drafts the 15 ratings as **structured output (say)**, then uses **function calling (say)**: it runs our physics check, searches the sheet, and when the text isn't enough it asks to see the page itself as an **image file input (say)**. Repeated instructions hit the **prompt cache (say)**, so a sheet costs about a tenth of a cent."
Open one sheet → point at the steps: "checked the numbers… looked at page 4 as an image… 15 ratings read."

## 4. The problem a person must see (1:15–1:45) · screen: public link, queue → CCPX18346T
> "We ran all 3,433 Baldor datasheets for $4.42. Ember found 1,758 places that need a person, most important first.
> This one: page 2 says explosion-proof. Pages 6 and 8 say it isn't. Our records say it isn't either: they copied the wrong page. Ember kept explosion-proof and shows me both pages. I confirm with one key."
Click Page A / Page B tabs, then (in the local app) **Keep XPFC**.

## 5. Export (1:45–2:00) · screen: Export
> "Every decision is logged with before and after, and goes straight into a Maximo import file."
Show the maximo.csv preview and the audit trail line.

## 6. A new datasheet arrives (2:00–2:25) · screen: LOCAL app, Check a new datasheet → VEL11307A
> "When a new datasheet arrives, I drop it in. Ember reads it and compares it with our records: 14 ratings match, one doesn't. Our records say power factor 96; the sheet says 90, on page 2, and Ember says why they differ. I take the new value, and it's in the export with its audit trail."

## 7. How we know it's right (2:25–2:55) · screen: public link, Evidence
> "We hid the answers for 200 motors before running: Ember got 96 of every 100 ratings exactly right.
> On 50 datasheets from brands it was never tuned on, it got 98 of 100. A parser built for Baldor's layout got 10, and on Baldor's own layout that parser does almost as well as Ember. So the point isn't copying; it's checking.
> Two independent AI checkers compared 30 of its warnings with the PDFs: 23 were real, and 11 worth a planner's time. I checked 5 myself and agreed with all 5. And we list what it can't do yet, right here."
Scroll to "What it can't do yet".

## 8. Close (2:55–3:05) · screen: Start screen of the public link
> "Datasheet Backlog. Every number checked, every number linked to its source. The link, the code and every result are public."
