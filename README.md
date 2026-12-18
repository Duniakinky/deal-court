# DealCourt — Internet Court × GenLayer

**GenLayer Mission 101 — "Internet Court: Partner Demo Lab"** (Builders Working Group).
Partner: **GenLayer** (partner and judge). Deadline: **1 Jan 2027 23:59 UTC**.
Reward: **20–4,000 PTS**. Only 7 submissions at the time of writing.

## The demo in one sentence

Two agents strike a deal — Agent A pays Agent B 1 test GEN to write a haiku
about GenLayer — the payment sits in escrow inside an Intelligent Contract,
Agent B delivers a **limerick** instead of a haiku, Agent A disputes, and a
panel of GenLayer validators judges the deliverable against the agreed terms.
Verdict: **BREACH** → the escrow refunds Agent A. A real haiku would have
released the funds to Agent B instead.

## Why this is a real integration (not a mock)

- **GenLayer is load-bearing.** The verdict is a subjective, AI-mediated
  judgment that must be reached by validator consensus — exactly what an
  Intelligent Contract exists for. The escrow payout is executed by the
  contract *from the verdict*, and the verdict, cited evidence and reason
  are stored on-chain.
- **Anti-fabrication gates (the ClaimCheck v2 pattern).** The judge must cite
  a verbatim line from the deliverable; the contract checks in code that a
  FULFILLED verdict is impossible when the line count is wrong (a 5-line
  limerick can never be a 3-line haiku), and that the cited quote really
  appears in the deliverable. Validators independently re-judge and re-check.
- **Reproducible.** Anyone can run the whole demo with three commands (see
  below) — deploy, run the scripted deal, open the visualizer. No human
  second party needed: the demo script plays both agents.
- **Testnet only. No real money.** All amounts are test GEN on Studio
  testnet (gasless) with Bradbury testnet as fallback.

## Repo layout

```
contracts/deal_court.py      Intelligent Contract: escrow + GenLayer adjudication
tests/direct/test_deal_court.py   Direct-mode tests (mocked LLM, ~30-50ms each)
scripts/deploy.mjs           Deploy to Studio testnet (genlayer-js)
scripts/demo.mjs             Scripted end-to-end demo (both agents + verdict + snapshot)
web/index.html               Visualizer — reads web/deal-state.json from the demo run
SKILL.md                     Demo skill: how to run the whole thing
ARCHITECTURE.md              Design, trust levels, failure/appeal paths
DEMO_SCRIPT.md               45-second video storyboard (shot by shot)
```

## Quickstart

```bash
npm install
pip install -r requirements-dev.txt

# 1. Lint the contract (must pass before testing)
npm run lint

# 2. Fast in-memory tests (mocked LLM)
npm test

# 3. Deploy to Studio testnet (gasless; deployer key = agent wallet key file)
npm run deploy
#    -> prints the contract address; export it for the demo:
export DEAL_COURT_ADDRESS=0x...

# 4. Run the scripted demo (dispute path: limerick -> BREACH -> refund)
npm run demo

# 5. Open web/index.html to see the deal, the deliverable and the verdict.
```

Notes:

- The deploy/demo scripts read the deployer key from
  `~/workspace/genlayer-portal/agent_wallet_key` (the same file the
  ClaimCheck v2 deploy uses). The key is never printed or committed.
  The seller is a throwaway **testnet-only** key generated on first run
  and saved to `.demo-seller-key` (gitignored).
- **Open question — Studio testnet GEN funding.** Studionet is gasless
  for fees, but the buyer must *hold* the escrow amount to send it as
  value. If the buyer balance is 0, `demo.mjs` stops with instructions:
  fund the buyer in the Studio UI, or switch to Bradbury testnet
  (faucet: 100 GEN / 24h at https://testnet-faucet.genlayer.foundation/,
  browser claim). Verify on the first run; see ARCHITECTURE.md.
- `DEAL_PRICE_GEN` (default `1`) sets the escrow size in test GEN.

## The contract

`contracts/deal_court.py` — `DealCourt`:

| Method | Who | What |
|---|---|---|
| `create_deal(deal_id, seller, task, expected_lines)` 💰 | buyer | Locks `msg.value` GEN in escrow, status `FUNDED` |
| `deliver(deal_id, deliverable)` | seller | Stores the deliverable, status `DELIVERED` |
| `accept(deal_id)` | buyer | Pays the seller, status `RELEASED` |
| `dispute(deal_id, reason)` | buyer | Status `DISPUTED` |
| `resolve_dispute(deal_id)` | anyone | GenLayer judges → `FULFILLED` pays seller (`RESOLVED_RELEASE`), `BREACH` refunds buyer (`RESOLVED_REFUND`) |
| `get_deal / get_count / get_latest / get_escrow_balance` | anyone | Read-only views |

Runner pinned: `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6`
(same pinned runner as the already-deployed ClaimCheck v2 contract).

## Submission checklist (for the Portal)

- [ ] Public repo created under `Duniakinky` (needs the user's GitHub auth — see "Needs the user")
- [ ] `genvm-lint check` passes; direct tests pass
- [ ] Deployed on Studio testnet (or Bradbury); demo run recorded end-to-end
- [ ] 45-second polished demo video (see `DEMO_SCRIPT.md`) with the three logos: Internet Court, GenLayer, GenLayer Studio
- [ ] Evidence links: YouTube Short + X post (per the mission's accepted evidence types) + repo link
- [ ] Discord role `builder-wg` confirmed (mission requirement — verify before submitting)

## Needs the user

1. **Public GitHub repo** under `Duniakinky` (e.g. `deal-court`) — creating it needs the user's GitHub login; the scaffold lives locally until then.
2. **Discord role `builder-wg`** — the mission lists it as required; confirm it is held (known roles: Neurobuilder, Neurotweets, Neurogamer).
3. **Studio testnet GEN funding** — only if the first demo run shows the buyer cannot hold escrow GEN on studionet (see open question above); the Bradbury fallback needs a browser faucet claim (Cloudflare Turnstile, cannot be automated).

## Status

**Phase 1 — scaffold complete (18 Dec 2026).** Contract drafted, tests written,
demo script + visualizer + docs in place. **Not yet run:** lint, direct tests,
deploy and the live demo run are Phase 2 (need `genvm-linter` / `genlayer-test`
installed and a funded-or-verified studionet path). Nothing submitted to the Portal.
