"""Recover a source-backed summary when the English bundle blocks its draft."""

from time import perf_counter

from models.HybriNews_AI_EN.ai_engine import HybriNewsPipeline, core
from models.HybriNews_AI_EN.ai_engine.factguard_v3_adaptive import MinimalFactGuard
from models.HybriNews_AI_EN.ai_engine.lead_coverage import covers_lead, select_lead_index, summary_edit


def supported_claims(claims):
    for claim in claims:
        if claim["status"] == "supported":
            yield claim
        elif claim.get("basis") == "atomic_insufficient_evidence":
            for atom in claim.get("atomic_claims", ()):
                if atom["status"] == "supported":
                    sentence = atom["claim"]
                    sentence = sentence[:1].upper() + sentence[1:]
                    if not sentence.endswith((".", "!", "?")):
                        sentence += "."
                    yield {**atom, "claim": sentence}


def assemble_summary(claims):
    kept = []
    seen = set()
    text = ""
    for claim in claims:
        sentence = claim["claim"]
        normalized = core.fg_norm(sentence)
        if normalized in seen or core.FG_ORPHAN.search(sentence):
            continue
        trial = f"{text} {sentence}".strip()
        if (
            core.fg_token_len(trial) <= core.FG_MAX_TOKENS
            and core.fg_sentences(trial) == [record["claim"] for record in kept] + [sentence]
            and core.fg_quality(trial)["ok"]
        ):
            text = trial
            kept.append(claim)
            seen.add(normalized)
    return text, kept


def excerpt_claim(text, reason="exact_source_sentence"):
    return dict(claim=text, premise=text, status="supported", reason=reason)


def source_excerpt(source, lead_policy):
    sentences = core.fg_sentences(source)
    lead = select_lead_index(core, sentences, lead_policy) if lead_policy else None
    if lead is None:
        lead = next((index for index, sentence in enumerate(sentences) if (
            core.fg_token_len(sentence) <= core.FG_MAX_TOKENS and core.fg_source_usable(sentence)
        )), None)
    if lead is not None:
        excerpt = [sentences[lead]]
        for sentence in sentences[lead + 1:lead + 3]:
            trial = " ".join([*excerpt, sentence])
            if core.fg_token_len(trial) > core.FG_MAX_TOKENS or not core.fg_quality(trial)["ok"]:
                break
            excerpt.append(sentence)
        return excerpt, "exact_source_sentence"

    # A headline or a single overlong sentence may have no usable lead.
    # Use source offsets to preserve spelling and punctuation in the excerpt.
    offsets = core.tok(source, add_special_tokens=False, truncation=True,
                       max_length=core.FG_MAX_TOKENS, return_offsets_mapping=True)["offset_mapping"]
    end = max((stop for _, stop in offsets if stop), default=len(source))
    text = source[:end].rstrip()
    if end < len(source) and not (source[end - 1].isspace() or source[end].isspace()):
        words = text.rsplit(maxsplit=1)
        if len(words) == 2:
            text = words[0]
    while text and core.fg_token_len(text) > core.FG_MAX_TOKENS:
        text = text[:-1].rstrip()
    return [text], "exact_source_excerpt"


class EnglishSummaryPipeline(HybriNewsPipeline):
    def summarize(self, article_text):
        with self.lock:
            result = super().summarize(article_text)
            if result["verification_status"] == "VERIFIED":
                return result
            if result["display_eligible"] and all(claim["status"] == "supported" for claim in result["claims"]):
                return result
            source = article_text["document_text"] if isinstance(article_text, dict) else article_text
            return self._recover_summary(core.clean(source), result)

    def _recover_summary(self, source, result):
        started = perf_counter()
        summary, claims = assemble_summary(supported_claims(result["claims"]))
        if not summary:
            summary, claims = assemble_summary(supported_claims(result["raw_verification"]["claims"]))

        action = "keep_supported_claims"
        notice = "The included claims are supported by the supplied article."
        status = "USABLE_WITH_CAUTION"
        if not summary:
            excerpts, reason = source_excerpt(source, self.cfg.get("lead_coverage"))
            excerpt = " ".join(excerpts)
            if reason == "exact_source_sentence":
                summary, claims = self._regenerate_summary(source, excerpt)
            if summary:
                action = "regenerate_from_source_excerpt"
                notice = "This summary was regenerated from an excerpt and checked against the supplied article."
            else:
                summary = excerpt
                claims = [excerpt_claim(text, reason) for text in excerpts]
                action = "use_source_excerpt"
                notice = "This summary uses excerpts from the supplied article."
                status = "FALLBACK"

        edits = [*result["edits"], summary_edit(action, result["candidate_summary"], summary, self._evidence(claims))]
        if status != "FALLBACK":
            lead = self._missing_lead(source, summary)
            if lead:
                revised, revised_claims = assemble_summary([excerpt_claim(lead), *claims])
                if revised_claims and revised_claims[0]["claim"] == lead:
                    edits.append(summary_edit("restore_uncovered_lead", summary, revised, lead))
                    summary, claims = revised, revised_claims
                    notice = "The main point was restored from the supplied article."

        low_risk = {risk["claim"] for risk in result.get("unresolved_risks", ()) if risk["risk"] == "low"}
        tentative = [claim for claim in result["claims"] if (
            claim["status"] == "unverified" and claim["claim"] in low_risk
            and claim.get("basis") == "insufficient_evidence" and claim.get("premise") and not claim.get("missing")
        )]
        if tentative:
            revised, revised_claims = assemble_summary([*claims, *tentative])
            if revised_claims[:len(claims)] == claims and len(revised_claims) > len(claims):
                edits.append(summary_edit("keep_claims_for_review", summary, revised, self._evidence(revised_claims)))
                summary, claims = revised, revised_claims
                notice = "Some included claims have relevant evidence and still need review."
                status = "USABLE_WITH_CAUTION"

        elapsed = perf_counter() - started
        timing = result["timing_s_per_article"]
        return dict(
            final_summary=summary, verification_status=status, model_version=result["model_version"],
            notice=notice, display_eligible=True, display_requires_notice=True,
            evidence=self._evidence(claims), claims=claims, edits=edits,
            timing_s_per_article={**timing, "recover": elapsed, "total": timing["total"] + elapsed},
        )

    @staticmethod
    def _evidence(claims):
        return "\n\n".join(dict.fromkeys(claim["premise"] for claim in claims))

    def _missing_lead(self, source, summary):
        policy = self.cfg.get("lead_coverage")
        if not policy:
            return None
        sentences = core.fg_sentences(source)
        index = select_lead_index(core, sentences, policy)
        if index is None:
            return None
        lead = sentences[index]
        guard = MinimalFactGuard(core, self.verifier, self.cfg["factguard"])
        if not covers_lead(core, lambda target, text: guard.retention([target], text) == 1.0, lead, summary):
            return lead
        return None

    def _regenerate_summary(self, source, excerpt):
        guard = MinimalFactGuard(core, self.verifier, self.cfg["factguard"])
        context = core.fg_context(source)
        candidates = core.regenerate(core.encode(excerpt), "generation", self.model, self.cfg["feedback"])
        best = "", []
        for candidate in candidates:
            check = guard.verify(candidate, context)
            summary, claims = assemble_summary(supported_claims(check["claims"]))
            if summary and check["passed"] and summary == candidate:
                return summary, claims
            if len(claims) > len(best[1]):
                best = summary, claims
        return best
