import unittest
from unittest.mock import Mock, patch

from models.HybriNews_AI_VI.ai_engine_vi import abstractive, core


SOURCE = "Sở Giao thông thông báo cầu sẽ mở lại vào sáng thứ Sáu."
VERBATIM = "SỞ GIAO THÔNG thông báo cầu sẽ mở lại vào sáng thứ Sáu !"
DRAFT = "Sở Giao thông dự kiến mở lại cầu trong sáng thứ Sáu."
INCORRECT = "Sở Giao thông đóng cầu vào sáng thứ Sáu."


def assessment(text, status):
    supported = status == "SUPPORTED"
    return {
        "text": text,
        "checks": [{"claim": text, "status": status, "best": {"indices": [0], "entailment": 0.95}}],
        "quality": {"ok": True, "tokens": len(core.words(text))},
        "coverage": [{"text": SOURCE, "weight": 1.0, "covered": False}],
        "coverage_proxy": 0.0,
        "supported": [text] if supported else [],
        "unsupported": int(not supported),
        "contradicted": int(status == "CONTRADICTED"),
        "gate": supported,
    }


class VietnameseAbstractiveTests(unittest.TestCase):
    def run_pipeline(self, first_pass, second_pass, statuses):
        engine = object.__new__(abstractive.VietnameseAbstractivePipeline)
        engine.cfg = {"model_version": "vi-test"}
        row = {"ids": [1], "sentences": [SOURCE], "evidence": SOURCE}
        context = Mock()
        context.assess.side_effect = lambda text: assessment(text, statuses[text])
        with (
            patch.object(core, "clear_article_cache"),
            patch.object(core, "prepare_rows", return_value=[row]),
            patch.object(core, "NLI_SANITY", True, create=True),
            patch.object(core, "AEVContext", return_value=context),
            patch.object(core, "generate", return_value=[first_pass]),
            patch.object(abstractive, "_focused_input", return_value=[2]),
            patch.object(abstractive, "_regenerate", return_value=second_pass) as regenerate,
        ):
            result = engine.summarize(SOURCE)

        regenerate.assert_called_once_with([2], [SOURCE])
        return result, context.assess

    def test_retries_verbatim_output_and_keeps_a_supported_paraphrase(self):
        result, assess = self.run_pipeline([VERBATIM], [INCORRECT, DRAFT], {
            INCORRECT: "CONTRADICTED", DRAFT: "SUPPORTED",
        })

        self.assertEqual([call.args[0] for call in assess.call_args_list], [INCORRECT, DRAFT])
        self.assertEqual(result["final_summary"], DRAFT)
        self.assertEqual(result["verification_status"], "SOURCE_SUPPORTED_PROXY")
        self.assertEqual(result["claims"], assessment(DRAFT, "SUPPORTED")["checks"])
        self.assertEqual(result["evidence"], SOURCE)

    def test_unverified_generated_draft_is_preserved_for_review(self):
        result, _ = self.run_pipeline([DRAFT], [VERBATIM], {DRAFT: "UNVERIFIED"})

        self.assertEqual(result["verification_status"], "REVIEW_REQUIRED")
        self.assertEqual(result["final_summary"], DRAFT)
        self.assertEqual(result["claims"], assessment(DRAFT, "UNVERIFIED")["checks"])

    def test_prefers_stronger_evidence_between_equally_complete_candidates(self):
        alternative = "Cầu dự kiến mở lại sáng thứ Sáu theo lịch của Sở Giao thông."
        stronger = assessment(DRAFT, "SUPPORTED")
        weaker = assessment(alternative, "SUPPORTED")
        weaker["checks"][0]["best"]["entailment"] = 0.82
        context = Mock()
        context.assess.side_effect = [weaker, stronger]

        best = abstractive._compare_candidates([alternative, DRAFT], context, set(), set(), None)

        self.assertEqual(best[1]["text"], DRAFT)

    def test_expands_with_distinct_supported_sentences_within_the_token_budget(self):
        detail = "Xe buýt sẽ hoạt động trên cầu từ sáng thứ Sáu."
        repeated = "Sở Giao thông dự kiến mở cầu vào sáng thứ Sáu."
        long_sentence = " ".join(["vượt"] * core.OUTPUT_BUDGET) + "."
        statuses = {detail: "SUPPORTED", repeated: "SUPPORTED", INCORRECT: "CONTRADICTED"}
        context = Mock()
        context.check.side_effect = lambda text: {"status": statuses[text]}
        best = ((), assessment(DRAFT.rstrip("."), "SUPPORTED"))

        with (
            patch.object(core, "vit_ids", side_effect=lambda text: [0] * (len(core.words(text)) + 1)),
            patch.object(core, "ent", side_effect=lambda _, sentence: sentence == repeated),
            patch.object(core, "soft_missing", return_value={}),
        ):
            expanded = abstractive._expanded_candidates(
                [detail, repeated, INCORRECT, SOURCE, long_sentence], best, context, {tuple(core.words(SOURCE))}, SOURCE,
            )

        self.assertEqual(expanded, [f"{DRAFT} {detail}"])

    def test_regional_summary_cannot_import_a_number_from_another_passage(self):
        source = "Tỷ lệ lấp đầy nhà xưởng đạt 91,6%, tăng 12,7%."
        self.assertTrue(abstractive._grounded_numbers("Tỷ lệ lấp đầy nhà xưởng là 91,6 %.", source))
        self.assertFalse(abstractive._grounded_numbers("Tỷ lệ lấp đầy nhà xưởng đạt 76,3%, tăng 12,7%.", source))

    def test_keeps_grounded_sentence_when_another_sentence_has_an_invented_number(self):
        source = "Đại diện Sở Giao thông cho biết 12 tuyến xe buýt sẽ hoạt động trở lại."
        detail = "Sở Giao thông dự kiến đưa 12 tuyến xe buýt vào hoạt động trở lại."
        mixed = f"Tuy nhiên, {detail} Cầu sẽ có 87 tuyến xe buýt."
        context = Mock()
        context.check.return_value = {"status": "SUPPORTED"}
        best = ((), assessment(DRAFT, "SUPPORTED"))
        with (
            patch.object(core, "vit_ids", side_effect=lambda text: core.words(text)),
            patch.object(core, "ent", return_value=False),
        ):
            expanded = abstractive._expanded_candidates(
                [mixed], best, context, {tuple(core.words(source))}, source,
            )

        self.assertEqual(expanded, [f"{DRAFT} {detail}"])
        context.check.assert_called_once_with(detail)

    def test_passages_prioritize_uncovered_topics_over_revisiting_one_topic(self):
        paragraphs = [SOURCE, "Lượng xe dự kiến tăng.", "Nhiều tuyến xe sẽ hoạt động.", "Công nhân đã sửa mặt cầu."]
        row = {"ids": ["full"], "sentences": paragraphs, "relevance": [0.99, 0.8, 0.7, 0.3]}
        coverage = [
            {"index": 0, "cluster": 0, "weight": 1.0, "covered": True},
            {"index": 1, "cluster": 1, "weight": 0.9, "covered": False},
            {"index": 2, "cluster": 1, "weight": 0.8, "covered": False},
            {"index": 3, "cluster": 2, "weight": 0.4, "covered": False},
        ]
        with patch.object(core, "vit_ids", side_effect=core.words):
            passages = abstractive._passage_inputs(row, paragraphs, coverage)

        self.assertEqual([source for _, source in passages], [paragraphs[1], paragraphs[3], paragraphs[2]])

    def test_reported_prefix_preserves_the_speaker_and_the_start_of_the_fact(self):
        source = "Sở Giao thông thông báo 12 tuyến xe buýt sẽ hoạt động trở lại từ đầu tuần sau."
        self.assertEqual(abstractive._reported_prefix(source), "Sở Giao thông thông báo 12 tuyến xe buýt")
        self.assertEqual(abstractive._reported_prefix("12 tuyến xe buýt sẽ hoạt động trở lại."), "")

    def test_first_passage_can_clarify_the_lead_even_when_a_later_event_has_higher_weight(self):
        lead = "Giới chức cho biết hơn 10 tuyến xe buýt sẽ hoạt động trở lại tại Hà Nội."
        detail = "Sở Giao thông thông báo 12 tuyến xe buýt sẽ hoạt động trở lại tại Hà Nội vào sáng thứ Sáu."
        background = "Thành phố dự kiến đưa thêm xe điện vào phục vụ trong quý sau."
        paragraphs = [lead, detail, background]
        row = {"ids": ["full"], "sentences": paragraphs, "relevance": [0.85, 0.4, 0.9]}
        coverage = [{"index": 2, "cluster": 2, "weight": 1.0, "covered": False}]
        with patch.object(core, "vit_ids", side_effect=core.words):
            passages = abstractive._passage_inputs(row, paragraphs, coverage, DRAFT)

        self.assertEqual(passages[0][1], detail)

    def test_retains_reported_attribution_when_two_candidates_cover_the_same_fact(self):
        reported = "Sở Giao thông cho biết cầu dự kiến mở lại vào thứ Sáu."
        unattributed = "Cầu dự kiến mở lại vào thứ Sáu."
        with_attribution = assessment(reported, "SUPPORTED")
        without_attribution = assessment(unattributed, "SUPPORTED")
        with_attribution["checks"][0]["best"]["entailment"] = 0.85
        context = Mock()
        context.assess.side_effect = [without_attribution, with_attribution]

        best = abstractive._compare_candidates([unattributed, reported], context, set(), set(), None)

        self.assertEqual(best[1]["text"], reported)

    def test_improves_coverage_without_dropping_a_previously_supported_quantity(self):
        accepted = "Sở Giao thông cho biết 12 tuyến xe buýt sẽ hoạt động trở lại."
        addition = "Cầu An Phú dự kiến mở lại sáng thứ Sáu."
        combined = f"{accepted} {addition}"
        base = assessment(accepted, "SUPPORTED")
        standalone = assessment(addition, "SUPPORTED")
        standalone["coverage_proxy"] = 1.0
        expanded = assessment(combined, "SUPPORTED")
        expanded["supported"] = [accepted, addition]
        expanded["checks"] = [*base["checks"], *standalone["checks"]]
        expanded["coverage_proxy"] = 0.5
        context = Mock()
        candidates = {addition: standalone, combined: expanded}
        context.assess.side_effect = lambda text: candidates[text]

        best = abstractive._compare_candidates(
            [addition, combined], context, set(), set(), ((True, 0.0), base), base["supported"],
        )

        self.assertEqual(best[1]["supported"], [accepted, addition])
        context.assess.assert_called_once_with(combined)

    def test_a_paraphrase_cannot_remove_the_reporting_attribution(self):
        reported = "Sở Giao thông cho biết cầu dự kiến mở lại vào thứ Sáu."
        unattributed = "Cầu dự kiến mở lại vào thứ Sáu."
        with patch.object(core, "ent", return_value=True):
            self.assertFalse(abstractive._retains_claims([reported], [unattributed]))

    def test_passage_search_reserves_a_distinct_quantitative_report(self):
        report = "Sở Giao thông cho biết 12 tuyến xe buýt sẽ hoạt động trở lại."
        paragraphs = [SOURCE, report, "Cầu đã được sửa mặt đường.", "Ga tàu mở cửa sớm hơn.", "Bến xe đã mở thêm lối vào."]
        row = {"ids": ["full"], "sentences": paragraphs, "relevance": [0.8, 0.6, 0.7, 0.5, 0.4]}
        coverage = [{"index": i, "cluster": i, "weight": 1.0, "covered": False} for i in (2, 3, 4)]
        with patch.object(core, "vit_ids", side_effect=core.words):
            passages = abstractive._passage_inputs(row, paragraphs, coverage, SOURCE)

        self.assertEqual([source for _, source in passages], [*paragraphs[2:], report])

    def test_comparison_accepts_128_tokens_and_rejects_129_tokens(self):
        at_limit = assessment(DRAFT, "SUPPORTED")
        over_limit = assessment(SOURCE, "SUPPORTED")
        at_limit["quality"]["tokens"] = 128
        over_limit["quality"]["tokens"] = 129
        over_limit["coverage_proxy"] = 1.0
        context = Mock()
        context.assess.side_effect = [at_limit, over_limit]

        best = abstractive._compare_candidates([DRAFT, SOURCE], context, set(), set(), None)

        self.assertEqual(best[1]["text"], DRAFT)

    def test_only_verbatim_or_contradicted_outputs_fail_explicitly(self):
        with self.assertRaisesRegex(RuntimeError, "No non-verbatim Vietnamese summary"):
            self.run_pipeline([VERBATIM], [INCORRECT], {INCORRECT: "CONTRADICTED"})
