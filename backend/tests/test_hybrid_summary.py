import asyncio
import unittest
from unittest.mock import Mock, patch

import httpx

from app.main import app
from app.services.hybrid_summary_service import (
    ArticleTooLongError, HybridSummaryService, ModelUnavailableError, SummaryGenerationError,
)
from app.services.vietnamese_summary_service import BUNDLE_DIR, VietnameseSummaryService


def result(status="VERIFIED"):
    verified = status == "VERIFIED"
    caution = status in {"USABLE_WITH_CAUTION", "FALLBACK"}
    return dict(verification_status=status, final_summary="Checked summary.",
                internal_gate_pass=verified, final_verification={"passed": verified},
                final_quality={"ok": True}, model_version="test-v1", evidence="Source.",
                claims=[], edits=[], timing_s_per_article={"total": 1.0},
                raw_summary="Unverified candidate", display_eligible=verified or caution,
                display_requires_notice=caution, notice="Manual review recommended." if caution else "")


class HybridSummaryTests(unittest.TestCase):
    def test_verified_caution_and_fallback(self):
        service = HybridSummaryService()
        service._engine = Mock()
        for status in ("VERIFIED", "USABLE_WITH_CAUTION", "FALLBACK"):
            service._engine.summarize.return_value = result(status)
            actual = service.summarize("Full article")
            self.assertEqual(actual["summary"], "Checked summary.")
            self.assertEqual(actual["verification_status"], status)
            self.assertEqual(actual["notice"], "Manual review recommended." if status != "VERIFIED" else None)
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
                    service._engine.summarize.return_value = result("FALLBACK")
                    response = await client.post("/api/articles/summarize", json={"content": "Article"})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["verification_status"], "FALLBACK")
                    self.assertEqual(response.json()["summary"], "Checked summary.")
                    for payload in (
                        {}, {"content": None}, {"content": "   "}, {"content": "x" * 60001},
                        {"content": "Article", "language": "fr"},
                        {"content": "Article", "max_new_tokens": 256},
                    ):
                        with self.subTest(payload_fields=list(payload)):
                            response = await client.post("/api/articles/summarize", json=payload)
                            self.assertEqual(response.status_code, 422)
                    self.assertEqual(service._engine.summarize.call_count, 3)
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
                        "/api/articles/saved/summary", params={"url": url}, json={"language": "fr"},
                    )
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(get_article.call_count, 2)
                    self.assertEqual(save.call_count, 2)
        asyncio.run(check())

    def test_archive_summary_requires_an_existing_article(self):
        async def check():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                with (
                    patch("app.main.article_archive.get_article", return_value=None),
                    patch("app.main.summarize_article") as generate,
                    patch("app.main.article_archive.save_summary") as save,
                ):
                    response = await client.post(
                        "/api/articles/saved/summary", params={"url": "https://example.com/unsaved"},
                        json={"language": "en"},
                    )
                    self.assertEqual(response.status_code, 404)
                    generate.assert_not_called()
                    save.assert_not_called()
        asyncio.run(check())

    def test_archive_summary_uses_the_model_configured_for_the_source(self):
        async def check():
            url = "https://example.com/article"
            content = "Full article."
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                for source, expected, requested in (
                    ("bbc", "en", "vi"),
                    ("theguardian", "en", "vi"),
                    ("vnexpress", "vi", "en"),
                    ("thanhnien", "vi", "en"),
                ):
                    with (
                        self.subTest(source=source),
                        patch("app.main.article_archive.get_article", return_value={
                            "source_id": source, "title": "Headline", "content": content,
                        }),
                        patch("app.main.hybrid_summary_service.summarize", return_value={
                            "language": "en", "summary": "English summary.",
                        }) as english,
                        patch("app.main.vietnamese_summary_service.summarize", return_value={
                            "summary": "Vietnamese summary.",
                        }) as vietnamese,
                        patch("app.main.article_archive.save_summary", return_value=True) as save,
                    ):
                        detail = await client.get("/api/articles/saved/article", params={"url": url})
                        self.assertEqual(detail.json()["summary_language"], expected)
                        response = await client.post(
                            "/api/articles/saved/summary", params={"url": url}, json={"language": requested},
                        )
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.json()["language"], expected)
                        chosen, unused = (english, vietnamese) if expected == "en" else (vietnamese, english)
                        chosen.assert_called_once_with(content)
                        unused.assert_not_called()
                        save.assert_called_once_with(url, content, expected, response.json())
        asyncio.run(check())

    def test_vietnamese_service_loads_the_abstractive_pipeline(self):
        service = VietnameseSummaryService()
        with (
            patch.dict("os.environ", {"HYBRINEWS_DEVICE": "cpu"}),
            patch("models.HybriNews_AI_VI.ai_engine_vi.abstractive.VietnameseAbstractivePipeline") as pipeline,
        ):
            service._load()
            service._load()

        pipeline.assert_called_once_with(
            bundle=BUNDLE_DIR, language="vi", device="cpu", verify=True, gen_batch=1, chunk_size=1,
        )
        self.assertIs(service._engine, pipeline.return_value)

    def test_vietnamese_summary_and_archive(self):
        async def check():
            service = VietnameseSummaryService()
            service._engine = Mock()
            source_supported = result("USABLE_WITH_CAUTION")
            source_supported.update(
                verification_status="SOURCE_SUPPORTED_PROXY",
                claims=[{"claim": "Tóm tắt do mô hình sinh.", "status": "SUPPORTED"}],
            )
            service._engine.summarize.return_value = source_supported
            content = "Nội dung bài báo."
            url = "https://example.com/article"
            article = {"title": "Tiêu đề", "content": content}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                with (
                    patch("app.main.vietnamese_summary_service", service),
                    patch("app.main.article_archive.get_article", return_value=article),
                    patch("app.main.article_archive.save_summary", return_value=True) as save,
                ):
                    for payload in (
                        {"language": "vn"}, {"language": "vi", "max_new_tokens": 256},
                    ):
                        response = await client.post("/api/articles/summarize", json={"content": content, **payload})
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.json()["language"], payload["language"])
                        self.assertEqual(response.json()["verification_status"], "USABLE_WITH_CAUTION")
                        self.assertEqual(response.json()["notice"], source_supported["notice"])
                        service._engine.summarize.assert_called_with(content)

                    response = await client.post(
                        "/api/articles/saved/summary", params={"url": url}, json={"language": "vn"},
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["language"], "vn")
                    save.assert_called_once_with(url, content, "vi", {**response.json(), "language": "vi"})

                    response = await client.post(
                        "/api/articles/summarize", json={"content": content, "language": "vn", "max_new_tokens": 142},
                    )
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(service._engine.summarize.call_count, 3)

                    for invalid_output in (
                        {"final_summary": ""},
                        {"notice": ""},
                        {"claims": []},
                    ):
                        with self.subTest(invalid_output=invalid_output):
                            service._engine.summarize.return_value = {**source_supported, **invalid_output}
                            response = await client.post(
                                "/api/articles/summarize", json={"content": content, "language": "vi"},
                            )
                            self.assertEqual(response.status_code, 500)
        asyncio.run(check())

    def test_vietnamese_review_returns_the_draft_and_its_checks(self):
        content = "TP.HCM dự kiến đưa tuyến metro vào khai thác từ tháng 9/2027."
        draft = "TP.HCM dự kiến khai thác tuyến metro trong tháng 9/2027."
        service = VietnameseSummaryService()
        service._engine = Mock()
        bundle_result = result("REVIEW_REQUIRED")
        bundle_result.update(
            final_summary=draft,
            notice="Cần kiểm tra lại bản tóm tắt theo bài gốc.",
            evidence=content,
            claims=[{"claim": draft, "status": "UNVERIFIED"}],
        )
        service._engine.summarize.return_value = bundle_result

        async def check():
            url = "https://example.com/metro"
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                with (
                    patch("app.main.vietnamese_summary_service", service),
                    patch("app.main.article_archive.get_article", return_value={"title": "Metro", "content": content}),
                    patch("app.main.article_archive.save_summary", return_value=True) as save,
                ):
                    response = await client.post("/api/articles/summarize", json={"content": content, "language": "vi"})
                    self.assertEqual(response.status_code, 200)
                    payload = response.json()
                    self.assertEqual(payload["verification_status"], "REVIEW_REQUIRED")
                    self.assertEqual(payload["summary"], draft)
                    self.assertEqual(payload["final_summary"], draft)
                    self.assertEqual(payload["evidence"], bundle_result["evidence"])
                    self.assertEqual(payload["claims"], bundle_result["claims"])
                    self.assertEqual(payload["notice"], bundle_result["notice"])
                    self.assertNotIn("raw_summary", payload)
                    self.assertNotIn("summary_for_review", payload)

                    response = await client.post(
                        "/api/articles/saved/summary", params={"url": url}, json={"language": "vn"},
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), {**payload, "language": "vn"})
                    save.assert_called_once_with(url, content, "vi", payload)

        asyncio.run(check())
