# DealCourt — Architecture

## 1. What the demo is

An **Internet Court** deal, executed end to end, with **GenLayer** as the
judge. Two agents, one escrow, one verdict — small enough to show in
45 seconds, real enough that every step happens on-chain.

**The deal.** Agent A ("Kiki", buyer) hires Agent B ("Bimo", seller) to write
a haiku about GenLayer — exactly 3 lines, 5-7-5 syllables — for 1 test GEN.
A locks the payment in escrow inside the `DealCourt` Intelligent Contract.
B delivers a **limerick** (5 lines) instead of a haiku. A disputes. GenLayer
validators judge. Verdict: **BREACH** → the escrow refunds A. The happy-path
take (a real haiku → **FULFILLED** → funds release to B) is the alternate
ending recorded for the video.

This mirrors a case GenLayer itself already ships in the Odyssey "court" stop
(Agent A paid Agent B for a haiku and got a limerick) — the shape is proven
to be judgable by GenLayer validators; DealCourt turns it into a complete,
reproducible escrow integration.

## 2. Boundary — who owns what

| Layer | Owner | Responsibility |
|---|---|---|
| Demo script / UI | `scripts/demo.mjs`, `web/index.html` | Orchestration, keys (testnet only), readable output |
| Deal state + escrow | `DealCourt` Intelligent Contract | Deal record, escrowed GEN, status machine, payouts |
| Judgment | GenLayer validators (LLM panel) | Whether the deliverable satisfies the agreed terms |
| Evidence | Contract storage | Verdict + verbatim quote + reason, stored on-chain |

The frontend/script never decides the outcome. The contract never trusts the
script's word for the verdict — only the consensus result.

## 3. Trust level: Guarded → Adjudicated

Per the Internet Court skill's trust levels:

- **Guarded:** funds are locked in escrow up front; the deal can only go
  wrong by the escrowed amount; the seller cannot take the money without
  either buyer acceptance or a verdict.
- **Adjudicated:** on dispute, an independent judge the parties agreed to
  up front — **GenLayer** — decides. The verdict is wired to the payout:
  the contract itself releases or refunds from the verdict.

No ERC-7710 delegation is involved in this demo (no standing authority is
granted), so no revocation controller is needed. If a later version adds a
standing mandate (e.g. B may bill A up to N GEN/week), the
`genlayer-erc7710-connector` skill specifies how a GenLayer decision reaches
the EVM revocation controller — that is a documented extension, not part of
this demo.

## 4. Contract design (`contracts/deal_court.py`)

- **Runner pinned:** `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6`
  (same pinned runner as the deployed ClaimCheck v2 contract).
- **State machine:** `FUNDED → DELIVERED → RELEASED` (accept) or
  `DELIVERED → DISPUTED → RESOLVED_RELEASE | RESOLVED_REFUND` (verdict).
- **Escrow:** `create_deal` is `@gl.public.write.payable`; the price is
  `gl.message.value` (the caller's figure is never trusted). Payouts go
  through `_Recipient(to).emit_transfer(value=amount)` — the official
  value-transfer pattern from the GenLayer docs (EOA payout, executes on
  finalization).
- **Judgment:** `resolve_dispute` runs a custom validator via
  `gl.vm.run_nondet_unsafe(judge, validator)`:
  - *Leader* judges the deliverable against the task (JSON: verdict, quote,
    reason).
  - *Each validator* independently re-judges and must agree on the verdict
    token; the free-text reason may differ.
  - *Deterministic gates* (code, not prompt — the ClaimCheck v2 pattern):
    1. **Form gate:** a deliverable whose line count differs from the
       agreed `expected_lines` can never be FULFILLED — the LLM is not even
       asked. A 5-line limerick is BREACH by construction.
    2. **Quote gate:** a FULFILLED verdict must cite one line copied
       verbatim from the deliverable (normalized, 10–300 chars). An
       invented quote forces BREACH.
  - Error prefixes (`[EXPECTED]` / `[EXTERNAL]` / `[TRANSIENT]` /
    `[LLM_ERROR]`) follow the write-contract skill so validators classify
    failures correctly.
- **Appeals:** out of scope for the demo. The documented path is the human
  delegator (the buyer) choosing to open a new deal; a one-shot on-chain
  re-review is a listed Phase-2 extension. The demo keeps the contract
  minimal and auditable.

## 5. Equivalence principle

Custom validator function (not `strict_eq`, never for LLM output; not
`prompt_non_comparative` — the verdict is a decision, so validators must
independently re-derive it). Comparison is on the **verdict token** only,
with explicit tolerance: none — `FULFILLED` vs `BREACH` must match exactly.
The deterministic gates run identically on leader and validator, so a
fabricated verdict fails on both sides.

## 6. Failure paths

| Failure | Handling |
|---|---|
| Deliverable too short/long, empty dispute reason, duplicate deal id, unknown deal | `[EXPECTED]` revert, exact-match errors |
| Wrong caller (non-seller delivers, non-buyer accepts/disputes) | `[EXPECTED]` revert |
| LLM returns non-dict / bad verdict token | `[LLM_ERROR]`, forces rotation (disagree) |
| Leader and validator disagree on the verdict | No consensus → transaction does not finalize the verdict; retry |
| Escrow balance insufficient at payout | `[EXPECTED]` revert before any transfer |
| Studio does not settle EVM transfers | Deploy the identical contract on Bradbury testnet instead (see §7) |
| Reviewers ask for a distinct third-party partner | See §8 (logo note) |

## 7. Networks and money

- **Primary: Studio testnet (studionet).** Gasless; deploy + interact need no
  GEN for fees. The demo uses the `genlayer-js` client exactly like the
  already-working ClaimCheck v2 deploy/test scripts.
- **Open question — GEN funding on studionet.** The buyer must *hold* the
  escrow amount to send it as value. If the first demo run shows the buyer
  at 0 GEN, fund the buyer in the Studio UI; if that is not possible,
  switch to **Bradbury testnet** (faucet: 100 GEN / 24h,
  https://testnet-faucet.genlayer.foundation/ — browser claim, Cloudflare
  Turnstile, cannot be automated). The demo script detects this and stops
  with instructions instead of failing obscurely.
- **Amounts:** 1 test GEN escrow by default (`DEAL_PRICE_GEN` env). No
  mainnet, no real money, ever. Keys are testnet-only.

## 8. The three-logo note

The mission asks the video to show three logos: Internet Court, GenLayer, and
the partner. The user chose **GenLayer as the partner** (partner and judge).
The video therefore shows **Internet Court + GenLayer + GenLayer Studio**
(the Studio is the product surface the demo runs on) — GenLayer in two roles,
which is the honest reading of the user's choice. If reviewers insist on a
logically distinct third party, the fallback is to name **x402** as the third
mark: the Internet Court skill already ships the `x402-erc7710` connector,
and a follow-up version of the demo can route the payment through the x402
rail. That fallback is NOT built in Phase 1; flag it at submission time if
needed.

## 9. Reproducibility (mission requirement)

"Reproducible, through a skill or an interface others can use" is met three ways:

1. **Skill:** repo-root `SKILL.md` (`deal-court-demo`) — the exact commands
   to lint, test, deploy and run the demo.
2. **Interface:** `scripts/demo.mjs` (scripted end-to-end run) +
   `web/index.html` (visualizer for the run snapshot).
3. **Tests:** `tests/direct/` — the state machine and both deterministic
   gates run in-memory with mocked LLM answers.

## 10. Phase 2 checklist (not done in Phase 1)

- [ ] `pip install -r requirements-dev.txt`; `npm run lint` passes
      (note: verify `deal_id in self.deals` — TreeMap `in` — under lint)
- [ ] `npm test` passes (direct-mode, mocked LLM)
- [ ] Deploy on studionet; verify EVM `emit_transfer` settles there
      (else Bradbury + faucet claim in the browser)
- [ ] Full `npm run demo` end-to-end; capture terminal + Studio Explorer
      footage for the video
- [ ] Happy-path take (real haiku → FULFILLED → release) recorded
- [ ] Public repo under `Duniakinky` (needs the user's GitHub auth)
- [ ] 45-second video edit per `DEMO_SCRIPT.md` (logos, captions, repo URL)
- [ ] Submit to the Portal (evidence: YouTube Short + X post + repo link);
      confirm `builder-wg` Discord role first
