import asyncio
import unittest
from unittest.mock import Mock, patch

import httpx

from app.main import app
from app.services.hybrid_summary_service import (
    ArticleTooLongError, HybridSummaryService, ModelUnavailableError, SummaryGenerationError,
)


def result(status="VERIFIED"):
    verified = status == "VERIFIED"
    caution = status == "USABLE_WITH_CAUTION"
    return dict(verification_status=status, final_summary="Checked summary.",
                internal_gate_pass=verified, final_verification={"passed": verified},
                final_quality={"ok": True}, model_version="test-v1", evidence="Source.",
                claims=[], edits=[], timing_s_per_article={"total": 1.0},
                raw_summary="Unverified candidate", display_eligible=verified or caution,
                display_requires_notice=caution, notice="Manual review recommended." if caution else "")


class HybridSummaryTests(unittest.TestCase):
    def test_verified_caution_and_review(self):
        service = HybridSummaryService()
        service._engine = Mock()
        for status in ("VERIFIED", "USABLE_WITH_CAUTION", "REVIEW_REQUIRED"):
            service._engine.summarize.return_value = result(status)
            actual = service.summarize("Full article")
            self.assertEqual(actual["summary"], "" if status == "REVIEW_REQUIRED" else "Checked summary.")
            self.assertEqual(actual["verification_status"], status)
            self.assertEqual(actual["notice"], "Manual review recommended." if status == "USABLE_WITH_CAUTION" else None)
            self.assertNotIn("raw_summary", actual)
        self.assertEqual(service._engine.summarize.call_count, 3)

    def test_gate_failure_busy_and_error_unlock(self):
        service = HybridSummaryService()
        service._engine = Mock()
        bad = result()
        bad["internal_gate_pass"] = False
        service._engine.summarize.return_value = bad
        with self.assertRaises(SummaryGenerationError):
            service.summarize("article")
        bad = result("USABLE_WITH_CAUTION")
        bad["notice"] = ""
        service._engine.summarize.return_value = bad
        with self.assertRaises(SummaryGenerationError):
            service.summarize("article")
        service._engine.summarize.side_effect = ValueError("More than 1000 sentences")
        with self.assertRaises(ArticleTooLongError):
            service.summarize("article")
        self.assertTrue(service._lock.acquire(blocking=False))
        try:
            with self.assertRaises(ModelUnavailableError):
                service.summarize("article")
        finally:
            service._lock.release()

    def test_missing_bundle(self):
        with patch("app.services.hybrid_summary_service.Path.is_file", return_value=False):
            with self.assertRaises(ModelUnavailableError):
                HybridSummaryService().summarize("article")

    def test_english_api_routing_and_errors(self):
        async def check():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                service = HybridSummaryService()
                service._engine = Mock()
                service._engine.summarize.return_value = result()
                with patch("app.main.hybrid_summary_service", service):
                    response = await client.post("/api/articles/summarize", json={
                        "content": " Article ",
                    })
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["final_summary"], "Checked summary.")
                    self.assertEqual(response.json()["language"], "en")
                    self.assertNotIn("notice", response.json())
                    service._engine.summarize.assert_called_once_with("Article")
                    service._engine.summarize.return_value = result("USABLE_WITH_CAUTION")
                    response = await client.post("/api/articles/summarize", json={
                        "content": "Article", "language": "en", "max_new_tokens": 142,
                    })
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["verification_status"], "USABLE_WITH_CAUTION")
                    self.assertEqual(response.json()["notice"], "Manual review recommended.")
                    for payload in (
                        {}, {"content": None}, {"content": "   "}, {"content": "x" * 60001},
                        {"content": "Article", "language": "vi"},
                        {"content": "Article", "max_new_tokens": 256},
                    ):
                        with self.subTest(payload_fields=list(payload)):
                            response = await client.post("/api/articles/summarize", json=payload)
                            self.assertEqual(response.status_code, 422)
                    self.assertEqual(service._engine.summarize.call_count, 2)
                for error, status in ((ModelUnavailableError("missing"), 503), (ArticleTooLongError("long"), 422), (SummaryGenerationError("failed"), 500)):
                    with patch("app.main.hybrid_summary_service.summarize", side_effect=error):
                        response = await client.post("/api/articles/summarize", json={"content": "Article", "language": "en"})
                        self.assertEqual(response.status_code, status)
        asyncio.run(check())

    def test_saved_english_summary(self):
        async def check():
            url = "https://example.com/article"
            article = {"title": "Headline", "content": " Full article. "}
            service = HybridSummaryService()
            service._engine = Mock()
            service._engine.summarize.return_value = result()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                with (
                    patch("app.main.hybrid_summary_service", service),
                    patch("app.main.article_archive.get_article", return_value=article) as get_article,
                    patch("app.main.article_archive.save_summary", return_value=True) as save,
                ):
                    for body in ({}, {"json": {"language": "en"}}):
                        response = await client.post("/api/articles/saved/summary", params={"url": url}, **body)
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.json()["language"], "en")
                        service._engine.summarize.assert_called_with("Full article.")
                        save.assert_called_with(url, article["content"], "en", response.json())
                    response = await client.post(
                        "/api/articles/saved/summary", params={"url": url}, json={"language": "vi"},
                    )
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(get_article.call_count, 2)
                    self.assertEqual(save.call_count, 2)
        asyncio.run(check())
