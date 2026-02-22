from influencer_analytics.collectors.tiktok import TikTokCollector


def test_extract_tiktok_post() -> None:
    video_data = {
        "id": "7123456789",
        "desc": "Dancing with #ai #model @friend",
        "createTime": "1700000000",
        "stats": {
            "diggCount": 50000,
            "commentCount": 1200,
            "shareCount": 3000,
            "playCount": 500000,
            "collectCount": 800,
        },
        "video": {
            "downloadAddr": "https://example.com/video.mp4",
            "duration": 15,
        },
        "music": {
            "title": "Cool Song",
            "authorName": "Artist",
        },
        "effectStickers": [{"id": "effect1"}],
    }

    post = TikTokCollector._extract_tiktok_post(video_data)

    assert post.platform_post_id == "7123456789"
    assert post.post_type == "video"
    assert post.hashtags == ("ai", "model")
    assert post.mentions == ("friend",)
    assert post.like_count == 50000
    assert post.comment_count == 1200
    assert post.share_count == 3000
    assert post.view_count == 500000
    assert post.save_count == 800
    assert post.duration_seconds == 15
    assert post.platform_metadata["music_title"] == "Cool Song"


def test_extract_tiktok_post_empty_description() -> None:
    video_data = {
        "id": "999",
        "desc": "",
        "createTime": "1700000000",
        "stats": {},
        "video": {},
        "music": {},
        "effectStickers": [],
    }

    post = TikTokCollector._extract_tiktok_post(video_data)

    assert post.caption == ""
    assert post.hashtags == ()
    assert post.mentions == ()
    assert post.like_count == 0
