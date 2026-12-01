import asyncio
import unittest
from datetime import date
from unittest.mock import Mock, patch

import httpx
import requests

from app.main import app
from app.services.rss_service import crawl_rss, extract_image_url


class RssTests(unittest.TestCase):
    @patch('app.services.rss_service.trafilatura.fetch_url', return_value=None)
    @patch('app.services.rss_service.requests.get')
    def test_date_filter(self, get, fetch):
        dates = ['Sun, 15 Nov 2026 16:59:59 GMT',
                 'Sun, 15 Nov 2026 17:00:00 GMT',
                 'Mon, 16 Nov 2026 16:59:59 GMT',
                 'Mon, 16 Nov 2026 17:00:00 GMT', None, 'invalid']
        items = ''.join(
            f'<item><title>Item {i}</title><link>https://example.com/{i}</link>'
            + (f'<pubDate>{value}</pubDate>' if value else '') + '</item>'
            for i, value in enumerate(dates))
        get.return_value = Mock(content=f'<rss version="2.0"><channel>{items}</channel></rss>'.encode())
        day = date(2026, 11, 16)
        result = crawl_rss('https://example.com/rss', 1, 2, published_date=day)
        self.assertEqual((result['total'], result['total_pages'], result['count']), (2, 2, 1))
        self.assertEqual(result['articles'][0]['title'], 'Item 2')
        self.assertFalse(result['has_next'])
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(crawl_rss('https://example.com/rss', published_date=day)['total'], 2)
        self.assertEqual(crawl_rss('https://example.com/rss', published_date=date(2026, 12, 1))['total'], 0)
        fetch.side_effect = RuntimeError('offline')
        result = crawl_rss('https://example.com/rss', published_date=day)
        self.assertEqual(result['articles'][0]['published_at'], '2026-11-15T17:00:00+00:00')

    def test_date_filter_api(self):
        async def check():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                archived = [{'url': 'https://example.com/archive', 'content': 'Archived text.'}]
                with (
                    patch('app.main.article_archive.list_published_articles', return_value=archived) as load,
                    patch('app.main.article_archive.save_articles') as save,
                    patch('app.main.crawl_rss', return_value={'articles': archived, 'total': 1}) as crawl,
                ):
                    response = await client.get('/api/articles/crawl?source=thanhnien&category=the-gioi&date=2026-11-16')
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()['articles'][0]['url'], archived[0]['url'])
                    load.assert_called_once_with('thanhnien', 'the-gioi', date(2026, 11, 16))
                    self.assertEqual(crawl.call_args.kwargs, {
                        'published_date': date(2026, 11, 16), 'archived_articles': archived,
                    })
                    save.assert_not_called()
                for query in ('date=invalid', 'date=2026-02-30'):
                    with patch('app.main.crawl_rss') as crawl:
                        self.assertEqual((await client.get('/api/articles/crawl?' + query)).status_code, 422)
                        crawl.assert_not_called()
        asyncio.run(check())

    def test_images(self):
        xml = '''<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>
        <item><link>https://example.com/bbc</link><media:thumbnail width="240" url="https://example.com/bbc.jpg"/></item>
        <item><link>https://example.com/guardian</link><media:content width="140" url="https://example.com/small.jpg"/><media:content width="700" url="https://example.com/large.jpg"/></item>
        </channel></rss>'''
        import feedparser
        entries = feedparser.parse(xml).entries
        self.assertEqual(extract_image_url(entries[0]), 'https://example.com/bbc.jpg')
        self.assertEqual(extract_image_url(entries[1]), 'https://example.com/large.jpg')
        self.assertEqual(extract_image_url({'link': 'https://example.com/article', 'summary': '<img src="/photo.jpg">'}), 'https://example.com/photo.jpg')
        self.assertIsNone(extract_image_url({'summary': '<img src="javascript:bad">'}))
        self.assertIsNone(extract_image_url({}))
        with patch('app.services.rss_service.requests.get', return_value=Mock(content=xml.encode())), patch('app.services.rss_service.trafilatura.fetch_url', side_effect=RuntimeError('offline')):
            result = crawl_rss('https://example.com/rss')
            self.assertEqual(result['articles'][0]['image_url'], 'https://example.com/bbc.jpg')

    @patch('app.services.rss_service.trafilatura.fetch_url', return_value=None)
    @patch('app.services.rss_service.requests.get')
    def test_date_filter_merges_archive_before_pagination(self, get, fetch):
        get.return_value = Mock(content=b'''<rss version="2.0"><channel>
        <item><link>https://example.com/current</link><pubDate>Mon, 16 Nov 2026 03:00:00 GMT</pubDate></item>
        </channel></rss>''')
        current = {'url': 'https://example.com/current', 'content': 'Previously crawled.'}
        historical = {'url': 'https://example.com/historical', 'content': 'Archived article.'}
        day = date(2026, 11, 16)
        result = crawl_rss('https://example.com/rss', 1, 2, day, [current, historical])
        self.assertEqual(result['total'], 2)
        self.assertEqual(result['articles'], [historical])
        self.assertFalse(result['has_next'])
        get.side_effect = requests.Timeout()
        result = crawl_rss('https://example.com/rss', published_date=day, archived_articles=[historical])
        self.assertEqual(result['articles'], [historical])
        fetch.assert_not_called()

    @patch("app.services.rss_service.trafilatura.fetch_url", return_value=None)
    @patch("app.services.rss_service.requests.get")
    def test_pagination(self, get, fetch):
        items = ''.join(f'<item><title>Item {i}</title><link>https://example.com/{i}</link></item>' for i in range(5))
        get.return_value = Mock(content=f'<rss version="2.0"><channel><title>Test</title>{items}</channel></rss>'.encode())
        result = crawl_rss('https://example.com/rss', limit=2, page=2)
        self.assertEqual((result['total'], result['total_pages'], result['count']), (5, 3, 2))
        self.assertEqual([a['title'] for a in result['articles']], ['Item 2', 'Item 3'])
        self.assertTrue(result['has_next'])
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(crawl_rss('https://example.com/rss', 2, 4)['articles'], [])
        fetch.side_effect = RuntimeError('Extraction failed')
        self.assertEqual(crawl_rss('https://example.com/rss', 2, 3)['count'], 1)
        get.return_value.content = b'<html>Not a feed</html>'
        with self.assertRaises(ValueError):
            crawl_rss('https://example.com/rss')

    def test_api(self):
        async def check():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                response = await client.get('/api/sources')
                self.assertEqual({s['id'] for s in response.json()['sources']},
                                 {'vnexpress', 'thanhnien', 'bbc', 'theguardian'})
                for source, category, url in (
                    ('bbc', 'news', 'https://feeds.bbci.co.uk/news/rss.xml'),
                    ('theguardian', 'world', 'https://www.theguardian.com/world/rss'),
                ):
                    details = await client.get('/api/sources/' + source)
                    self.assertEqual(details.status_code, 200)
                    self.assertEqual(details.json()['default_category'], category)
                    for suffix in ('', '&category=' + category):
                        with patch('app.main.crawl_rss', return_value={'articles': [{}], 'total': 1}) as crawl:
                            response = await client.get(f'/api/articles/crawl?source={source}&page=2&limit=3{suffix}')
                            self.assertEqual(response.status_code, 200)
                            crawl.assert_called_once_with(url, 3, 2)
                            self.assertEqual(response.json()['articles'][0]['source_id'], source)
                    response = await client.get(f'/api/articles/crawl?source={source}&category=thoi-su')
                    self.assertEqual(response.status_code, 422)
                for query in ('page=0', 'limit=0', 'limit=21', 'source=unknown', 'source=thanhnien&category=kinh-doanh'):
                    self.assertEqual((await client.get('/api/articles/crawl?' + query)).status_code, 422)
                with patch('app.main.crawl_rss', return_value={'articles': [], 'total': 0}) as crawl:
                    response = await client.get('/api/articles/crawl?source=thanhnien&category=the-gioi&page=2&limit=3')
                    self.assertEqual(response.status_code, 200)
                    crawl.assert_called_once_with('https://thanhnien.vn/rss/the-gioi.rss', 3, 2)
                for error, status in ((requests.Timeout(), 504), (requests.ConnectionError(), 502)):
                    with patch('app.main.crawl_rss', side_effect=error):
                        self.assertEqual((await client.get('/api/articles/crawl')).status_code, status)
        asyncio.run(check())


if __name__ == '__main__':
    unittest.main()
