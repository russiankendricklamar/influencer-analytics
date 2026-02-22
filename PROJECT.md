# Influencer Analytics

ML-пайплайн для анализа аккаунтов AI-виртуальных инфлюенсеров в социальных сетях и генерации контент-стратегии.

## Стек технологий

| Категория | Технологии |
|-----------|-----------|
| Язык | Python 3.12+ |
| CLI | Click |
| База данных | PostgreSQL, SQLAlchemy 2.0 (ORM), Alembic (миграции) |
| ML | XGBoost, scikit-learn, Prophet |
| NLP | spaCy, NLTK (VADER), Transformers (RoBERTa, BART) |
| Vision | CLIP (`openai/clip-vit-base-patch32`), Pillow, KMeans |
| Дашборд | Streamlit, Plotly |
| Сбор данных | Instaloader, TikTokApi / yt-dlp, YouTube Data API v3 |
| Конфигурация | Pydantic Settings, python-dotenv |
| Логирование | structlog |
| Планировщик | APScheduler |

---

## Архитектура

```
┌─────────────────────────────────────────────────────────┐
│                      CLI (ia)                           │
│  collect │ analyze │ predict │ strategy │ full │ dashboard│
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│               PipelineOrchestrator                      │
│  Координирует все этапы пайплайна последовательно       │
└──┬──────────┬───────────┬────────────┬──────────────────┘
   │          │           │            │
   ▼          ▼           ▼            ▼
Collectors  Analyzers  Predictor   Strategy
   │          │           │            │
   └──────────┴───────────┴────────────┘
                    │
                    ▼
              PostgreSQL
                    │
                    ▼
              Dashboard
```

---

## Структура проекта

```
src/influencer_analytics/
├── main.py                         # CLI-точка входа (Click)
├── config.py                       # Настройки (Pydantic Settings, префикс IA_)
├── logging_config.py               # Конфигурация structlog
│
├── pipeline/
│   └── orchestrator.py             # Координатор всех этапов пайплайна
│
├── collectors/                     # Сбор данных с платформ
│   ├── base.py                     # Базовый класс + frozen-датаклассы
│   ├── instagram.py                # Instaloader
│   ├── tiktok.py                   # TikTokApi + yt-dlp fallback
│   ├── youtube.py                  # YouTube Data API v3
│   └── media_downloader.py         # Загрузчик медиафайлов
│
├── analyzers/                      # ML-анализ контента
│   ├── base.py                     # Базовый класс анализатора
│   ├── engagement/
│   │   ├── metrics.py              # Расчёт engagement rate
│   │   ├── feature_engineering.py  # Построение матрицы признаков
│   │   └── predictor.py            # XGBoost-предиктор вовлечённости
│   ├── nlp/
│   │   ├── sentiment.py            # VADER + RoBERTa гибридный анализ тональности
│   │   ├── caption_analyzer.py     # spaCy NLP + zero-shot классификация тем
│   │   ├── hashtag_analyzer.py     # Частотный и корреляционный анализ хештегов
│   │   └── emoji_analyzer.py       # Подсчёт и классификация эмодзи
│   ├── temporal/
│   │   ├── posting_patterns.py     # Тепловая карта публикаций, оптимальное время
│   │   └── trend_detector.py       # Prophet + fallback-детектор трендов
│   └── vision/
│       ├── color_analyzer.py       # KMeans-доминантные цвета
│       ├── composition.py          # Анализ композиции (ориентация, соотношение сторон)
│       ├── image_embeddings.py     # CLIP-эмбеддинги изображений
│       └── style_classifier.py     # Zero-shot классификация визуального стиля
│
├── db/                             # Работа с базой данных
│   ├── engine.py                   # SQLAlchemy engine + session factory (singleton)
│   ├── models.py                   # ORM-модели (6 таблиц)
│   └── repositories/
│       ├── account_repo.py         # CRUD для аккаунтов (upsert)
│       ├── post_repo.py            # CRUD для постов (upsert, DataFrame)
│       └── analysis_repo.py        # CRUD для результатов анализа
│
├── strategy/                       # Генерация рекомендаций
│   ├── generator.py                # StrategyGenerator → ContentStrategy
│   ├── comparator.py               # Сравнение аккаунтов + gap-анализ
│   └── content_calendar.py         # Генератор контент-календаря на неделю
│
├── scheduler/
│   └── jobs.py                     # APScheduler cron-задачи
│
└── dashboard/                      # Streamlit-дашборд
    ├── app.py                      # Роутер (6 страниц)
    └── pages/
        ├── overview.py             # Обзор: ваш аккаунт + таблица конкурентов
        ├── my_performance.py       # Gap-анализ vs конкуренты
        ├── engagement.py           # Scatter/box графики вовлечённости
        ├── content.py              # Тональность, категории, визуальные стили
        ├── temporal.py             # Тепловая карта частоты публикаций
        └── strategy_page.py        # Рекомендации + контент-календарь
```

---

## Команды CLI

Точка входа: `ia` (определена в `pyproject.toml` → `influencer_analytics.main:cli`).

| Команда | Описание |
|---------|----------|
| `ia collect [-p platform] [-n max_posts]` | Сбор данных с одной или всех платформ |
| `ia analyze` | NLP-анализ необработанных постов (до 500 за раз) |
| `ia predict` | Обучение XGBoost-модели предсказания вовлечённости |
| `ia strategy [-p platform]` | Генерация контент-стратегии (вывод в stdout) |
| `ia full [-p platforms]` | Полный пайплайн: collect → analyze → predict → strategy |
| `ia add-account -p platform -u username [--type own/competitor]` | Добавить аккаунт для отслеживания |
| `ia dashboard` | Запуск Streamlit-дашборда |
| `ia scheduler` | Запуск фонового планировщика задач |

---

## Поток данных

### Этап 1: Сбор данных (`ia collect`)

```
Instagram / TikTok / YouTube
        │
        ▼
  CollectedAccount (frozen dataclass)  ──→  accounts (upsert)
  CollectedPost    (frozen dataclass)  ──→  posts    (upsert)
        │
        └── engagement_rate = (likes + comments + shares) / followers
```

Для каждой платформы перебирается список целевых аккаунтов (AI-инфлюенсеры: Lil Miquela, Noonoouri, Aitana Lopez, Imma, Rozy и др.). Данные вставляются через PostgreSQL `ON CONFLICT DO UPDATE` — повторный запуск безопасен.

**Защита от rate-limit:**
- Instagram: 12 постов/аккаунт, 15 сек задержка/пост, 120 сек между аккаунтами, circuit-breaker при 429
- TikTok: fallback на yt-dlp при недоступности TikTokApi
- YouTube: пагинация + batch-запросы по 50 видео

### Этап 2: NLP-анализ (`ia analyze`)

Для каждого необработанного поста (до 500 за запуск):

| Анализатор | Вход | Выход |
|------------|------|-------|
| `SentimentAnalyzer` | caption | `sentiment_score` (-1..1), `sentiment_label` |
| `EmojiAnalyzer` | caption | `emoji_count` |
| `CaptionAnalyzer` | caption | `question_count`, `cta_detected`, `topics` |

Результаты сохраняются в таблицу `post_analyses`.

**Подход к тональности:** гибрид VADER + RoBERTa. Если трансформер доступен — усредняются оценки обоих моделей, иначе — только VADER.

**Классификация тем:** zero-shot через `facebook/bart-large-mnli` по 15 категориям (fashion, fitness, travel, lifestyle, beauty, tech и др.).

### Этап 3: Предсказание вовлечённости (`ia predict`)

```
posts + post_analyses + accounts
        │
        ▼  JOIN
  Feature Matrix (15 признаков)
        │
        ▼
  XGBoost + TimeSeriesSplit CV
        │
        ▼
  models/engagement_model.joblib
```

**Признаки:**
`caption_length`, `hashtag_count`, `mention_count`, `emoji_count`, `question_count`, `cta_present`, `sentiment_score`, `hour_of_day`, `day_of_week`, `is_weekend`, `post_type` (one-hot), `has_video`, `duration_seconds`, `follower_count_log`, `platform` (one-hot).

### Этап 4: Генерация стратегии (`ia strategy`)

```
posts DataFrame + analyses DataFrame
        │
        ▼  Merge
  Анализ: время публикаций, типы контента, подписи, хештеги
        │
        ├── PostingPatternAnalyzer  → оптимальное время
        ├── HashtagAnalyzer         → топ-20 хештегов
        └── Статистический анализ   → рекомендации
        │
        ▼
  ContentStrategy (frozen dataclass)
        ├── recommendations[]       — рекомендации с уверенностью (0..1)
        ├── optimal_posting_times   — лучшее время по дням
        ├── recommended_hashtags    — топ-20 хештегов
        ├── content_mix             — соотношение типов контента
        ├── caption_guidelines      — рекомендации по подписям
        ├── visual_guidelines       — рекомендации по визуалу
        └── benchmark_metrics       — avg/median/p75/p90 engagement rate
```

---

## База данных

6 таблиц, управляемых через Alembic-миграции:

### `accounts`
Отслеживаемые аккаунты в соцсетях.
- `platform` (instagram / tiktok / youtube) + `username` — уникальная пара
- `account_type`: `own` (свой аккаунт) или `competitor`
- `follower_count`, `post_count`, `bio`, `platform_metadata` (JSONB)

### `posts`
Отдельные публикации.
- Привязка к `accounts` через `account_id`
- `post_type`: image / video / carousel / reel
- Метрики: `like_count`, `comment_count`, `share_count`, `view_count`, `save_count`
- `engagement_rate` — вычисляемый показатель вовлечённости
- `caption`, `hashtags` (ARRAY), `mentions` (ARRAY)

### `post_analyses`
Результаты NLP/vision-анализа (1:1 с `posts`).
- `sentiment_score`, `sentiment_label`
- `topics` (JSONB), `emoji_count`, `question_count`, `cta_detected`
- `dominant_colors` (JSONB), `visual_style`, `image_embedding` (binary)

### `engagement_snapshots`
Временные ряды метрик вовлечённости для отслеживания роста.

### `strategy_reports`
Сохранённые стратегии с `report_data` (JSONB).

### `collection_runs`
Аудит-лог каждого запуска сбора данных (статус, кол-во постов, ошибки).

---

## Дашборд

Streamlit-приложение с 6 страницами:

| Страница | Что показывает |
|----------|---------------|
| **Overview** | Метрики вашего аккаунта; таблица конкурентов по платформе |
| **My Performance** | Gap-анализ: ваш аккаунт vs среднее конкурентов (% разницы по 4 метрикам) |
| **Engagement** | Scatter-график вовлечённости во времени; box-plot по типам контента; топ-10 постов |
| **Content Analysis** | Pie-chart тональности; bar-chart категорий контента; bar-chart визуальных стилей |
| **Posting Patterns** | Тепловая карта частоты публикаций (час × день); частота постов/неделю; оптимальное время |
| **Strategy** | Карточки рекомендаций с % уверенности; контент-микс; топ-20 хештегов; недельный календарь |

---

## Планировщик

APScheduler с 3 cron-задачами:

| Задача | Расписание | Действие |
|--------|-----------|----------|
| `collection_job` | Каждые 6 часов | Полный сбор данных |
| `analysis_job` | 01:30, 07:30, 13:30, 19:30 | NLP-анализ новых постов |
| `prediction_job` | Ежедневно в 03:00 | Переобучение модели |

---

## Отслеживаемые аккаунты

Захардкожены в `PipelineOrchestrator.TARGET_ACCOUNTS`:

| Платформа | Аккаунты |
|-----------|---------|
| YouTube | magazineluiza, lilmiquela |
| TikTok | lilmiquela, noonoouri, fit_aitana, _luna.rayne_ |
| Instagram | magazineluiza, lilmiquela, fit_aitana, imma.gram, rozy.gram, noonoouri, _luna.rayne_ |

---

## Конфигурация

Все настройки через переменные окружения с префиксом `IA_` (или файл `.env`):

| Переменная | По умолчанию | Описание |
|------------|-------------|----------|
| `IA_DB_HOST` | localhost | Хост PostgreSQL |
| `IA_DB_PORT` | 5432 | Порт PostgreSQL |
| `IA_DB_NAME` | influencer_analytics | Имя базы данных |
| `IA_DB_USER` | postgres | Пользователь БД |
| `IA_DB_PASSWORD` | — | Пароль БД |
| `IA_YOUTUBE_API_KEY` | — | Ключ YouTube Data API v3 |
| `IA_IG_USERNAME` | — | Логин Instagram (опционально) |
| `IA_IG_PASSWORD` | — | Пароль Instagram (опционально) |
| `IA_MAX_POSTS_PER_COLLECTION` | 30 | Макс. постов за сбор (общий) |
| `IA_IG_MAX_POSTS` | 12 | Макс. постов Instagram |
| `IA_CLIP_MODEL_NAME` | openai/clip-vit-base-patch32 | CLIP-модель |
| `IA_SPACY_MODEL` | en_core_web_sm | spaCy-модель |

---

## Принципы проектирования

1. **Иммутабельность** — все DTO и результаты анализа используют `frozen=True` датаклассы
2. **Upsert-идемпотентность** — повторный сбор данных безопасен (`ON CONFLICT DO UPDATE`)
3. **Многоуровневые fallback'ы** — TikTokApi → yt-dlp; VADER → VADER+RoBERTa; Prophet → простое сравнение
4. **Rate-limit защита** — задержки, circuit-breaker, exponential backoff
5. **Ленивый импорт** — тяжёлые зависимости импортируются только при вызове команды
6. **Repository Pattern** — вся работа с БД через репозитории с upsert-семантикой
7. **Singleton engine** — один connection pool на всё приложение

---

## Быстрый старт

```bash
# 1. Установить зависимости
poetry install
poetry run python -m spacy download en_core_web_sm

# 2. Настроить окружение
cp .env.example .env
# отредактировать .env — указать пароль БД и API-ключи

# 3. Создать базу и применить миграции
createdb influencer_analytics
poetry run alembic upgrade head

# 4. Добавить свой аккаунт
poetry run ia add-account -p instagram -u my_username --type own

# 5. Запустить полный пайплайн
poetry run ia full

# 6. Открыть дашборд
poetry run ia dashboard
```
