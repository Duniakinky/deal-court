// Check a studionet tx until it finalizes (or up to ~5 min).
// Usage: node scripts/check-tx.mjs 0x<hash>
import { createAccount, createClient, isSuccessful } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';
import { readFileSync } from 'node:fs';
const key = readFileSync(process.env.HOME + '/workspace/genlayer-portal/agent_wallet_key', 'utf8').trim();
const account = createAccount(key.startsWith('0x') ? key : '0x' + key);
const client = createClient({ chain: studionet, account });
const hash = process.argv[2];
if (!hash) throw new Error('usage: node scripts/check-tx.mjs 0x<hash>');
for (let i = 0; i < 20; i++) {
  try {
    const tx = await client.getTransaction({ hash });
    console.log(`try ${i}: status=${tx.statusName} exec=${tx.txExecutionResultName} successful=${isSuccessful(tx)} contract=${tx.txDataDecoded?.contractAddress ?? tx.recipient ?? 'n/a'}`);
    if (tx.statusName === 'FINALIZED') break;
  } catch (e) {
    console.log(`try ${i}: error ${String(e.message).slice(0, 160)}`);
  }
  await new Promise(r => setTimeout(r, 15000));
}
