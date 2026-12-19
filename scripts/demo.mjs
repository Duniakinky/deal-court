// DealCourt end-to-end demo on Studio testnet (studionet, gasless).
//
// The script plays BOTH agents (that is the point of a reproducible demo:
// anyone can run it without finding a second human):
//   - Agent A "Kiki" (buyer)  = the agent wallet (deployer key, same file
//     the ClaimCheck deploy uses). She creates the deal and locks 1 test GEN.
//   - Agent B "Bimo" (seller) = a throwaway TESTNET-ONLY key generated on
//     first run and saved to .demo-seller-key (gitignored). He delivers a
//     LIMERICK instead of the agreed HAIKU.
//
// Flow: create deal -> deliver limerick -> dispute -> GenLayer judges ->
// verdict BREACH -> escrow refunds the buyer. Then the script prints the
// deal record and writes web/deal-state.json for the visualizer page.
//
// Usage:
//   node scripts/demo.mjs                          # deploys fresh, runs the dispute path
//   DEAL_COURT_ADDRESS=0x... node scripts/demo.mjs  # reuse a deployment
//   DEAL_PRICE_GEN=1  node scripts/demo.mjs         # escrow size in test GEN (default 1)
//
// OPEN QUESTION (verify on first run): studionet accounts start with
// 0 GEN and the network is gasless for fees — but the buyer must HOLD the
// escrow amount to send it as value. If the buyer balance is 0, the
// script stops with instructions: fund the buyer via the Studio UI, or
// switch the demo to Bradbury testnet (faucet: 100 GEN / 24h, claimed in
// a browser at https://testnet-faucet.genlayer.foundation/).
// All amounts are TEST GEN. No mainnet, no real money, ever.

import { randomBytes } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync, chmodSync } from 'node:fs';
import { createAccount, createClient, isSuccessful } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';

const HOME = process.env.HOME;
const CONTRACT = process.env.DEAL_COURT_ADDRESS || null;
const PRICE_GEN = BigInt(process.env.DEAL_PRICE_GEN || '1');
const PRICE_WEI = PRICE_GEN * 10n ** 18n;
const DEAL_ID = 'deal-001';
const TASK = 'Write a haiku about GenLayer (exactly 3 lines, 5-7-5 syllables)';
const LIMERICK = `There once was a chain from GenLayer,
whose validators worked night and day, yer —
they'd judge every deal
with remarkable zeal,
and settle each claim the fair way, yer.`;

const buyerKey = readFileSync(HOME + '/workspace/genlayer-portal/agent_wallet_key', 'utf8').trim();
const buyer = createAccount(buyerKey.startsWith('0x') ? buyerKey : '0x' + buyerKey);

// Seller: throwaway testnet-only key, generated once and kept out of git.
const sellerKeyFile = new URL('../.demo-seller-key', import.meta.url);
let sellerKey;
if (existsSync(sellerKeyFile)) {
  sellerKey = readFileSync(sellerKeyFile, 'utf8').trim();
} else {
  sellerKey = '0x' + randomBytes(32).toString('hex');
  writeFileSync(sellerKeyFile, sellerKey + '\n');
  chmodSync(sellerKeyFile, 0o600);
  console.log('generated throwaway TESTNET seller key (saved to .demo-seller-key, gitignored)');
}
const seller = createAccount(sellerKey);

const buyerClient = createClient({ chain: studionet, account: buyer });
const sellerClient = createClient({ chain: studionet, account: seller });
console.log('buyer  (Agent A, Kiki):', buyer.address);
console.log('seller (Agent B, Bimo):', seller.address);

async function readBalance(client, address) {
  // genlayer-js balance reads vary by version; fail soft and point at the explorer.
  try {
    if (typeof client.getBalance === 'function') return await client.getBalance({ address });
  } catch { /* fall through */ }
  return null;
}

async function waitFinalized(client, txId, label) {
  // Studionet finalization is slower than genlayer-js's default
  // waitForFinalization timeout (verified 18 Dec 2026: deploy + deliver
  // both "timed out" client-side yet finalized on-chain seconds later).
  // Poll getTransaction until FINALIZED instead of trusting the default.
  const deadline = Date.now() + 10 * 60 * 1000;
  for (;;) {
    const tx = await client.getTransaction({ hash: txId });
    if (tx.statusName === 'FINALIZED') {
      if (!isSuccessful(tx)) throw new Error(label + ' tx finalized unsuccessful: ' + txId);
      return tx;
    }
    if (Date.now() > deadline) throw new Error(label + ' tx not finalized after 10 min: ' + txId + ' (last status: ' + tx.statusName + ')');
    await new Promise(r => setTimeout(r, 15000));
  }
}

async function write(client, address, functionName, args, value) {
  // The fee estimate SIMULATES the call: for a payable method the value
  // must be forwarded here too, otherwise the simulation runs with
  // value 0 and create_deal reverts with "must send GEN" before the
  // real write is even attempted (verified 18 Dec 2026 on studionet).
  const estimate = await client.estimateTransactionFeesForWrite({ address, functionName, args, ...(value !== undefined ? { value } : {}) });
  const txId = await client.writeContract({
    address, functionName, args,
    ...(value !== undefined ? { value } : {}),
    fees: { distribution: estimate.distribution, feeValue: estimate.feeValue },
  });
  await waitFinalized(client, txId, functionName);
  return txId;
}

async function read(client, address, functionName, args = []) {
  return client.readContract({ address, functionName, args });
}

// --- 1. Deploy (or reuse) -------------------------------------------------
let contractAddress = CONTRACT;
if (!contractAddress) {
  const code = new Uint8Array(readFileSync(new URL('../contracts/deal_court.py', import.meta.url)));
  let fees;
  try {
    const est = await buyerClient.estimateTransactionFees();
    fees = { distribution: est.distribution, feeValue: est.feeValue };
  } catch { /* studionet is gasless; fees optional */ }
  const txId = await buyerClient.deployContract({ code, args: [], ...(fees ? { fees } : {}) });
  const tx = await waitFinalized(buyerClient, txId, 'deploy');
  contractAddress = tx.txDataDecoded?.contractAddress ?? tx.recipient;
  console.log('deployed DealCourt:', contractAddress);
} else {
  console.log('using existing DealCourt:', contractAddress);
}
console.log('explorer: https://explorer-studio.genlayer.com/address/' + contractAddress);

// --- 2. Buyer funds the escrow --------------------------------------------
const buyerBalBefore = await readBalance(buyerClient, buyer.address);
console.log('buyer balance before:', buyerBalBefore === null ? '(check in Studio explorer)' : String(buyerBalBefore));
if (buyerBalBefore !== null && buyerBalBefore < PRICE_WEI) {
  throw new Error(
    'buyer holds less than ' + String(PRICE_GEN) + ' test GEN on studionet. ' +
    'Fund the buyer in the Studio UI, or run this demo on Bradbury testnet ' +
    '(faucet https://testnet-faucet.genlayer.foundation/, 100 GEN / 24h, browser claim).'
  );
}
console.log('\n[1/5] Agent A creates the deal and locks ' + String(PRICE_GEN) + ' test GEN in escrow...');
await write(buyerClient, contractAddress, 'create_deal', [DEAL_ID, seller.address, TASK, 3], PRICE_WEI);
console.log('deal:', await read(buyerClient, contractAddress, 'get_deal', [DEAL_ID]));
console.log('escrow balance (atto GEN):', String(await read(buyerClient, contractAddress, 'get_escrow_balance')));

// --- 3. Seller delivers the WRONG form ------------------------------------
console.log('\n[2/5] Agent B delivers... a LIMERICK (5 lines, not a haiku).');
await write(sellerClient, contractAddress, 'deliver', [DEAL_ID, LIMERICK]);
console.log('deal:', await read(buyerClient, contractAddress, 'get_deal', [DEAL_ID]));

// --- 4. Buyer disputes ------------------------------------------------------
console.log('\n[3/5] Agent A disputes: "deliverable is a limerick, not a haiku".');
await write(buyerClient, contractAddress, 'dispute', [DEAL_ID, 'deliverable is a limerick, not a haiku']);
console.log('deal:', await read(buyerClient, contractAddress, 'get_deal', [DEAL_ID]));

// --- 5. GenLayer judges -----------------------------------------------------
console.log('\n[4/5] GenLayer validators judge the deliverable against the agreed terms...');
let verdictTx;
try {
  verdictTx = await write(buyerClient, contractAddress, 'resolve_dispute', [DEAL_ID]);
} catch (e) {
  // Strict-verdict guard (steward fix, 19 Dec 2026): if no valid verdict
  // came back, resolve_dispute reverts instead of refunding on a fallback
  // BREACH. The dispute stays DISPUTED and the escrow is untouched — this
  // is the contract working as designed, not a demo bug.
  throw new Error('resolve_dispute failed (no valid verdict — dispute stays DISPUTED, escrow untouched): ' + e.message);
}
console.log('resolve tx:', verdictTx);
const finalDeal = await read(buyerClient, contractAddress, 'get_deal', [DEAL_ID]);
console.log('deal:', finalDeal);

// Validate the verdict the same strict way the contract does: only a
// recognized token (FULFILLED | BREACH) on a RESOLVED_* deal counts as a
// settlement. Anything else means the demo did NOT settle — fail loudly
// instead of writing a snapshot that claims a refund.
const verdictMatch = finalDeal.match(/ \| verdict: (\S*)/);
const verdict = verdictMatch ? verdictMatch[1] : '';
if (verdict !== 'BREACH' || !finalDeal.startsWith('RESOLVED_REFUND')) {
  throw new Error('unexpected settlement: expected BREACH + RESOLVED_REFUND, got verdict=' + JSON.stringify(verdict) + ' deal=' + finalDeal);
}

// --- 6. Settlement check ----------------------------------------------------
console.log('\n[5/5] Settlement:');
console.log('escrow balance (atto GEN):', String(await read(buyerClient, contractAddress, 'get_escrow_balance')));
const buyerBalAfter = await readBalance(buyerClient, buyer.address);
console.log('buyer balance after:', buyerBalAfter === null ? '(check in Studio explorer)' : String(buyerBalAfter));
console.log('expected outcome: BREACH -> RESOLVED_REFUND, escrow 0, buyer refunded ' + String(PRICE_GEN) + ' test GEN.');

const snapshot = {
  network: 'studionet',
  contract: contractAddress,
  dealId: DEAL_ID,
  task: TASK,
  priceGen: String(PRICE_GEN),
  buyer: buyer.address,
  seller: seller.address,
  deliverable: LIMERICK,
  dispute: 'deliverable is a limerick, not a haiku',
  verdict,
  resolveTx: verdictTx,
  finalDeal,
  explorer: 'https://explorer-studio.genlayer.com/address/' + contractAddress,
  generatedAt: new Date().toISOString(),
};
writeFileSync(new URL('../web/deal-state.json', import.meta.url), JSON.stringify(snapshot, null, 2));
console.log('\nsnapshot written to web/deal-state.json — open web/index.html to see the visualizer.');
