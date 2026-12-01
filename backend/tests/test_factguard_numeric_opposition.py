import unittest
from unittest.mock import Mock, patch

from models.HybriNews_AI_EN.ai_engine import core
from models.HybriNews_AI_EN.ai_engine.factguard_v3_adaptive import MinimalFactGuard


SUPPORT = 'The Democratic Progressive Party (DPP) won 10 of Taiwan’s 22 mayoral and county magistrate races.'
OTHER_PARTY = 'The opposition Kuomintang (KMT) won 11 races.'
CONFLICT = 'The Democratic Progressive Party (DPP) won 11 of Taiwan’s 22 mayoral and county magistrate races.'
CLAIM = 'Ruling party wins 10 of Taiwan’s 22 mayoral and county magistrate races.'

ENTAILED = dict(entailment=.99, contradiction=.001, neutral=.009)
CONTRADICTED = dict(entailment=.009, contradiction=.99, neutral=.001)
NEUTRAL = dict(entailment=.009, contradiction=.001, neutral=.99)


class NumericOppositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.segmenter = core.spacy.blank('en')
        cls.segmenter.add_pipe('sentencizer')

    def check(self, claim, source, retrieved, scores):
        verifier = Mock()
        verifier.tokenizer.return_value = {'input_ids': [1, 2]}
        verifier.batched.side_effect = lambda pairs: [scores[premise] for premise, _ in pairs]
        policy = dict(entail=.60, contra=.25, strong_contra=.85, relevance=.60, joint_top_k=0)
        guard = MinimalFactGuard(core, verifier, policy)
        with (
            patch.object(core, 'segmenter', self.segmenter, create=True),
            patch.object(core, 'fg_claim_facts', side_effect=lambda text: dict(
                numbers=sorted(core.fg_numbers(text)), entities=[], dates=[],
            )),
            patch.object(core, 'fg_retrieve', return_value=retrieved),
            patch.object(core, 'fg_retrieve_expanded', return_value=[]),
            patch.object(guard, 'context_span_patch', return_value=None),
        ):
            return guard.check_claims([claim], core.fg_context(source))[0]

    def test_other_party_in_a_long_window_does_not_block_supported_count(self):
        opening = 'Taiwan’s ruling party improved on its previous result.'
        support = f'{opening} {SUPPORT}'
        opposition = f'{SUPPORT} {OTHER_PARTY}'
        result = self.check(CLAIM, f'{support} {OTHER_PARTY}', [support, opposition], {
            support: ENTAILED, opposition: CONTRADICTED, SUPPORT: ENTAILED, OTHER_PARTY: NEUTRAL,
        })
        self.assertEqual(result['status'], 'supported')
        self.assertEqual(result['opposing_evidence'], [])

    def test_wrong_count_remains_contradicted(self):
        source = f'{SUPPORT} {OTHER_PARTY}'
        result = self.check(CLAIM.replace('10 of', '11 of'), source, [source, SUPPORT], {
            source: CONTRADICTED, SUPPORT: CONTRADICTED,
        })
        self.assertEqual(result['status'], 'contradicted')

    def test_same_party_conflict_remains_reviewable(self):
        source = f'{SUPPORT} {CONFLICT}'
        result = self.check(CLAIM, source, [SUPPORT, source], {
            SUPPORT: ENTAILED, source: CONTRADICTED, CONFLICT: CONTRADICTED,
        })
        self.assertEqual(result['basis'], 'conflicting_evidence')
        self.assertEqual(result['opposing_evidence'][0]['premise'], source)

    def test_contextual_correction_remains_reviewable(self):
        correction = 'The final tally was later revised to 11.'
        source = f'{SUPPORT} {correction}'
        result = self.check(CLAIM, source, [SUPPORT, source], {
            SUPPORT: ENTAILED, source: CONTRADICTED, correction: NEUTRAL,
        })
        self.assertEqual(result['basis'], 'conflicting_evidence')


if __name__ == '__main__':
    unittest.main()
