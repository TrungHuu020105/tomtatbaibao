"""Run the exported Vietnamese pipeline in the backend process."""

import logging
import os
from pathlib import Path
from threading import Lock

from app.services.hybrid_summary_service import (
    ArticleTooLongError, ModelUnavailableError, SummaryGenerationError,
)

logger = logging.getLogger(__name__)
BUNDLE_DIR = Path(__file__).resolve().parents[2] / "models" / "HybriNews_AI_VI"


class VietnameseSummaryService:
    def __init__(self):
        self._engine = None
        self._lock = Lock()

    def _load(self):
        if self._engine is not None:
            return
        if not (BUNDLE_DIR / "manifest.json").is_file():
            raise ModelUnavailableError("HybriNews bundle missing in models/HybriNews_AI_VI.")
        try:
            from models.HybriNews_AI_VI.ai_engine_vi.abstractive import VietnameseAbstractivePipeline

            device = os.getenv("HYBRINEWS_DEVICE", "auto")
            if device == "auto":
                from torch import cuda

                supports_bf16 = cuda.is_available() and cuda.is_bf16_supported(including_emulation=False)
                device = "cuda" if supports_bf16 else "cpu"
            self._engine = VietnameseAbstractivePipeline(
                bundle=BUNDLE_DIR, language="vi", device=device,
                verify=True, gen_batch=1, chunk_size=1,
            )
        except Exception as exc:
            logger.exception("Cannot load HybriNews_AI_VI")
            raise ModelUnavailableError("Cannot load HybriNews_AI_VI. Check the bundle and server logs.") from exc

    def summarize(self, content: str) -> dict:
        if not self._lock.acquire(blocking=False):
            raise ModelUnavailableError("Vietnamese summary model is busy. Retry shortly.")
        try:
            self._load()
            try:
                result = self._engine.summarize(content)
            except ValueError as exc:
                raise ArticleTooLongError(str(exc)) from exc

            status = result["verification_status"]
            if status not in {"SOURCE_SUPPORTED_PROXY", "REVIEW_REQUIRED"}:
                raise SummaryGenerationError("Unknown Vietnamese pipeline verification status")

            summary = result["final_summary"]
            notice = result["notice"]
            if not summary.strip() or not notice.strip() or not result["claims"]:
                raise SummaryGenerationError("Vietnamese pipeline returned an invalid final summary")
            if status == "SOURCE_SUPPORTED_PROXY":
                status = "USABLE_WITH_CAUTION"
            return {
                "summary": summary, "final_summary": summary, "notice": notice,
                "verification_status": status, "model_version": result["model_version"],
                "evidence": result["evidence"], "claims": result["claims"], "edits": result["edits"],
                "timing_s_per_article": result["timing_s_per_article"],
            }
        except (ModelUnavailableError, ArticleTooLongError, SummaryGenerationError):
            raise
        except Exception as exc:
            logger.exception("HybriNews_AI_VI inference failed")
            raise SummaryGenerationError("HybriNews_AI_VI inference failed") from exc
        finally:
            self._lock.release()


vietnamese_summary_service = VietnameseSummaryService()
