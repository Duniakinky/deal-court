// Deploy DealCourt to Studio testnet (studionet, gasless).
// Pattern copied from the ClaimCheck v2 deploy script that already works
// in ~/workspace/genlayer-portal/claimcheck-registry/deploy.mjs.
//
// Usage:
//   node scripts/deploy.mjs            # deploys, prints the contract address
//   DEAL_COURT_ADDRESS=0x... node scripts/demo.mjs   # reuse a deployment
//
// Keys: the deployer key is read from the SAME local file the ClaimCheck
// deploy uses (~/workspace/genlayer-portal/agent_wallet_key). It is never
// printed or committed. This is a TESTNET-ONLY key — never use a mainnet
// key here.

import { readFileSync } from 'node:fs';
import { createAccount, createClient, isSuccessful } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';

const key = readFileSync(process.env.HOME + '/workspace/genlayer-portal/agent_wallet_key', 'utf8').trim();
const account = createAccount(key.startsWith('0x') ? key : '0x' + key);
const client = createClient({ chain: studionet, account });
console.log('deployer:', account.address);

const code = new Uint8Array(readFileSync(new URL('../contracts/deal_court.py', import.meta.url)));
console.log('contract bytes:', code.length);

let fees;
try {
  const estimate = await client.estimateTransactionFees();
  fees = { distribution: estimate.distribution, feeValue: estimate.feeValue };
  console.log('fee estimate ok, feeValue:', String(estimate.feeValue));
} catch (e) {
  console.log('deploy fee estimate unavailable:', e.message?.slice(0, 200));
}

const txId = await client.deployContract({ code, args: [], ...(fees ? { fees } : {}) });
console.log('deploy tx:', txId);
// Studionet finalization is slower than genlayer-js's default
// waitForFinalization timeout (verified 18 Dec 2026: the first deploy
// "timed out" client-side yet finalized on-chain). Poll until FINALIZED.
let tx;
{
  const deadline = Date.now() + 10 * 60 * 1000;
  for (;;) {
    tx = await client.getTransaction({ hash: txId });
    if (tx.statusName === 'FINALIZED') break;
    if (Date.now() > deadline) throw new Error('deploy tx not finalized after 10 min: ' + txId + ' (last status: ' + tx.statusName + ')');
    await new Promise(r => setTimeout(r, 15000));
  }
}
console.log('status:', tx.statusName, tx.txExecutionResultName, 'successful:', isSuccessful(tx));
const address = tx.txDataDecoded?.contractAddress ?? tx.recipient;
console.log('contract address:', address);
console.log('explorer: https://explorer-studio.genlayer.com/address/' + address);
