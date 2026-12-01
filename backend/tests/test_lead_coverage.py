import re
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from models.HybriNews_AI_EN.ai_engine import core, lead_coverage
from models.HybriNews_AI_EN.ai_engine.lead_coverage import (
    covers_lead, recover_lead, select_lead_index,
)


def terms(text):
    return set(re.findall(r'[a-z]+', text.casefold()))


class LeadCoverageTests(unittest.TestCase):
    def setUp(self):
        lemmas = {'died': 'die', 'injuries': 'injury'}
        self.core = SimpleNamespace(
            fg_literal_terms=terms,
            fg_token_len=lambda text: len(text.split()),
            fg_source_usable=lambda text: True,
            fg_parser=lambda text: [SimpleNamespace(lemma_=lemmas.get(word, word), dep_='') for word in terms(text)],
            fg_sentences=lambda text: re.split(r'(?<=\.)\s+', text),
            fg_recall=lambda sentence, lead: len(terms(sentence) & terms(lead)) / len(terms(sentence)),
            redundant=lambda text: 0,
            FG_MAX_TOKENS=142,
        )
        self.lead = 'One tourist died and two others were hurt when elephants attacked the hikers.'
        self.context = 'The hikers were exploring the national park when they encountered elephants.'
        self.detail = 'A guide escaped by climbing a tree after the encounter.'
        self.raw = f'{self.context} {self.detail}'
        self.result = dict(final_summary=self.raw, initial_raw_summary=self.raw, publishable=True, edits=[])
        self.controller = Mock(p={'max_redundancy_growth': .01})
        self.controller.supported_text.return_value = self.raw
        self.controller.contains.return_value = True
        self.controller.guard.retention.return_value = .5

    def test_lead_selection_skips_an_unrelated_opening(self):
        index = select_lead_index(
            self.core, ['Elsewhere visitors enjoyed music downtown until very late.', self.lead, self.context],
            {'context_sentences': 7, 'lead_sentences': 3, 'max_lead_tokens': 55},
        )
        self.assertEqual(index, 1)

    def test_attack_or_injury_alone_does_not_cover_death(self):
        self.assertFalse(covers_lead(
            self.core, self.controller.contains, self.lead, 'Elephants attacked the hikers and two were hurt.',
        ))
        self.controller.contains.assert_not_called()
        self.assertTrue(covers_lead(
            self.core, self.controller.contains, self.lead, 'One death and two injuries were confirmed.',
        ))

    def test_prioritizes_missing_lead_within_budget_and_reverifies(self):
        source = f'{self.lead} {self.raw}'
        verify = Mock()
        final_check = dict(passed=True)
        verify.process.return_value = dict(
            publishable=True, final_verification=final_check, quality={'ok': True}, within_budget=True,
        )
        updated = recover_lead(self.core, self.controller, verify, self.result, source, self.lead, 5,
                               [self.context, self.detail])
        expected = f'{self.lead} {self.context}'
        verify.process.assert_called_once_with(expected, source)
        self.assertEqual(updated['final_summary'], expected)
        self.assertIs(updated['final_verification'], final_check)
        self.assertEqual(updated['edits'][0]['evidence'], self.lead)
        self.assertEqual(updated['claim_retention'], .5)

    def test_failed_reverification_keeps_verified_summary(self):
        verify = Mock()
        verify.process.return_value = {'publishable': False}
        with patch.object(lead_coverage, 'split_opening', return_value=()):
            updated = recover_lead(self.core, self.controller, verify, self.result, f'{self.lead} {self.raw}',
                                   self.lead, 5, [self.context, self.detail])
        self.assertIs(updated, self.result)

    def test_verifies_the_lead_as_independent_claims(self):
        verify = Mock()
        final_check = dict(passed=True)
        verify.process.return_value = {
            'publishable': True, 'final_verification': final_check, 'quality': {'ok': True},
            'within_budget': True,
        }
        parts = ('One tourist died.', 'Two others were hurt when elephants attacked the hikers.')
        source = f'{self.lead} {self.raw}'
        with patch.object(lead_coverage, 'split_opening', return_value=parts):
            updated = recover_lead(self.core, self.controller, verify, self.result, source,
                                   self.lead, 5, [self.context, self.detail])
        verify.process.assert_called_once()
        self.assertTrue(updated['final_summary'].startswith(' '.join(parts)))
        self.assertIs(updated['final_verification'], final_check)

    def test_covered_lead_does_not_trigger_a_rewrite(self):
        self.controller.supported_text.return_value = self.lead
        verify = Mock()
        updated = recover_lead(self.core, self.controller, verify, self.result, self.raw, self.lead, 5, [])
        self.assertIs(updated, self.result)
        verify.process.assert_not_called()

    def test_long_article_evidence_reserves_lead_and_keeps_source_order(self):
        ctx = {'f': {'sentences': ['opening fact', 'context fact', 'low priority']},
               'matrix': np.array([[0., 3., 2.]]), 'memo': {}}
        policy = {'weights': [1.], 'family': 'H7', 'budget': 4}
        with patch.object(core, 'encode', side_effect=lambda text: text.split()):
            self.assertEqual(core.select_evidence_indices(ctx, policy, force_exact=True, preferred_index=0), [0, 1])
            self.assertEqual(core.select_evidence_indices(ctx, policy, force_exact=True), [1, 2])


if __name__ == '__main__':
    unittest.main()
