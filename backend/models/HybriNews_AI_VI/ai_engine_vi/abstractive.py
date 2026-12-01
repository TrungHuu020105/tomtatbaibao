"""Generate and verify abstractive Vietnamese summaries for the API."""

import re
from time import perf_counter

import torch

from . import core
from .pipeline import _LOCK, HybriNewsPipeline


DISCOURSE_OPENING = re.compile(r"^(?:tuy nhiên|trong khi đó|ngoài ra|đồng thời|bên cạnh đó),\s+", re.I)
REPORTING_VERB = re.compile(r"\b(?:cho biết|cho hay|thông báo|công bố|tuyên bố|xác nhận|ghi nhận)\b", re.I)


def _clean_summary(text):
    return re.sub(r"\s+([.!?…])(?=\s|$)", r"\1", core.clean(text))


def _focused_input(row):
    """Give the decoder a shorter view of the opening facts on its second pass."""
    sentences = []
    ids = row["ids"]
    for sentence in row["sentences"]:
        candidate = core.vit_ids(" ".join([*sentences, sentence]))
        if len(candidate) > core.BUDGET // 2:
            break
        sentences.append(sentence)
        ids = candidate
    return ids


def _passage_inputs(row, paragraphs, coverage, summary=""):
    """Give ViT5 separate views of salient parts of a longer article."""
    missing = {
        frame["index"]: frame for frame in sorted(coverage, key=lambda frame: frame["weight"])
        if not frame.get("covered")
    }
    reported_numbers, _ = core.numeric_date(summary)
    lead = row["sentences"][0]
    lead_needs_context = core.related(lead, summary) < 0.55
    groups = [core.sentence_list(paragraph) for paragraph in paragraphs]
    if [sentence for group in groups for sentence in group] != row["sentences"]:
        groups = [row["sentences"]]
    passages = []
    offset = 0
    for group in groups:
        start = offset
        sentences = []
        ids = []
        for index, sentence in enumerate(group, offset):
            combined = core.vit_ids(" ".join([*sentences, sentence]))
            if sentences and len(combined) > core.BUDGET // 3:
                passages.append((range(start, index), ids, " ".join(sentences)))
                start = index
                sentences = []
                combined = core.vit_ids(sentence)
            sentences.append(sentence)
            ids = combined
        offset += len(group)
        if sentences:
            passages.append((range(start, offset), ids, " ".join(sentences)))

    visited = set()

    def priority(passage):
        indices, _, source = passage
        relevance = max(row["relevance"][index] for index in indices)
        frames = [missing[index] for index in indices if index in missing]
        new_topic = any(frame.get("cluster", frame["index"]) not in visited for frame in frames)
        uncovered = max((frame["weight"] for frame in frames), default=0)
        numbers, _ = core.numeric_date(source)
        new_numbers = bool(numbers - reported_numbers)
        repeated_numbers = bool(reported_numbers and numbers and not new_numbers)
        lead_support = 0.0
        if lead_needs_context and not selected and 0 not in indices and new_numbers and _reported_prefix(source):
            overlap = core.related(lead, source)
            if overlap >= 0.35:
                lead_support = overlap
        return lead_support, new_topic, bool(frames), not repeated_numbers, relevance + 0.25 * uncovered

    passages = [passage for passage in passages if passage[1] != row["ids"] and len(passage[1]) <= core.BUDGET]
    selected = []
    while passages and len(selected) < 3:
        passage = max(passages, key=priority)
        passages.remove(passage)
        indices, ids, source = passage
        visited.update(missing[index].get("cluster", index) for index in indices if index in missing)
        selected.append((ids, source))

    # Coverage frames can omit an important quantitative report near the lead.
    reports = [
        passage for passage in passages
        if 0 not in passage[0] and REPORTING_VERB.search(row["sentences"][passage[0].start])
        and core.numeric_date(passage[2])[0] - reported_numbers
    ]
    if reports:
        _, ids, source = max(reports, key=priority)
        selected.append((ids, source))
    return selected


def _grounded_numbers(text, source):
    numbers, dates = core.numeric_date(text)
    source_numbers, source_dates = core.numeric_date(source)
    return numbers <= source_numbers and dates <= source_dates


def _reported_prefix(source):
    """Keep the source's attribution and starting fact when decoding a report."""
    lead = core.sentence_list(source)[0]
    verb = REPORTING_VERB.search(lead)
    if not verb or verb.start() == 0 or verb.start() > 90:
        return ""
    dates = list(core.DATE_RE.finditer(lead))
    number = next((
        match for match in core.NUM_RE.finditer(lead, verb.end())
        if not any(match.start() < date.end() and date.start() < match.end() for date in dates)
    ), None)
    if not number or len(core.words(lead[verb.end():number.start()])) > 10:
        return ""
    tail = list(re.finditer(r"\S+", lead[number.end():]))
    if len(tail) < 7:
        return ""
    return lead[:number.end() + tail[2].end()]


@torch.inference_mode()
def _regenerate(ids, source_sentences, prefix=""):
    banned = []
    for sentence in source_sentences:
        tokens = core.vit.encode(sentence, add_special_tokens=False, verbose=False)
        if 1 < len(tokens) <= core.OUTPUT_BUDGET:
            banned.append(tokens)

    settings = dict(
        core.GEN_KW,
        num_beams=6,
        num_return_sequences=core.AEV["candidates"],
        length_penalty=1.15,
        min_new_tokens=max(1, min(40, len(ids) // 6)),
    )
    if banned:
        settings["bad_words_ids"] = banned
    batch = core.vit.pad({"input_ids": [ids]}, padding=True, return_tensors="pt")
    prefix_ids = core.vit.encode(prefix, add_special_tokens=False, verbose=False) if prefix else []
    if 0 < len(prefix_ids) <= core.OUTPUT_BUDGET // 3:
        settings["decoder_input_ids"] = torch.tensor(
            [[core.generator.config.decoder_start_token_id, *prefix_ids]], device=core.DEVICE,
        )
        settings["max_new_tokens"] -= len(prefix_ids)
        settings["min_new_tokens"] = max(8, settings["min_new_tokens"] - len(prefix_ids))
    with torch.autocast("cuda", dtype=torch.bfloat16, enabled=core.BF16):
        decoded = core.generator.generate(**batch.to(core.DEVICE), **settings)
    return core.vit.batch_decode(decoded.cpu(), skip_special_tokens=True, clean_up_tokenization_spaces=False)


def _retains_claims(accepted, supported):
    exact = {core.norm(claim).rstrip(".!?…") for claim in supported}
    for claim in accepted:
        if core.norm(claim).rstrip(".!?…") in exact:
            continue
        if not any(
            (not REPORTING_VERB.search(claim) or REPORTING_VERB.search(candidate))
            and not core.soft_missing(claim, candidate)
            and not core.role_conflict(claim, candidate)
            and core.ent(candidate, claim)
            for candidate in supported
        ):
            return False
    return True


def _compare_candidates(texts, context, source_sentences, seen, best, accepted=()):
    for text in texts:
        text = _clean_summary(text)
        sentences = [tuple(core.words(sentence)) for sentence in core.sentence_list(text)]
        if not sentences or not all(sentences) or any(sentence in source_sentences for sentence in sentences):
            continue
        if not all(_grounded_numbers(claim, text) for claim in accepted):
            continue
        normalized = core.norm(text)
        if normalized in seen:
            continue
        seen.add(normalized)
        assessment = context.assess(text)
        if (
            not assessment["quality"]["ok"] or assessment["quality"]["tokens"] > core.OUTPUT_BUDGET
            or not assessment["checks"] or assessment["contradicted"]
        ):
            continue
        if accepted and (not assessment["gate"] or not _retains_claims(accepted, assessment["supported"])):
            continue
        supported = [claim for claim in assessment["checks"] if claim["status"] == "SUPPORTED"]
        attributed = sum(bool(REPORTING_VERB.search(claim["claim"])) for claim in supported)
        supported_confidence = min((claim["best"]["entailment"] for claim in supported), default=0.0)
        score = (
            assessment["gate"], assessment["coverage_proxy"], len(assessment["supported"]),
            -assessment["unsupported"], attributed, supported_confidence,
        )
        if best is None or score > best[0]:
            best = (score, assessment)
    return best


def _expanded_candidates(texts, best, context, source_sentences, source):
    """Keep complete, locally grounded sentences from the regional generations."""
    base = best[1]["text"] if best and best[1]["gate"] else ""
    if base and not core.END.search(base):
        base += "."
    sentences = dict.fromkeys(sentence for text in texts for sentence in core.sentence_list(_clean_summary(text)))
    expanded = []
    for sentence in sentences:
        if tuple(core.words(sentence)) in source_sentences:
            continue
        sentence = DISCOURSE_OPENING.sub("", sentence)
        sentence = sentence[:1].upper() + sentence[1:]
        title = core.TITLE_NAME.match(sentence[:1].lower() + sentence[1:])
        if (
            not core.END.search(sentence) or tuple(core.words(sentence)) in source_sentences
            or (core.WEAK_OPEN.search(sentence) and not title)
            or not _grounded_numbers(sentence, source)
        ):
            continue
        combined = f"{base} {sentence}" if base else sentence
        if len(core.vit_ids(combined)) > core.OUTPUT_BUDGET + 1:
            continue
        claims = core.atomic(sentence)
        if not claims or any(context.check(claim)["status"] != "SUPPORTED" for claim in claims):
            continue
        if base and core.ent(base, sentence) and not core.soft_missing(sentence, base):
            continue
        expanded.append(combined)
    return expanded


class VietnameseAbstractivePipeline(HybriNewsPipeline):
    def summarize(self, article_text):
        if not isinstance(article_text, str) or len(article_text) > 100000:
            raise ValueError("Empty article or article exceeds the Vietnamese model input limit")
        content = core.clean(article_text)
        if not content or len(core.split_spans(content)) > 1000:
            raise ValueError("Empty article or article exceeds the Vietnamese model input limit")

        article = {"record_id": "0", "document_text": content, "source_hash": core.text_hash(content)}
        paragraphs = [core.clean(part) for part in re.split(r"\r?\n[^\S\r\n]*\r?\n", article_text) if part.strip()]
        with _LOCK:
            core.clear_article_cache()
            try:
                return self._generate_and_verify(article, paragraphs)
            finally:
                core.clear_article_cache()

    def _generate_and_verify(self, article, paragraphs):
        core.sync()
        start = perf_counter()
        [row] = core.prepare_rows([article])
        source_sentences = {tuple(core.words(sentence)) for sentence in row["sentences"]}
        core.sync()
        extracted = perf_counter()

        texts = core.generate([row["ids"]], alt=True)[0]
        core.sync()
        generated = perf_counter()
        generation_time = generated - extracted
        context = core.AEVContext(row)
        seen = set()
        best = _compare_candidates(texts, context, source_sentences, seen, None)

        target_tokens = min(96, len(row["ids"]) // 4)
        assessment = best[1] if best else None
        if (
            not assessment
            or not assessment["gate"]
            or assessment["quality"]["tokens"] < target_tokens
            or any(not frame["covered"] for frame in assessment["coverage"])
        ):
            passages = []
            if len(row["ids"]) >= core.OUTPUT_BUDGET * 2:
                passages = _passage_inputs(
                    row, paragraphs, assessment["coverage"] if assessment else context.targets,
                    assessment["text"] if assessment and assessment["gate"] else "",
                )
            for ids, source in [*passages, (_focused_input(row), None)]:
                if source is None and passages and best:
                    break
                core.sync()
                retry_started = perf_counter()
                prefix = _reported_prefix(source) if source else ""
                texts = _regenerate(ids, row["sentences"], prefix) if prefix else _regenerate(ids, row["sentences"])
                core.sync()
                generation_time += perf_counter() - retry_started
                expanded = []
                if source:
                    expanded = _expanded_candidates(texts, best, context, source_sentences, source)
                    texts = [text for text in texts if _grounded_numbers(text, source)]
                accepted = best[1]["supported"] if best and best[1]["gate"] and core.NLI_SANITY else ()
                best = _compare_candidates([*expanded, *texts], context, source_sentences, seen, best, accepted)
                if best and best[1]["gate"] and best[1]["quality"]["tokens"] >= target_tokens:
                    if not any(frame.get("kind") == "core" and not frame["covered"] for frame in best[1]["coverage"]):
                        break

        if best is None:
            raise RuntimeError("No non-verbatim Vietnamese summary passed the basic output and contradiction checks")

        _, assessment = best
        supported = core.NLI_SANITY and assessment["gate"]
        if not supported:
            notice = "Bản tóm tắt do AI sinh và còn nhận định cần kiểm tra lại với bài gốc."
            status = "REVIEW_REQUIRED"
        elif any(not frame["covered"] for frame in assessment["coverage"]):
            notice = "Các nhận định trong bản tóm tắt được hỗ trợ bởi bài gốc. Bản tóm tắt có thể còn thiếu ý quan trọng."
            status = "SOURCE_SUPPORTED_PROXY"
        else:
            notice = "Các nhận định trong bản tóm tắt đã được đối chiếu tự động với bài gốc."
            status = "SOURCE_SUPPORTED_PROXY"

        indices = sorted({index for claim in assessment["checks"] for index in claim["best"]["indices"]})
        evidence = " ".join(row["sentences"][index] for index in indices) if indices else row["evidence"]
        core.sync()
        finished = perf_counter()
        return {
            "final_summary": assessment["text"],
            "verification_status": status,
            "notice": notice,
            "evidence": evidence,
            "claims": assessment["checks"],
            "edits": [],
            "model_version": self.cfg["model_version"],
            "timing_s_per_article": {
                "extract": extracted - start,
                "generate": generation_time,
                "verify": finished - extracted - generation_time,
                "total": finished - start,
            },
        }
