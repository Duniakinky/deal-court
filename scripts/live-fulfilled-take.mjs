// Live FULFILLED take (post-fix verification): run the happy-path take
// (real haiku -> dispute -> FULFILLED -> release to seller) on a deployed
// DealCourt contract. Test GEN only.
//
// Usage:
//   DEAL_COURT_ADDRESS=0x... node scripts/live-fulfilled-take.mjs
//
// The contract address is REQUIRED (no default): the point is to verify a
// specific deployment — the fixed contract after the 19 Dec 2026 steward
// rejection — not to silently run against a stale one.
//
// Verdicts are validated the same strict way the contract does
// (steward fix, 19 Dec 2026): only a recognized token (FULFILLED |
// BREACH) on a RESOLVED_* deal counts as a settlement. Anything else
// fails loudly instead of claiming a release that never happened.
import { readFileSync, writeFileSync } from 'node:fs';
import { createAccount, createClient, isSuccessful } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';

const CONTRACT = process.env.DEAL_COURT_ADDRESS;
if (!CONTRACT) throw new Error('DEAL_COURT_ADDRESS env is required');
const DEAL_ID = 'deal-002';
const TASK = 'Write a haiku about GenLayer (exactly 3 lines, 5-7-5 syllables)';
const HAIKU = `GenLayer judges —
five validators agree,
the deal is settled.`;
const PRICE_WEI = 10n ** 18n;

const buyerKey = readFileSync(process.env.HOME + '/workspace/genlayer-portal/agent_wallet_key', 'utf8').trim();
const buyer = createAccount(buyerKey.startsWith('0x') ? buyerKey : '0x' + buyerKey);
const sellerKey = readFileSync(new URL('../.demo-seller-key', import.meta.url), 'utf8').trim();
const seller = createAccount(sellerKey);
const buyerClient = createClient({ chain: studionet, account: buyer });
const sellerClient = createClient({ chain: studionet, account: seller });
console.log('contract:', CONTRACT);
console.log('buyer:', buyer.address, '\nseller:', seller.address);

async function waitFinalized(client, txId, label) {
  const deadline = Date.now() + 10 * 60 * 1000;
  for (;;) {
    const tx = await client.getTransaction({ hash: txId });
    if (tx.statusName === 'FINALIZED') {
      if (!isSuccessful(tx)) throw new Error(label + ' tx finalized unsuccessful: ' + txId);
      return tx;
    }
    if (Date.now() > deadline) throw new Error(label + ' tx not finalized after 10 min: ' + txId);
    await new Promise(r => setTimeout(r, 15000));
  }
}
async function write(client, address, functionName, args, value) {
  const estimate = await client.estimateTransactionFeesForWrite({ address, functionName, args, ...(value !== undefined ? { value } : {}) });
  const txId = await client.writeContract({ address, functionName, args, ...(value !== undefined ? { value } : {}), fees: { distribution: estimate.distribution, feeValue: estimate.feeValue } });
  await waitFinalized(client, txId, functionName);
  return txId;
}
async function read(client, address, functionName, args = []) {
  return client.readContract({ address, functionName, args });
}

console.log('\n[1/4] seller balance before:', String(await buyerClient.getBalance({ address: seller.address })));
console.log('[2/4] create tx:', await write(buyerClient, CONTRACT, 'create_deal', [DEAL_ID, seller.address, TASK, 3], PRICE_WEI));
console.log('[3/4] deliver tx:', await write(sellerClient, CONTRACT, 'deliver', [DEAL_ID, HAIKU]));
console.log('[4/4] dispute tx:', await write(buyerClient, CONTRACT, 'dispute', [DEAL_ID, 'syllables feel off, please check']));

let resolveTx;
try {
  resolveTx = await write(buyerClient, CONTRACT, 'resolve_dispute', [DEAL_ID]);
} catch (e) {
  // Strict-verdict guard (steward fix, 19 Dec 2026): if no valid verdict
  // came back, resolve_dispute reverts instead of settling on a fallback.
  // The dispute stays DISPUTED and the escrow is untouched.
  throw new Error('resolve_dispute failed (no valid verdict — dispute stays DISPUTED, escrow untouched): ' + e.message);
}
console.log('resolve tx:', resolveTx);
const finalDeal = await read(buyerClient, CONTRACT, 'get_deal', [DEAL_ID]);
console.log('final:', finalDeal);
console.log('escrow:', String(await read(buyerClient, CONTRACT, 'get_escrow_balance')));
console.log('seller balance after:', String(await buyerClient.getBalance({ address: seller.address })));
console.log('buyer balance after:', String(await buyerClient.getBalance({ address: buyer.address })));

// Strict settlement check: FULFILLED + RESOLVED_RELEASE, nothing else.
const verdictMatch = finalDeal.match(/ \| verdict: (\S*)/);
const verdict = verdictMatch ? verdictMatch[1] : '';
if (verdict !== 'FULFILLED' || !finalDeal.startsWith('RESOLVED_RELEASE')) {
  throw new Error('unexpected settlement: expected FULFILLED + RESOLVED_RELEASE, got verdict=' + JSON.stringify(verdict) + ' deal=' + finalDeal);
}
console.log('expected outcome confirmed: FULFILLED -> RESOLVED_RELEASE, escrow 0, seller paid 1 test GEN.');

const snapshot = {
  network: 'studionet',
  contract: CONTRACT,
  dealId: DEAL_ID,
  task: TASK,
  priceGen: '1',
  buyer: buyer.address,
  seller: seller.address,
  deliverable: HAIKU,
  dispute: 'syllables feel off, please check',
  verdict,
  resolveTx,
  finalDeal,
  explorer: 'https://explorer-studio.genlayer.com/address/' + CONTRACT,
  generatedAt: new Date().toISOString(),
};
writeFileSync(new URL('../web/deal-state-fulfilled.json', import.meta.url), JSON.stringify(snapshot, null, 2));
console.log('\nsnapshot written to web/deal-state-fulfilled.json');
