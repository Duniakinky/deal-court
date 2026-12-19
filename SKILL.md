---
name: deal-court-demo
description: Run the DealCourt demo end to end — Internet Court x GenLayer escrow adjudication for GenLayer Mission 101. Use when asked to deploy, demo, or reproduce the DealCourt deal (haiku vs limerick, GenLayer verdict, escrow release or refund) on Studio testnet.
---

# DealCourt Demo Skill

Reproducible demo for GenLayer Mission 101 ("Internet Court: Partner Demo Lab").
Two agents, one escrow, one GenLayer verdict. Testnet only, no real money.

## The deal (scripted)

- **Agent A "Kiki" (buyer)** hires **Agent B "Bimo" (seller)** to write a haiku
  about GenLayer — exactly 3 lines, 5-7-5 syllables — for **1 test GEN**.
- A locks 1 test GEN in escrow inside the `DealCourt` Intelligent Contract.
- B delivers a **limerick** (5 lines) instead of a haiku.
- A disputes. GenLayer validators judge the deliverable against the agreed terms.
- Verdict: **BREACH** → the escrow refunds A. (A real haiku would release the
  funds to B instead — that is the happy-path take in `DEMO_SCRIPT.md`.)

## Run it

```bash
cd <repo>
npm install
pip install -r requirements-dev.txt

npm run lint            # genvm-lint check contracts/deal_court.py — must pass
npm test                # pytest tests/direct/ -v — mocked LLM, ~30-50ms each

npm run deploy          # deploy to Studio testnet, prints the contract address
export DEAL_COURT_ADDRESS=0x...   # paste the address from the deploy output

npm run demo            # scripted end-to-end run: deal -> limerick -> dispute -> verdict -> refund
```

Then open `web/index.html` — it reads `web/deal-state.json` (written by the
demo) and shows the deal, the deliverable, the dispute and the verdict, with
a link to the contract on the Studio Explorer.

## Keys (testnet only)

- Buyer/deployer key: read from `~/workspace/genlayer-portal/agent_wallet_key`
  (same file the ClaimCheck v2 deploy uses). Never printed, never committed.
- Seller key: throwaway testnet-only key, generated on first demo run and saved
  to `.demo-seller-key` (gitignored, mode 0600). Never a mainnet key.

## What each step proves

| Step | Proves |
|---|---|
| `npm run lint` | Contract passes GenVM lint + SDK validation |
| `npm test` | State machine, access control, both deterministic gates (line count, verbatim quote), and strict verdict validation (missing/unrecognized verdict tokens reject the resolution, escrow untouched) behave correctly with mocked LLM answers |
| `npm run deploy` | Contract deploys on Studio testnet and the address is real |
| `npm run demo` | The full loop works live: escrow locks, dispute triggers a GenLayer verdict, BREACH refunds the buyer, balances move |
| `node scripts/live-fulfilled-take.mjs` | The happy-path take works live on the same deployment: real haiku → FULFILLED → 1 test GEN releases to the seller |

## If the demo stops: Studio GEN funding

Studionet is gasless for fees, but the buyer must *hold* the escrow amount to
send it as value. If `demo.mjs` reports the buyer holds less than the escrow
amount, fund the buyer in the Studio UI — or switch to Bradbury testnet
(faucet: 100 GEN / 24h at https://testnet-faucet.genlayer.foundation/,
claimed in a browser; Cloudflare Turnstile, cannot be automated).

## Files

- `contracts/deal_court.py` — the Intelligent Contract (escrow + adjudication)
- `tests/direct/test_deal_court.py` — direct-mode tests
- `scripts/deploy.mjs`, `scripts/demo.mjs` — deploy + scripted demo (genlayer-js)
- `scripts/live-fulfilled-take.mjs` — happy-path take (FULFILLED → release) on a deployed contract
- `web/index.html` — visualizer for the demo snapshot
- `ARCHITECTURE.md` — design, trust levels, failure/appeal paths
- `DEMO_SCRIPT.md` — 45-second video storyboard
