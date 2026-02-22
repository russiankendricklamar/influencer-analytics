from influencer_analytics.collectors.youtube import YouTubeCollector, _parse_iso8601_duration


def test_extract_video() -> None:
    item = {
        "id": "dQw4w9WgXcQ",
        "snippet": {
            "title": "Amazing AI Model Video #ai",
            "description": "Check out @brand for more #fashion #model",
            "publishedAt": "2024-06-15T14:30:00Z",
            "thumbnails": {
                "high": {"url": "https://example.com/thumb.jpg"},
            },
            "tags": ["ai", "model", "fashion"],
            "categoryId": "22",
            "defaultLanguage": "en",
        },
        "statistics": {
            "viewCount": "1000000",
            "likeCount": "50000",
            "commentCount": "3000",
        },
        "contentDetails": {
            "duration": "PT3M45S",
            "definition": "hd",
        },
    }

    post = YouTubeCollector._extract_video(item)

    assert post.platform_post_id == "dQw4w9WgXcQ"
    assert post.post_type == "video"
    assert post.like_count == 50000
    assert post.comment_count == 3000
    assert post.view_count == 1000000
    assert post.duration_seconds == 225
    assert "ai" in post.hashtags
    assert "brand" in post.mentions
    assert post.platform_metadata["title"] == "Amazing AI Model Video #ai"
    assert post.platform_metadata["tags"] == ["ai", "model", "fashion"]


def test_parse_iso8601_duration() -> None:
    assert _parse_iso8601_duration("PT3M45S") == 225
    assert _parse_iso8601_duration("PT1H2M3S") == 3723
    assert _parse_iso8601_duration("PT30S") == 30
    assert _parse_iso8601_duration("PT5M") == 300
    assert _parse_iso8601_duration("PT1H") == 3600
    assert _parse_iso8601_duration("PT0S") == 0
    assert _parse_iso8601_duration("invalid") == 0


def test_extract_video_missing_stats() -> None:
    item = {
        "id": "test123",
        "snippet": {
            "title": "Test",
            "description": "",
            "publishedAt": "2024-01-01T00:00:00Z",
            "thumbnails": {},
        },
        "statistics": {},
        "contentDetails": {
            "duration": "PT10S",
        },
    }

    post = YouTubeCollector._extract_video(item)

    assert post.like_count == 0
    assert post.comment_count == 0
    assert post.view_count == 0
    assert post.duration_seconds == 10
