# Direct-mode tests for DealCourt (fast, in-memory, ~30-50ms each).
#
# Run:  pytest tests/direct/ -v
# Needs: pip install -r requirements-dev.txt  (pytest + genlayer-test plugin)
#
# What direct mode covers: state transitions, validation, access control,
# the deterministic form/quote gates, and the judge/validator logic with
# mocked LLM responses. It does NOT exercise real validator consensus
# (leader function only) and does NOT simulate EVM value transfers to
# EOAs — so these tests assert status transitions and stored verdicts,
# NOT balance movements. Real GEN movement is verified by scripts/demo.mjs
# on Studio testnet.
#
# Mocking the judge: the judge prompt embeds the deliverable verbatim, so
# mock_llm regexes match on distinctive deliverable text.
#   - limerick deliverable contains "There once was a chain"
#   - haiku deliverable contains "GenLayer judges"

import json

ONE_GEN = 10**18
TASK = "Write a haiku about GenLayer (exactly 3 lines, 5-7-5 syllables)"
LIMERICK = """There once was a chain from GenLayer,
whose validators worked night and day, yer —
they'd judge every deal
with remarkable zeal,
and settle each claim the fair way, yer."""
HAIKU = """GenLayer judges —
five validators agree,
the deal is settled."""


def _mock_judge(direct_vm, verdict, quote, reason):
    direct_vm.mock_llm(
        r".*strict adjudicator for an Internet Court deal.*",
        json.dumps({"verdict": verdict, "quote": quote, "reason": reason}),
    )


def _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob, deal_id="deal-001"):
    contract = direct_deploy("contracts/deal_court.py")
    # Direct mode does not credit the contract on payable calls, so fund
    # the escrow explicitly with the VM's Foundry-style deal cheatcode —
    # otherwise _pay's self.balance guard fails on accept/resolve even
    # though create_deal received the value in gl.message.value.
    direct_vm.deal(direct_vm._contract_address, ONE_GEN)
    direct_vm.sender = direct_alice
    direct_vm.value = ONE_GEN
    contract.create_deal(deal_id, str(direct_bob), TASK, 3)
    direct_vm.value = 0
    return contract


def test_create_deal_funds_escrow(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    assert contract.get_count() == 1
    deal = contract.get_deal("deal-001")
    assert deal.startswith("FUNDED")
    assert "haiku about GenLayer" in deal
    assert str(ONE_GEN) in deal


def test_create_deal_requires_value(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy("contracts/deal_court.py")
    direct_vm.sender = direct_alice
    direct_vm.value = 0
    with direct_vm.expect_revert("must send GEN"):
        contract.create_deal("deal-001", str(direct_bob), TASK, 3)


def test_create_deal_rejects_duplicate_id(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_alice
    direct_vm.value = ONE_GEN
    with direct_vm.expect_revert("already exists"):
        contract.create_deal("deal-001", str(direct_bob), TASK, 3)


def test_only_seller_can_deliver(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_alice  # buyer, not seller
    with direct_vm.expect_revert("only the seller can deliver"):
        contract.deliver("deal-001", HAIKU)


def test_deliver_stores_text_and_moves_to_delivered(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", HAIKU)
    deal = contract.get_deal("deal-001")
    assert deal.startswith("DELIVERED")
    assert "GenLayer judges" in deal


def test_accept_releases_to_seller(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", HAIKU)
    direct_vm.sender = direct_alice
    contract.accept("deal-001")
    assert contract.get_deal("deal-001").startswith("RELEASED")


def test_only_buyer_can_accept_or_dispute(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", HAIKU)
    with direct_vm.expect_revert("only the buyer can accept"):
        contract.accept("deal-001")
    with direct_vm.expect_revert("only the buyer can dispute"):
        contract.dispute("deal-001", "not a haiku")


def test_dispute_limerick_resolves_breach_refund(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", LIMERICK)
    direct_vm.sender = direct_alice
    contract.dispute("deal-001", "deliverable is a limerick, not a haiku")
    # The 5-line form gate forces BREACH before the LLM is even asked.
    verdict = contract.resolve_dispute("deal-001")
    assert verdict == "BREACH"
    deal = contract.get_deal("deal-001")
    assert deal.startswith("RESOLVED_REFUND")
    assert "BREACH" in deal
    assert "5 lines" in deal


def test_dispute_haiku_resolves_fulfilled_release(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", HAIKU)
    direct_vm.sender = direct_alice
    contract.dispute("deal-001", "syllables feel off, please check")
    _mock_judge(direct_vm, "FULFILLED", "GenLayer judges —", "three lines, on topic, 5-7-5")
    verdict = contract.resolve_dispute("deal-001")
    assert verdict == "FULFILLED"
    deal = contract.get_deal("deal-001")
    assert deal.startswith("RESOLVED_RELEASE")
    assert "FULFILLED" in deal


def test_fulfilled_with_invented_quote_forced_breach(direct_vm, direct_deploy, direct_alice, direct_bob):
    # The LLM claims FULFILLED but cites a line that is not in the
    # deliverable — the deterministic quote gate forces BREACH.
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", HAIKU)
    direct_vm.sender = direct_alice
    contract.dispute("deal-001", "check the quote")
    _mock_judge(direct_vm, "FULFILLED", "a line that was never written", "looks fine")
    verdict = contract.resolve_dispute("deal-001")
    assert verdict == "BREACH"
    assert contract.get_deal("deal-001").startswith("RESOLVED_REFUND")


def test_missing_verdict_rejects_resolution(direct_vm, direct_deploy, direct_alice, direct_bob):
    # Steward fix (19 Dec 2026): a judge JSON with NO verdict field is
    # INVALID — the dispute must NOT resolve to a fallback BREACH. The
    # deal stays DISPUTED and the escrow is untouched.
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", HAIKU)
    direct_vm.sender = direct_alice
    contract.dispute("deal-001", "check the verdict")
    direct_vm.mock_llm(
        r".*strict adjudicator for an Internet Court deal.*",
        json.dumps({"quote": "GenLayer judges —", "reason": "no verdict field"}),
    )
    with direct_vm.expect_revert("no verdict"):
        contract.resolve_dispute("deal-001")
    deal = contract.get_deal("deal-001")
    assert deal.startswith("DISPUTED")
    assert "BREACH" not in deal and "FULFILLED" not in deal  # no verdict stored
    assert contract.get_escrow_balance() == ONE_GEN


def test_unrecognized_verdict_rejects_resolution(direct_vm, direct_deploy, direct_alice, direct_bob):
    # Steward fix (19 Dec 2026): an unrecognized verdict token is INVALID
    # — never converted to a fallback BREACH.
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", HAIKU)
    direct_vm.sender = direct_alice
    contract.dispute("deal-001", "check the verdict")
    _mock_judge(direct_vm, "PARTIAL", "GenLayer judges —", "half done")
    with direct_vm.expect_revert("unrecognized verdict"):
        contract.resolve_dispute("deal-001")
    deal = contract.get_deal("deal-001")
    assert deal.startswith("DISPUTED")
    assert contract.get_escrow_balance() == ONE_GEN


def test_resolve_before_dispute_reverts(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_bob
    contract.deliver("deal-001", HAIKU)
    with direct_vm.expect_revert("not DISPUTED"):
        contract.resolve_dispute("deal-001")


def test_unknown_deal_reverts(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = _fund_deal(direct_vm, direct_deploy, direct_alice, direct_bob)
    with direct_vm.expect_revert("unknown deal_id"):
        contract.get_deal("deal-999")
