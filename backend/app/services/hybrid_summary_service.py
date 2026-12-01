"""Run the exported English pipeline in the backend process."""
import logging
import os
from pathlib import Path
from threading import Lock

logger = logging.getLogger(__name__)
BUNDLE_DIR = Path(__file__).resolve().parents[2] / "models" / "HybriNews_AI_EN"


class ModelUnavailableError(RuntimeError):
    pass


class SummaryGenerationError(RuntimeError):
    pass


class ArticleTooLongError(ValueError):
    pass


class HybridSummaryService:
    def __init__(self):
        self._engine = None
        self._lock = Lock()

    def _load(self):
        if self._engine is not None:
            return
        if not (BUNDLE_DIR / "manifest.json").is_file():
            raise ModelUnavailableError("HybriNews bundle missing in models/HybriNews_AI_EN.")
        try:
            from app.services.english_summary_pipeline import EnglishSummaryPipeline

            device = os.getenv("HYBRINEWS_DEVICE", "auto")
            if device == "auto":
                from torch import cuda

                supports_bf16 = cuda.is_available() and cuda.is_bf16_supported(including_emulation=False)
                device = "cuda" if supports_bf16 else "cpu"
            self._engine = EnglishSummaryPipeline(
                bundle=BUNDLE_DIR, language="en", device=device,
                verify=True, gen_batch=1, chunk_size=1,
            )
        except Exception as exc:
            logger.exception("Cannot load HybriNews pipeline")
            raise ModelUnavailableError(
                "Cannot load HybriNews pipeline. Check logs, requirements-hybrid.txt "
                "and HYBRINEWS_DEVICE (auto, cuda or cpu)."
            ) from exc

    def summarize(self, content: str) -> dict:
        if not self._lock.acquire(blocking=False):
            raise ModelUnavailableError("Summary model is busy. Retry shortly.")
        try:
            self._load()
            try:
                result = self._engine.summarize(content)
            except ValueError as exc:
                raise ArticleTooLongError(str(exc)) from exc
            status = result["verification_status"]
            if status not in {"VERIFIED", "USABLE_WITH_CAUTION", "FALLBACK"}:
                raise SummaryGenerationError("Unknown pipeline verification status")
            summary = result["final_summary"]
            if not summary.strip():
                raise SummaryGenerationError("Pipeline returned an empty final summary")
            if status == "VERIFIED" and (
                not result["internal_gate_pass"]
                or not result["final_verification"]["passed"]
                or not result["final_quality"]["ok"]
            ):
                raise SummaryGenerationError("Pipeline returned an invalid final summary")
            notice = None
            if status in {"USABLE_WITH_CAUTION", "FALLBACK"}:
                notice = result["notice"]
                if (
                    not notice.strip()
                    or not result["display_eligible"] or not result["display_requires_notice"]
                ):
                    raise SummaryGenerationError("Pipeline returned a summary without valid display information")
            return {
                "summary": summary, "final_summary": summary, "language": "en",
                "verification_status": status, "model_version": result["model_version"],
                "notice": notice,
                "evidence": result["evidence"], "claims": result["claims"],
                "edits": result["edits"], "timing_s_per_article": result["timing_s_per_article"],
            }
        except (ModelUnavailableError, ArticleTooLongError, SummaryGenerationError):
            raise
        except Exception as exc:
            logger.exception("HybriNews inference failed")
            raise SummaryGenerationError("HybriNews inference failed") from exc
        finally:
            self._lock.release()


hybrid_summary_service = HybridSummaryService()
