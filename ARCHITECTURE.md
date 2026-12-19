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
    3. **Strict verdict-token validation (steward fix, 19 Dec 2026):**
       a judge JSON with NO verdict field, or with a verdict token
       outside `{FULFILLED, BREACH}`, is INVALID. The leader's `judge()`
       raises `[LLM_ERROR]` on it instead of converting it to a fallback
       BREACH; the custom `validator()` rejects such a leader verdict
       before any consensus comparison, and returns "disagree" when its
       own re-judgment is invalid. If no valid verdict remains, the
       resolution attempt fails — the deal stays `DISPUTED` and the
       escrow does not move. This is deliberately different from gate 2:
       that gate downgrades a *valid* FULFILLED verdict whose cited quote
       fails the verbatim check — the model DID return a valid judgment
       there; here it did not return one at all.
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
fabricated verdict fails on both sides. A verdict token that is missing or
outside `{FULFILLED, BREACH}` is not a verdict at all: it is rejected
before comparison (see §4 gate 3), never counted as agreement with a
fallback BREACH.

## 6. Failure paths

| Failure | Handling |
|---|---|
| Deliverable too short/long, empty dispute reason, duplicate deal id, unknown deal | `[EXPECTED]` revert, exact-match errors |
| Wrong caller (non-seller delivers, non-buyer accepts/disputes) | `[EXPECTED]` revert |
| LLM returns non-dict / no verdict / unrecognized verdict token | `[LLM_ERROR]` raise in the leader's `judge()` — the resolution attempt fails, the deal stays `DISPUTED`, no payout; a validator whose own re-judgment is invalid returns "disagree" (see §4 gate 3) |
| No valid verdicts remain (leader + validators) | No resolution and no payout by construction — `resolve_dispute` reverts instead of settling on a fallback BREACH |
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

## 10. Phase 2 checklist (DONE 18 Dec 2026)

- [x] `pip install -r requirements-dev.txt`; `npm run lint` passes
      (note: verify `deal_id in self.deals` — TreeMap `in` — under lint)
- [x] `npm test` passes (direct-mode, mocked LLM)
- [x] Deploy on studionet; verify EVM `emit_transfer` settles there
      (else Bradbury + faucet claim in the browser)
- [x] Full `npm run demo` end-to-end; capture terminal + Studio Explorer
      footage for the video
- [x] Happy-path take (real haiku → FULFILLED → release) recorded
- [x] Public repo under `Duniakinky` (needs the user's GitHub auth)
- [x] 45-second video edit per `DEMO_SCRIPT.md` (logos, captions, repo URL)
- [x] Submit to the Portal (evidence: YouTube Short + X post + repo link);
      confirm `builder-wg` Discord role first

## 11. Steward rejection + fix (19 Dec 2026)

The regular Builder Project submission (18 Dec, ID
`5f8fbd5f-7457-48d3-9fc3-e0ef111707d1`) was **REJECTED** 00:49 WIB 19 Dec.
Steward reason, verbatim:

> "In a correctly lined dispute, both the leader and enough validators
> receive JSON objects with no verdict or an unrecognized verdict. The
> validator accepts matching fallback BREACH tokens and the contract
> refunds the buyer even though the models returned no valid judgment.
> Reject missing or invalid verdicts before consensus comparison instead
> of converting them to BREACH."

The Explorer application was declined the same night (manage/2996) on the
same root cause.

**Root cause.** `resolve_dispute`'s `judge()` defaulted a missing verdict
to `BREACH` (`result.get("verdict", "BREACH")`) and converted any
unrecognized token to `BREACH`; the `validator()` then accepted matching
fallback tokens as consensus. The contract could refund on no valid
judgment at all.

**Fix.** Strict verdict-token validation (§4 gate 3): missing or
unrecognized verdicts raise `[LLM_ERROR]` before consensus comparison,
never convert to BREACH; with no valid verdict the dispute stays
`DISPUTED` and the escrow does not move. Regression tests
(`test_missing_verdict_rejects_resolution`,
`test_unrecognized_verdict_rejects_resolution`) prove it; the demo and
fulfilled-take scripts assert the settlement the same strict way.

**Redeploy.** The fix changes the contract, so it was redeployed on
studionet (new address — see README Status). The pre-fix contract
`0x21E7B9b8872e2ca0447129f11ce0BDd7d2Df616c` is superseded; do not submit
it. Both live takes (BREACH refund + FULFILLED release) were re-run on
the new contract and re-verified on the Studio Explorer.

**What the fix does NOT change.** The demo video still shows the OLD
contract address and the OLD resolve tx (scene 2 and scene 4) — it must
be re-rendered from the new demo snapshot and re-uploaded (new YouTube
Short + new X post) before the Portal Resubmit button is pressed. The
Portal resubmit itself needs the user's browser session and explicit yes;
it is NOT done as part of this fix.
