import unittest
from threading import RLock
from unittest.mock import patch

from app.services.english_summary_pipeline import EnglishSummaryPipeline, HybriNewsPipeline, core


SOURCE = (
    "The mayor has avoided much of the criticism the right has traditionally directed at progressives "
    "as crime and violence have continued to decline."
)
SUPPORTED = {"claim": "The mayor has avoided criticism as crime has declined.", "status": "supported", "premise": SOURCE}
UNSUPPORTED = {
    "claim": "Closing Rikers is a bold move for a progressive mayor who has avoided much of the criticism "
             "the right has traditionally directed at progressives .",
    "status": "unverified", "premise": SOURCE, "missing": {"entities": ["closing rikers"]},
}


class EnglishSummaryRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.pipeline = EnglishSummaryPipeline.__new__(EnglishSummaryPipeline)
        self.pipeline.lock = RLock()
        self.pipeline.cfg = {}
        segmenter = core.spacy.blank("en")
        segmenter.add_pipe("sentencizer")
        self.enterContext(patch.object(core, "segmenter", segmenter, create=True))
        self.enterContext(patch.object(core, "FG_MAX_TOKENS", 142, create=True))
        self.enterContext(patch.object(core, "fg_token_len", side_effect=lambda text: len(text.split())))
        self.enterContext(patch.object(core, "fg_quality", return_value={"ok": True}))
        self.enterContext(patch.object(core, "fg_source_usable", return_value=True))

    def blocked(self, claims):
        return dict(verification_status="REVIEW_REQUIRED", display_eligible=False, final_summary="",
                    candidate_summary=" ".join(claim["claim"] for claim in claims), claims=claims,
                    raw_verification={"claims": claims}, model_version="test-v1", edits=[],
                    timing_s_per_article={"total": 1.0})

    def test_missing_rikers_entity_keeps_the_supported_sentence(self):
        orphan = {**SUPPORTED, "claim": "This drew criticism."}
        blocked = self.blocked([SUPPORTED, UNSUPPORTED, orphan])
        with patch.object(HybriNewsPipeline, "summarize", return_value=blocked):
            actual = self.pipeline.summarize(SOURCE)
        self.assertEqual(actual["verification_status"], "USABLE_WITH_CAUTION")
        self.assertEqual(actual["final_summary"], SUPPORTED["claim"])
        self.assertEqual(actual["claims"], [SUPPORTED])
        self.assertEqual(actual["evidence"], SOURCE)
        self.assertEqual(actual["edits"][-1]["action"], "keep_supported_claims")

    def test_recovers_main_point_from_source_when_the_draft_blends_it_with_other_facts(self):
        lead = "The mayor plans to close Rikers Island by 2027."
        related = "The plan to close Rikers Island would need approval from the City Council."
        self.pipeline.verifier = object()
        self.pipeline.cfg = {"lead_coverage": dict(context_sentences=3, lead_sentences=3, max_lead_tokens=55),
                             "factguard": {}}
        source = f"{lead} {SOURCE} {related}"
        with (
            patch.object(HybriNewsPipeline, "summarize", return_value=self.blocked([SUPPORTED, UNSUPPORTED])),
            patch.object(core, "fg_parser", core.segmenter, create=True),
            patch("app.services.english_summary_pipeline.MinimalFactGuard") as guard,
        ):
            guard.return_value.retention.return_value = 0.0
            actual = self.pipeline.summarize(source)
        self.assertEqual(actual["final_summary"], f"{lead} {SUPPORTED['claim']}")
        self.assertEqual(actual["claims"][0]["premise"], lead)
        self.assertEqual(actual["edits"][-1]["action"], "restore_uncovered_lead")

    def test_preserves_independently_supported_part_of_a_mixed_sentence(self):
        mixed = {**UNSUPPORTED, "basis": "atomic_insufficient_evidence", "atomic_claims": [
            {**SUPPORTED, "claim": SUPPORTED["claim"].rstrip(".")},
            UNSUPPORTED,
        ]}
        with patch.object(HybriNewsPipeline, "summarize", return_value=self.blocked([mixed])):
            actual = self.pipeline.summarize(SOURCE)
        self.assertEqual(actual["final_summary"], SUPPORTED["claim"])
        self.assertEqual(actual["claims"], [SUPPORTED])

    def test_keeps_only_low_risk_uncertain_claims_with_a_review_notice(self):
        tentative = dict(claim="The approach drew political attention.", status="unverified", premise=SOURCE,
                         basis="insufficient_evidence")
        conflicted = dict(claim="The mayor faced broad criticism.", status="unverified", premise=SOURCE,
                          basis="conflicting_evidence")
        blocked = self.blocked([SUPPORTED, UNSUPPORTED, tentative, conflicted])
        blocked["unresolved_risks"] = [dict(claim=claim["claim"], risk=risk) for claim, risk in (
            (UNSUPPORTED, "high"), (tentative, "low"), (conflicted, "high"),
        )]
        with patch.object(HybriNewsPipeline, "summarize", return_value=blocked):
            actual = self.pipeline.summarize(SOURCE)
        self.assertEqual(actual["verification_status"], "USABLE_WITH_CAUTION")
        self.assertIn("need review", actual["notice"])
        self.assertEqual(actual["final_summary"], f"{SUPPORTED['claim']} {tentative['claim']}")
        self.assertEqual(actual["claims"], [SUPPORTED, tentative])

    def test_regenerates_when_no_sentence_is_supported(self):
        with (
            patch.object(HybriNewsPipeline, "summarize", return_value=self.blocked([UNSUPPORTED])),
            patch.object(self.pipeline, "_regenerate_summary", return_value=(SUPPORTED["claim"], [SUPPORTED])) as regenerate,
        ):
            actual = self.pipeline.summarize(SOURCE)
        regenerate.assert_called_once_with(SOURCE, SOURCE)
        self.assertEqual(actual["final_summary"], SUPPORTED["claim"])
        self.assertEqual(actual["claims"], [SUPPORTED])
        self.assertEqual(actual["edits"][-1]["action"], "regenerate_from_source_excerpt")

    def test_failed_regeneration_returns_source_excerpt(self):
        with (
            patch.object(HybriNewsPipeline, "summarize", return_value=self.blocked([UNSUPPORTED])),
            patch.object(self.pipeline, "_regenerate_summary", return_value=("", [])),
        ):
            actual = self.pipeline.summarize(SOURCE)
        self.assertEqual(actual["verification_status"], "FALLBACK")
        self.assertEqual(actual["final_summary"], SOURCE)
        self.assertEqual(actual["claims"], [dict(claim=SOURCE, premise=SOURCE, status="supported",
                                                 reason="exact_source_sentence")])
