# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *

# DealCourt — Internet Court x GenLayer demo (GenLayer Mission 101)
# ------------------------------------------------------------------
# Two agents strike a deal. The buyer locks test GEN in escrow inside
# this contract. The seller delivers. The buyer either accepts (funds
# release to the seller) or disputes — and then a panel of GenLayer
# validators judges whether the deliverable satisfied the agreed terms.
# The verdict settles the escrow: FULFILLED releases to the seller,
# BREACH refunds the buyer.
#
# Why GenLayer is load-bearing here (not decorative):
#   - The verdict is a subjective, AI-mediated judgment (does this text
#     satisfy the agreed task?) that must be reached by validator
#     consensus — exactly the job an Intelligent Contract exists for.
#   - The escrow payout is executed by the contract from the verdict.
#   - The verdict, the cited evidence and the reason are stored on-chain.
#
# Anti-fabrication pattern (borrowed from ClaimCheck v2, which uses the
# same trick for fact-checks):
#   1. The judge must return a verbatim quote — one line copied exactly
#      from the deliverable — alongside the verdict and reason.
#   2. The contract checks, in code, that a FULFILLED verdict is only
#      possible when the deliverable has exactly the agreed number of
#      lines (form gate, e.g. a haiku is 3 lines). A 5-line limerick can
#      never be judged FULFILLED, no matter what the LLM says.
#   3. For FULFILLED, the quote must be a verbatim substring of the
#      deliverable (whitespace/case-normalized, 10-300 characters).
#      If it is not found, the verdict is forced to BREACH.
#   4. Validators do not just compare verdict tokens: each validator
#      re-runs the judgment itself and rejects the leader's result when
#      the verdict differs or the quote gate fails on its own view.
#   5. STRICT VERDICT VALIDATION (steward fix, 19 Dec 2026 — the
#      rejection that sent this back): a judge JSON with NO verdict
#      field, or with a verdict token outside {FULFILLED, BREACH}, is
#      INVALID. It is rejected BEFORE consensus comparison — never
#      converted to a fallback BREACH. If no valid verdict remains, the
#      resolution attempt fails (the deal stays DISPUTED, the escrow
#      does not move). This is deliberately different from gate 3:
#      that gate downgrades a *valid* FULFILLED verdict to BREACH only
#      when its cited quote fails the verbatim check — the model DID
#      return a valid judgment there; here it did not return one at all.
#
# Equivalence: custom validator via run_nondet_unsafe. Leader and
# validators each judge independently; they must agree on the verdict
# token AND pass the quote gate. The free-text reason may differ.
#
# Network: Studio testnet (studionet, gasless) first; Bradbury testnet
# as fallback. All amounts are TEST GEN. No mainnet, no real money.
#
# NOTE (Phase 2 verification): value payouts use emit_transfer to EOAs,
# per the official GenLayer value-transfers docs. Verify on studionet
# during deploy; if Studio does not settle EVM transfers, deploy the
# same contract on Bradbury testnet instead (faucet: 100 GEN / 24h).


ERROR_EXPECTED = "[EXPECTED]"    # Business logic (deterministic) — exact match required
ERROR_EXTERNAL = "[EXTERNAL]"    # External API 4xx (deterministic) — exact match required
ERROR_TRANSIENT = "[TRANSIENT]"  # Network/5xx (non-deterministic) — agree if both transient
ERROR_LLM = "[LLM_ERROR]"        # LLM misbehavior — always disagree, force rotation

MIN_DELIVERABLE_CHARS = 10
MAX_DELIVERABLE_CHARS = 2000
MIN_QUOTE_CHARS = 10
MAX_QUOTE_CHARS = 300

VALID_VERDICTS = ("FULFILLED", "BREACH")


def _validate_verdict(result) -> tuple:
    # Strict verdict validation (steward fix, 19 Dec 2026):
    # a verdict JSON with no verdict field, or with a token outside
    # {FULFILLED, BREACH}, is INVALID — raise [LLM_ERROR] instead of
    # converting it to a fallback BREACH. Raising aborts the resolution
    # attempt: the deal stays DISPUTED and the escrow does not move.
    # This is deliberately different from the evidence gate in judge():
    # that gate downgrades a *valid* FULFILLED verdict to BREACH only
    # when its cited quote fails the verbatim check — the model DID
    # return a valid judgment there; here it did not return one at all.
    if not isinstance(result, dict):
        raise gl.vm.UserError(f"{ERROR_LLM} LLM returned non-dict: {type(result)}")
    raw = result.get("verdict")
    if raw is None or str(raw).strip() == "":
        raise gl.vm.UserError(f"{ERROR_LLM} LLM returned no verdict")
    verdict = str(raw).strip().upper()
    if verdict not in VALID_VERDICTS:
        raise gl.vm.UserError(f"{ERROR_LLM} LLM returned unrecognized verdict: {verdict}")
    quote = str(result.get("quote", ""))[:400]
    reason = str(result.get("reason", ""))[:280]
    return verdict, quote, reason


def _normalize(s: str) -> str:
    # Collapse every run of whitespace to a single space and lowercase,
    # so the verbatim-substring check is robust to line breaks and case
    # while still requiring the exact words in the exact order.
    return " ".join(s.lower().split())


def _line_count(s: str) -> int:
    return len([line for line in s.split("\n") if line.strip() != ""])


@allow_storage
class Deal:
    buyer: Address
    seller: Address
    task: str
    expected_lines: u256
    price_atto: u256
    status: str  # FUNDED | DELIVERED | RELEASED | DISPUTED | RESOLVED_RELEASE | RESOLVED_REFUND
    deliverable: str
    dispute_reason: str
    verdict: str  # "" | FULFILLED | BREACH
    reason: str
    quote: str

    def __init__(
        self,
        buyer: Address,
        seller: Address,
        task: str,
        expected_lines: u256,
        price_atto: u256,
        status: str,
        deliverable: str,
        dispute_reason: str,
        verdict: str,
        reason: str,
        quote: str,
    ) -> None:
        self.buyer = buyer
        self.seller = seller
        self.task = task
        self.expected_lines = expected_lines
        self.price_atto = price_atto
        self.status = status
        self.deliverable = deliverable
        self.dispute_reason = dispute_reason
        self.verdict = verdict
        self.reason = reason
        self.quote = quote


@gl.evm.contract_interface
class _Recipient:
    # EVM contract interface to an EOA (plain value transfer, no calls).
    # The SDK's contract_generator requires View/Write nested classes even
    # when empty (see genlayer/py/evm/generate.py ContractDeclaration);
    # emit_transfer lives on the base ContractProxy, not on declared methods.
    class View:
        pass

    class Write:
        pass


class DealCourt(gl.Contract):
    owner: Address
    deals: TreeMap[str, Deal]
    deal_order: DynArray[str]

    def __init__(self):
        self.owner = gl.message.sender_address

    @gl.public.write.payable
    def create_deal(self, deal_id: str, seller: str, task: str, expected_lines: u256) -> None:
        deal_id = deal_id.strip()
        if len(deal_id) == 0 or len(deal_id) > 64:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} deal_id must be 1-64 characters")
        if deal_id in self.deals:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} deal_id already exists")
        if len(task.strip()) == 0 or len(task) > 500:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} task must be 1-500 characters")
        if expected_lines <= u256(0) or expected_lines > u256(100):
            raise gl.vm.UserError(f"{ERROR_EXPECTED} expected_lines must be 1-100")
        amount = gl.message.value
        if amount <= u256(0):
            raise gl.vm.UserError(f"{ERROR_EXPECTED} must send GEN with this transaction")
        self.deals[deal_id] = Deal(
            buyer=gl.message.sender_address,
            seller=Address(seller),
            task=task,
            expected_lines=expected_lines,
            price_atto=amount,
            status="FUNDED",
            deliverable="",
            dispute_reason="",
            verdict="",
            reason="",
            quote="",
        )
        self.deal_order.append(deal_id)

    @gl.public.write
    def deliver(self, deal_id: str, deliverable: str) -> None:
        deal = self._get_deal_or_raise(deal_id)
        if gl.message.sender_address != deal.seller:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} only the seller can deliver")
        if deal.status != "FUNDED":
            raise gl.vm.UserError(f"{ERROR_EXPECTED} deal is not FUNDED (status: {deal.status})")
        deliverable = deliverable.strip()
        if len(deliverable) < MIN_DELIVERABLE_CHARS or len(deliverable) > MAX_DELIVERABLE_CHARS:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} deliverable must be 10-2000 characters")
        deal.deliverable = deliverable
        deal.status = "DELIVERED"
        self.deals[deal_id] = deal

    @gl.public.write
    def accept(self, deal_id: str) -> None:
        deal = self._get_deal_or_raise(deal_id)
        if gl.message.sender_address != deal.buyer:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} only the buyer can accept")
        if deal.status != "DELIVERED":
            raise gl.vm.UserError(f"{ERROR_EXPECTED} deal is not DELIVERED (status: {deal.status})")
        deal.status = "RELEASED"
        self.deals[deal_id] = deal
        self._pay(deal.seller, deal.price_atto)

    @gl.public.write
    def dispute(self, deal_id: str, reason: str) -> None:
        deal = self._get_deal_or_raise(deal_id)
        if gl.message.sender_address != deal.buyer:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} only the buyer can dispute")
        if deal.status != "DELIVERED":
            raise gl.vm.UserError(f"{ERROR_EXPECTED} deal is not DELIVERED (status: {deal.status})")
        reason = reason.strip()
        if len(reason) == 0 or len(reason) > 500:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} reason must be 1-500 characters")
        deal.dispute_reason = reason
        deal.status = "DISPUTED"
        self.deals[deal_id] = deal

    @gl.public.write
    def resolve_dispute(self, deal_id: str) -> str:
        deal = self._get_deal_or_raise(deal_id)
        if deal.status != "DISPUTED":
            raise gl.vm.UserError(f"{ERROR_EXPECTED} deal is not DISPUTED (status: {deal.status})")

        task = deal.task
        deliverable = deal.deliverable
        dispute_reason = deal.dispute_reason
        expected_lines = int(deal.expected_lines)

        def judge() -> str:
            # Deterministic form gate (code, not prompt): a deliverable
            # with the wrong number of lines can never satisfy a
            # line-count task, so the LLM is never even asked.
            lines = _line_count(deliverable)
            if lines != expected_lines:
                return (
                    "BREACH||deliverable has "
                    + str(lines)
                    + " lines, task requires exactly "
                    + str(expected_lines)
                )
            prompt = f"""You are a strict adjudicator for an Internet Court deal. Below are the agreed terms, the deliverable, and the buyer's dispute. Decide ONLY from the deliverable whether it satisfies the agreed task.

Agreed task: "{task}"

Deliverable:
\"\"\"
{deliverable}
\"\"\"

Buyer's dispute: "{dispute_reason}"

Rules:
- FULFILLED: the deliverable satisfies the agreed task as written (form and topic).
- BREACH: the deliverable does not satisfy the agreed task (wrong form, wrong topic, or incomplete).
Do not use outside knowledge. Judge only what the deliverable shows.

You MUST also cite your evidence: quote ONE line copied VERBATIM from the deliverable above (exact words in exact order, 10-300 characters). Do not paraphrase and do not invent the quote.

Reply with JSON only: {{"verdict": "FULFILLED" | "BREACH", "quote": "<one line copied verbatim from the deliverable>", "reason": "<one short sentence>"}}"""
            result = gl.nondet.exec_prompt(prompt, response_format="json")
            # Strict validation: a missing or unrecognized verdict token
            # raises [LLM_ERROR] here — never a fallback BREACH.
            verdict, quote, reason = _validate_verdict(result)
            # Deterministic evidence gate: a FULFILLED verdict must cite a
            # line that actually appears verbatim in the deliverable.
            if verdict == "FULFILLED":
                q = _normalize(quote)
                if len(q) < MIN_QUOTE_CHARS or len(q) > MAX_QUOTE_CHARS or q not in _normalize(deliverable):
                    return "BREACH|" + quote + "|cited quote not found verbatim in deliverable"
            return verdict + "|" + quote + "|" + reason

        def validator(leader_result) -> bool:
            if not isinstance(leader_result, gl.vm.Return):
                return False
            outcome = str(leader_result.calldata)
            leader_verdict, _, rest = outcome.partition("|")
            leader_quote, _, _ = rest.partition("|")
            # Strict verdict validation (steward fix, 19 Dec 2026):
            # reject a missing/unrecognized leader verdict token BEFORE
            # any consensus comparison — never accept a fallback BREACH.
            if leader_verdict not in VALID_VERDICTS:
                return False
            # Independent re-check of the verbatim-quote gate on this
            # validator's own view of the deliverable.
            if leader_verdict == "FULFILLED":
                q = _normalize(leader_quote)
                if len(q) < MIN_QUOTE_CHARS or len(q) > MAX_QUOTE_CHARS or q not in _normalize(deliverable):
                    return False
            # Independent re-judgment. If this validator's own view of
            # the verdict is invalid (no/unrecognized token), that is a
            # disagreement — never a BREACH.
            try:
                own_verdict = judge().split("|")[0]
            except gl.vm.UserError:
                return False
            return leader_verdict == own_verdict

        outcome = gl.vm.run_nondet_unsafe(judge, validator)
        verdict, _, rest = outcome.partition("|")
        quote, _, reason = rest.partition("|")
        # Belt and braces (steward fix, 19 Dec 2026): even if consensus
        # somehow returned an invalid verdict token, never settle on it.
        # Raising here reverts the whole call — the deal stays DISPUTED
        # and the escrow does not move.
        if verdict not in VALID_VERDICTS:
            raise gl.vm.UserError(f"{ERROR_LLM} consensus produced invalid verdict: {verdict}")

        deal.verdict = verdict
        deal.quote = quote
        deal.reason = reason
        if verdict == "FULFILLED":
            deal.status = "RESOLVED_RELEASE"
            self.deals[deal_id] = deal
            self._pay(deal.seller, deal.price_atto)
        else:
            deal.status = "RESOLVED_REFUND"
            self.deals[deal_id] = deal
            self._pay(deal.buyer, deal.price_atto)
        return verdict

    def _pay(self, to: Address, amount: u256) -> None:
        if amount <= u256(0):
            raise gl.vm.UserError(f"{ERROR_EXPECTED} payout amount must be positive")
        if self.balance < amount:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} escrow balance insufficient for payout")
        _Recipient(to).emit_transfer(value=amount)

    def _get_deal_or_raise(self, deal_id: str) -> Deal:
        if deal_id not in self.deals:
            raise gl.vm.UserError(f"{ERROR_EXPECTED} unknown deal_id")
        return self.deals[deal_id]

    @gl.public.view
    def get_deal(self, deal_id: str) -> str:
        deal = self._get_deal_or_raise(deal_id)
        return (
            deal.status
            + " | task: "
            + deal.task
            + " | price_atto: "
            + str(deal.price_atto)
            + ' | deliverable: "'
            + deal.deliverable
            + '" | dispute: '
            + deal.dispute_reason
            + " | verdict: "
            + deal.verdict
            + " | reason: "
            + deal.reason
        )

    @gl.public.view
    def get_count(self) -> u256:
        return u256(len(self.deal_order))

    @gl.public.view
    def get_latest(self) -> str:
        if len(self.deal_order) == 0:
            return "no deals yet"
        return self.get_deal(self.deal_order[len(self.deal_order) - 1])

    @gl.public.view
    def get_escrow_balance(self) -> u256:
        return self.balance
