from datetime import timedelta, timezone
from enum import Enum


VIETNAM_TIMEZONE = timezone(timedelta(hours=7))


class NewsSource(str, Enum):
    vnexpress = "vnexpress"
    thanhnien = "thanhnien"
    bbc = "bbc"
    theguardian = "theguardian"


COMMON_CATEGORIES = {
    "thoi-su": "Thời sự",
    "the-gioi": "Thế giới",
    "doi-song": "Đời sống",
    "suc-khoe": "Sức khỏe",
    "giao-duc": "Giáo dục",
    "du-lich": "Du lịch",
}

SOURCES = {
    NewsSource.bbc: {
        "name": "BBC News",
        "summary_language": "en",
        "categories": {"news": "News"},
        "default_category": "news",
        "rss_urls": {"news": "https://feeds.bbci.co.uk/news/rss.xml"},
    },
    NewsSource.theguardian: {
        "name": "The Guardian",
        "summary_language": "en",
        "categories": {"world": "World"},
        "default_category": "world",
        "rss_urls": {"world": "https://www.theguardian.com/world/rss"},
    },
    NewsSource.vnexpress: {
        "name": "VnExpress",
        "summary_language": "vi",
        "base_url": "https://vnexpress.net/rss/",
        "categories": {
            "tin-moi-nhat": "Tin mới nhất", "tin-noi-bat": "Tin nổi bật", **COMMON_CATEGORIES,
            "kinh-doanh": "Kinh doanh", "giai-tri": "Giải trí",
            "the-thao": "Thể thao", "phap-luat": "Pháp luật",
            "khoa-hoc-cong-nghe": "Khoa học công nghệ",
        },
        "default_category": "tin-moi-nhat",
    },
    NewsSource.thanhnien: {
        "name": "Thanh Niên",
        "summary_language": "vi",
        "base_url": "https://thanhnien.vn/rss/",
        "categories": {
            "home": "Trang chủ", **COMMON_CATEGORIES,
            "kinh-te": "Kinh tế", "chinh-tri": "Chính trị",
            "gioi-tre": "Giới trẻ", "van-hoa": "Văn hóa",
            "thoi-su/phap-luat": "Pháp luật",
        },
        "default_category": "home",
    },
}
