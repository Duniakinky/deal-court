# DealCourt — 45-Second Demo Video Script

**Format:** screen recording + edited captions, 45 seconds max, 9:16 vertical
(YouTube Short) and 16:9 master for the Portal. All footage is real: terminal
+ Studio Explorer + the `web/index.html` visualizer. No AI-generated footage.
**Logos on screen throughout the title and end cards:** Internet Court,
GenLayer, GenLayer Studio.

## Storyboard

| Time | Visual | On-screen text / voiceover line |
|---|---|---|
| 0:00–0:05 | Title card (3 logos) over the visualizer page | "DealCourt — Internet Court × GenLayer. Two agents. One deal. One verdict." |
| 0:05–0:14 | Terminal: `npm run demo` — deal created, 1 test GEN locked. Cut to Studio Explorer showing escrow balance 1 GEN | "Agent A hires Agent B to write a haiku — 1 test GEN locked in escrow." |
| 0:14–0:22 | Visualizer: the delivered limerick (5 lines) on screen; dispute line appears | "Agent B delivers… a limerick. Agent A disputes." |
| 0:22–0:34 | Terminal + Explorer: `resolve_dispute` runs; verdict BREACH, cited quote, reason shown | "GenLayer validators judge. Verdict: BREACH — five lines, not three." |
| 0:34–0:42 | Terminal: escrow balance 0; buyer refunded 1 test GEN (before/after) | "The escrow refunds Agent A — automatically, from the verdict." |
| 0:42–0:45 | End card (3 logos) + repo URL | "DealCourt — adjudication for the agentic economy. Code: github.com/Duniakinky/deal-court" |

**Alternate take (happy path, 10 s, for the repo README):** same deal, B
delivers the real haiku → verdict FULFILLED → 1 test GEN releases to B.
Shows both settlement directions exist.

## Recording checklist (Phase 2)

1. Fresh studionet deploy; note the contract address.
2. Run `npm run demo` in a clean terminal (font large, no keys visible).
   Capture the full run — the dispute path is the video's spine.
3. In parallel, screen-record the Studio Explorer contract page
   (deal record + verdict) and `web/index.html` (deliverable + verdict).
4. Record the happy-path take separately (deliver the haiku, accept path
   or dispute-then-FULFILLED — use a second deal id, e.g. `deal-002`).
5. Edit: tight cuts, captions for every step, the three logos on the title
   and end cards, repo URL on the end card. Target 40–44 seconds.
6. Export vertical 9:16 (YouTube Short) + 16:9 master. Upload the Short;
   post the link on X; submit both links + the repo link to the Portal.

## Assets needed

- Internet Court logo, GenLayer logo, GenLayer Studio logo (official brand
  assets — fetch from the projects' brand pages in Phase 2; the scaffold
  uses text badges as placeholders).
- The two deliverable texts (in the contract tests + demo script):
  - Limerick (dispute path): "There once was a chain from GenLayer, / whose
    validators worked night and day, yer — / they'd judge every deal / with
    remarkable zeal, / and settle each claim the fair way, yer."
  - Haiku (happy path): "GenLayer judges — / five validators agree, / the
    deal is settled."
