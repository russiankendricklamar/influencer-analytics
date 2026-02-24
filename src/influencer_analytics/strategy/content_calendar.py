from dataclasses import dataclass
import random


@dataclass(frozen=True)
class CalendarSlot:
    day_of_week: str
    time: str
    content_type: str
    suggested_topic: str
    hashtag_set: tuple[str, ...]
    caption_hint: str


class ContentCalendarGenerator:
    def generate_weekly_calendar(
        self,
        optimal_times: dict,
        content_mix: dict,
        recommended_hashtags: tuple[str, ...],
        topics: list[str] | None = None,
    ) -> list[CalendarSlot]:
        if not optimal_times:
            return []

        default_topics = [
            "лайфстайл / повседневность",
            "модный образ / стиль",
            "закулисье / за кадром",
            "Q&A / общение с аудиторией",
            "трендовый звук / челлендж",
            "коллаборация / продукт",
            "личная история / мысли",
        ]
        topic_pool = topics or default_topics

        content_types = list(content_mix.keys()) if content_mix else ["image", "video", "carousel"]

        slots: list[CalendarSlot] = []

        for day_name, hours in optimal_times.items():
            if not hours:
                continue

            best_hour = hours[0] if isinstance(hours, list) else hours

            content_type = random.choice(content_types)  # noqa: S311

            topic = topic_pool[len(slots) % len(topic_pool)]

            n_tags = min(5, len(recommended_hashtags))
            hashtag_subset = tuple(recommended_hashtags[:n_tags])

            slot = CalendarSlot(
                day_of_week=day_name,
                time=f"{best_hour:02d}:00",
                content_type=content_type,
                suggested_topic=topic,
                hashtag_set=hashtag_subset,
                caption_hint=f"Создайте {content_type} на тему: {topic}",
            )
            slots.append(slot)

        return slots
