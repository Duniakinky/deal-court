// One-off live verification (Phase 2, 18 Dec 2026 — HISTORICAL RECORD):
// finished the stranded deal-001 on the first deployment (DELIVERED,
// 1 GEN escrow) and ran a live FULFILLED take (deal-002, real haiku) on
// the pre-fix demo deployment (NEW = 0x21E7B9b8872e2ca0447129f11ce0BDd7d2Df616c).
// That contract was SUPERSEDED by the steward fix of 19 Dec 2026 (strict
// verdict validation). Post-fix verification uses scripts/demo.mjs
// (BREACH take) + scripts/live-fulfilled-take.mjs (FULFILLED take) against
// the new deployment. Do NOT re-run this script against the old contracts:
// old deal-001 is already RESOLVED_REFUND, so part A would revert.
// Test GEN only.
import { readFileSync } from 'node:fs';
import { createAccount, createClient, isSuccessful } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';

const OLD = '0xB5Df04A7d46D5Ff01Ff31ec04666274aB5313c17';
const NEW = '0x21E7B9b8872e2ca0447129f11ce0BDd7d2Df616c';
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
console.log('buyer:', buyer.address, '\nseller:', seller.address);

async function waitFinalized(client, txId, label) {
  const deadline = Date.now() + 10 * 60 * 1000;
  for (;;) {
    const tx = await client.getTransaction({ hash: txId });
    if (tx.statusName === 'FINALIZED') {
      if (!isSuccessful(tx)) throw new Error(label + ' unsuccessful: ' + txId);
      return tx;
    }
    if (Date.now() > deadline) throw new Error(label + ' not finalized after 10 min: ' + txId);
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

// --- A. Finish old deal-001 (BREACH refund) ---
console.log('\n[A] old contract deal-001:', await read(buyerClient, OLD, 'get_deal', ['deal-001']));
console.log('[A] dispute tx:', await write(buyerClient, OLD, 'dispute', ['deal-001', 'deliverable is a limerick, not a haiku']));
console.log('[A] resolve tx:', await write(buyerClient, OLD, 'resolve_dispute', ['deal-001']));
console.log('[A] final:', await read(buyerClient, OLD, 'get_deal', ['deal-001']));
console.log('[A] escrow:', String(await read(buyerClient, OLD, 'get_escrow_balance')));

// --- B. Live FULFILLED take on the demo contract (deal-002) ---
console.log('\n[B] seller balance before:', String(await buyerClient.getBalance({ address: seller.address })));
console.log('[B] create tx:', await write(buyerClient, NEW, 'create_deal', ['deal-002', seller.address, TASK, 3], PRICE_WEI));
console.log('[B] deliver tx:', await write(sellerClient, NEW, 'deliver', ['deal-002', HAIKU]));
console.log('[B] dispute tx:', await write(buyerClient, NEW, 'dispute', ['deal-002', 'syllables feel off, please check']));
console.log('[B] resolve tx:', await write(buyerClient, NEW, 'resolve_dispute', ['deal-002']));
console.log('[B] final:', await read(buyerClient, NEW, 'get_deal', ['deal-002']));
console.log('[B] escrow:', String(await read(buyerClient, NEW, 'get_escrow_balance')));
console.log('[B] seller balance after:', String(await buyerClient.getBalance({ address: seller.address })));
console.log('[B] buyer balance after:', String(await buyerClient.getBalance({ address: buyer.address })));
