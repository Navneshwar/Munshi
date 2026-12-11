"""Explicit Tamil/Tanglish/English approval and rejection, and everything that must NOT count."""
import pytest

from app import voice_orchestrator as orchestrator
from app.voice_approval import classify_response


@pytest.mark.parametrize("text", [
    "சரி", "ஆம்", "ஆமாம்", "சரி, move பண்ணு", "ஆமாம் move பண்ணு", "yes", "confirm", "Yes confirm",
    "sari", "seri move pannu", "ok", "okay move pannunga", "go ahead", "சரி சார்", "approve",
])
def test_explicit_approvals(text):
    assert classify_response(text) == "approve"


@pytest.mark.parametrize("text", [
    "வேண்டாம்", "இல்லை", "வேண்டாம், cancel பண்ணு", "no", "cancel", "vendaam", "venaam cancel pannu", "reject",
])
def test_explicit_rejections(text):
    assert classify_response(text) == "reject"


@pytest.mark.parametrize("text", [
    "What does approve mean?",
    "What is the meaning of approve?",
    "I don't know whether to approve",
    "Tell me what cancel means",
    "yes, show me the stock of fan belt",       # an approval word plus another request
    "no problem, check fuse stock",
    "sari, move pannaadha",                     # yes + a negated verb: ambiguous
    "yes no",                                   # mixed
    "ok cancel",                                # mixed
    "approve?",                                 # a question is not a decision
    "Fuse 10A",
    "What is your name?",
    "",
    "   ",
])
def test_not_a_decision(text):
    assert classify_response(text) is None


def test_orchestrator_needs_a_pending_proposal_to_approve():
    result = orchestrator.orchestrate("சரி, move பண்ணு", pending=True)
    assert (result.status, result.approval_response) == ("approval_response", "approve")

    result = orchestrator.orchestrate("சரி, move பண்ணு", pending=False)
    assert result.approval_response is None
    assert result.status == "no_pending_proposal"
    assert result.interpretation is None  # nothing was interpreted or planned


def test_unrelated_sentences_never_become_approval_even_when_pending():
    for text in ("What does approve mean?", "I don't know whether to approve"):
        assert orchestrator.orchestrate(text, pending=True).approval_response is None
