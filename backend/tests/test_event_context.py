import re
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from models.HybriNews_AI_EN.ai_engine import lead_coverage
from models.HybriNews_AI_EN.ai_engine.lead_coverage import (
    complete_event_context, complete_victim_identity, recover_lead,
)


def words(text):
    return set(re.findall(r'[a-z]+', text.casefold()))


def dates(text):
    return SimpleNamespace(ents=[
        SimpleNamespace(label_='DATE', text=match[0], start_char=match.start(), end_char=match.end())
        for match in re.finditer(r'\b\d{1,2} November\b', text)
    ])


def parse(text):
    lemmas = {'attacked': 'attack', 'walking': 'walk', 'stayed': 'stay', 'killed': 'kill'}
    predicates = list(re.finditer(r'\b(attacked|walking|stayed|killed)\b', text))
    if not predicates:
        return []
    root = SimpleNamespace(dep_='ROOT', lemma_=lemmas[predicates[0][0]], idx=predicates[0].start())
    root.head = root
    verbs = [root] + [
        SimpleNamespace(dep_='conj', lemma_=lemmas[match[0]], idx=match.start(), head=root)
        for match in predicates[1:]
    ]
    tokens = list(verbs)
    for match in re.finditer(r'\bon(?= \d{1,2} November\b)', text):
        head = max((verb for verb in verbs if verb.idx < match.start()), key=lambda verb: verb.idx,
                   default=root)
        tokens.append(SimpleNamespace(dep_='prep', lemma_='on', text='on', lower_='on',
                                      idx=match.start(), head=head))
    return tokens


class EventContextTests(unittest.TestCase):
    def setUp(self):
        self.core = SimpleNamespace(
            fg_sentences=lambda text: re.split(r'(?<=[.!?])\s+', text),
            fg_recall=lambda sentence, lead: len(words(sentence) & words(lead)) / len(words(sentence)),
            fg_norm=lambda text: ' '.join(text.casefold().split()),
            fg_token_len=lambda text: len(text.split()),
            fg_parser=parse,
            ner=dates,
            redundant=lambda text: 0,
            FG_MAX_TOKENS=142,
        )
        self.lead = ('Elephants attacked a group of hikers who were walking near Bakingili '
                     'in Mount Cameroon national park.')
        self.context = ('The hikers were walking near the village of Bakingili '
                        'in Mount Cameroon national park.')
        self.source = self.context[:-1] + ' on 19 November, accompanied by local guides.'
        self.summary = f'{self.lead} {self.context}'

    def test_adds_date_to_the_matching_event_sentence_within_the_limit(self):
        expected = f'{self.lead} {self.context[:-1]} on 19 November.'
        revised, evidence = complete_event_context(
            self.core, [self.lead, self.source], self.lead, self.summary, self.core.fg_token_len(expected),
        )
        self.assertEqual(revised, expected)
        self.assertEqual(evidence, self.source)

    def test_same_place_does_not_make_an_aftermath_date_the_event_date(self):
        aftermath = ('The hikers were walking earlier and stayed near the village of Bakingili '
                     'in Mount Cameroon national park on 21 November.')
        revised, evidence = complete_event_context(
            self.core, [self.lead, aftermath, self.source], self.lead, self.summary, 142,
        )
        self.assertIn('on 19 November', revised)
        self.assertNotIn('21 November', revised)
        self.assertEqual(evidence, self.source)

    def test_does_not_attach_the_date_of_another_place(self):
        other_place = self.source.replace('Bakingili', 'Muyuka').replace('19 November', '17 November')
        self.assertIsNone(complete_event_context(self.core, [other_place], self.lead, self.summary, 142))

    def test_does_not_pick_one_of_two_conflicting_event_dates(self):
        disputed = self.source.replace('19 November', '17 November')
        self.assertIsNone(complete_event_context(self.core, [self.source, disputed], self.lead, self.summary, 142))

    def test_does_not_enrich_a_sentence_that_already_has_an_event_date(self):
        summary = f'{self.lead} {self.context[:-1]} on 19 November.'
        self.assertIsNone(complete_event_context(self.core, [self.source], self.lead, summary, 142))

    def test_does_not_exceed_the_token_limit_to_add_a_date(self):
        limit = self.core.fg_token_len(self.summary) + 2
        self.assertIsNone(complete_event_context(self.core, [self.source], self.lead, self.summary, limit))

    def test_preserves_attribution_for_the_restored_date(self):
        reported = self.source.rstrip('.') + ', according to media reports.'
        revised, evidence = complete_event_context(self.core, [reported], self.lead, self.summary, 142)
        self.assertIn('on 19 November, according to media reports.', revised)
        self.assertEqual(evidence, reported)

    def test_verifies_both_restorations_and_falls_back_to_a_verified_date(self):
        death = 'A Swiss tourist has been killed.'
        lead = f'{death} {self.lead}'
        before = f'{death} {self.summary}'
        dated = f'{death} {self.lead} {self.context[:-1]} on 19 November.'
        named = dated.replace(death, 'Swiss tourist Alain Throo died of his injuries.')
        name_evidence = 'Alain Throo was in the group. Throo later died of his injuries.'
        source = f'{lead} {self.source} {name_evidence}'
        context = [self.source, name_evidence]
        result = dict(final_summary=before, initial_raw_summary=before, publishable=True, edits=[])
        controller = Mock(p={'max_redundancy_growth': .01})
        controller.supported_text.return_value = before
        controller.contains.return_value = True
        strict = dict(publishable=True, final_verification={'passed': True}, quality={'ok': True},
                      within_budget=True)
        for approved_name in (True, False):
            with self.subTest(approved_name=approved_name):
                verify = Mock()
                verify.process.side_effect = [strict] if approved_name else [{'publishable': False}, strict]
                with patch.object(lead_coverage, 'complete_victim_identity',
                                  return_value=(named, name_evidence)) as restore_name:
                    revised = recover_lead(self.core, controller, verify, result, source, lead, 10, [],
                                           context_sentences=context)
                restore_name.assert_called_once_with(self.core, context, lead, dated,
                                                    self.core.fg_token_len(before) + 10)
                self.assertIs(revised['final_verification'], strict['final_verification'])
                self.assertEqual(revised['edits'][0]['evidence'], self.source)
                if approved_name:
                    self.assertEqual(revised['final_summary'], named)
                    self.assertEqual(revised['edits'][1]['evidence'], name_evidence)
                    self.assertEqual(verify.process.call_args_list, [call(named, source)])
                else:
                    self.assertEqual(revised['final_summary'], dated)
                    self.assertEqual(len(revised['edits']), 1)
                    self.assertEqual(verify.process.call_args_list, [call(named, source), call(dated, source)])


class VictimIdentityTests(unittest.TestCase):
    def test_ambiguous_surname_is_not_used_to_name_the_victim(self):
        lead = 'A Swiss tourist has been killed.'
        mention = 'Swiss tourist Alex Smith was injured.'
        other_mention = 'Swiss tourist Jamie Smith was with the group.'
        confirmation = 'Smith later died of his injuries.'

        def persons(text):
            entity = re.search(r'\b(?:(?:Alex|Jamie) )?Smith\b', text)
            ents = [] if entity is None else [
                SimpleNamespace(label_='PERSON', text=entity[0], start_char=entity.start())
            ]
            return SimpleNamespace(ents=ents)

        def parse_death(text):
            if text == lead:
                subject = SimpleNamespace(dep_='nsubjpass', text='tourist', idx=8, children=[])
                return [SimpleNamespace(dep_='ROOT', lemma_='kill', children=[subject])]
            if text == confirmation.rstrip('.'):
                subject = SimpleNamespace(dep_='nsubj', text='Smith', idx=0)
                return [SimpleNamespace(dep_='ROOT', lemma_='die', children=[subject])]
            return []

        core = SimpleNamespace(
            fg_sentences=lambda text: [text],
            fg_parser=parse_death,
            fg_literal_terms=words,
            fg_norm=str.casefold,
            fg_recall=lambda query, text: len(words(query) & words(text)) / len(words(query)),
            fg_source_usable=lambda text: True,
            fg_token_len=lambda text: len(text.split()),
            ner=persons,
        )
        self.assertEqual(complete_victim_identity(core, [mention, confirmation], lead, lead, 142),
                         ('Swiss tourist Alex Smith later died of his injuries.', f'{mention} {confirmation}'))
        self.assertIsNone(complete_victim_identity(core, [mention, other_mention, confirmation], lead, lead, 142))

        for statement, relation in [('A Swiss tourist killed a hiker.', 'nsubj'),
                                    ('A Swiss tourist has been killed on 19 November.', 'nsubjpass')]:
            with self.subTest(statement=statement):
                actor = SimpleNamespace(dep_=relation, text='tourist', idx=8, children=[])
                root = SimpleNamespace(dep_='ROOT', lemma_='kill', children=[actor])
                core.fg_parser = lambda text: [root] if text == statement else parse_death(text)
                self.assertIsNone(complete_victim_identity(core, [mention, confirmation], lead, statement, 142))


if __name__ == '__main__':
    unittest.main()
