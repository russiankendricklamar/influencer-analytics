# Influencer Analytics

ML-пайплайн для анализа аккаунтов AI-виртуальных инфлюенсеров (Lil Miquela, Noonoouri, Aitana Lopez и др.) в Instagram, TikTok и YouTube. Собирает данные, анализирует контент через NLP/CV, предсказывает вовлечённость и генерирует контент-стратегию.

## Возможности

- **Сбор данных** — автоматический скрейпинг Instagram, TikTok, YouTube
- **NLP-анализ** — тональность (VADER + RoBERTa), классификация тем, анализ хештегов и эмодзи
- **Computer Vision** — CLIP-эмбеддинги, классификация визуального стиля, анализ цветовой палитры
- **Предсказание вовлечённости** — XGBoost-модель на 15 признаках с кросс-валидацией
- **Генерация стратегии** — оптимальное время публикаций, контент-микс, рекомендации по хештегам
- **Дашборд** — Streamlit-интерфейс с 6 интерактивными страницами
- **Планировщик** — автоматический сбор и анализ по расписанию

## Требования

- Python 3.12+
- PostgreSQL 14+
- ~4 GB свободной RAM (для ML-моделей)

## Установка

### 1. Клонировать репозиторий

```bash
git clone https://github.com/russiankendricklamar/influencer-analytics.git
cd influencer-analytics
```

### 2. Установить Poetry

```bash
pip install poetry
```

### 3. Установить зависимости

```bash
poetry install
```

### 4. Скачать NLP-модель

```bash
poetry run python -m spacy download en_core_web_sm
```

### 5. Настроить PostgreSQL

Создать базу данных:

```bash
createdb influencer_analytics
```

### 6. Настроить переменные окружения

```bash
cp .env.example .env
```

Открыть `.env` и заполнить:

```env
# Обязательно
IA_DB_PASSWORD=ваш_пароль_postgres

# Для YouTube (получить на https://console.cloud.google.com/)
IA_YOUTUBE_API_KEY=ваш_ключ

# Для Instagram (опционально — для обхода rate-limit)
IA_IG_USERNAME=
IA_IG_PASSWORD=
```

### 7. Применить миграции

```bash
poetry run alembic upgrade head
```

## Использование

### Добавить свой аккаунт для отслеживания

```bash
poetry run ia add-account -p instagram -u ваш_username --type own
```

### Запустить полный пайплайн

```bash
poetry run ia full
```

Это последовательно выполнит: сбор данных → NLP-анализ → обучение модели → генерация стратегии.

### Отдельные команды

```bash
# Сбор данных (все платформы или конкретная)
poetry run ia collect
poetry run ia collect -p instagram

# NLP-анализ необработанных постов
poetry run ia analyze

# Обучение модели предсказания вовлечённости
poetry run ia predict

# Генерация стратегии
poetry run ia strategy
poetry run ia strategy -p tiktok
```

### Запустить дашборд

```bash
poetry run ia dashboard
```

Откроется Streamlit-интерфейс на `http://localhost:8501`.

### Запустить фоновый планировщик

```bash
poetry run ia scheduler
```

Расписание: сбор данных каждые 6 часов, анализ 4 раза в день, переобучение модели ежедневно в 3:00.

## Тесты

```bash
# Все тесты
poetry run pytest

# С покрытием
poetry run pytest --cov=influencer_analytics --cov-report=term-missing

# Только unit-тесты
poetry run pytest tests/unit/
```

## Линтинг и типы

```bash
# Линтер
poetry run ruff check src/ tests/

# Автоисправление
poetry run ruff check --fix src/ tests/

# Форматирование
poetry run ruff format src/ tests/

# Проверка типов
poetry run mypy src/
```

## Структура проекта

Подробное описание архитектуры, потока данных и всех компонентов — в [PROJECT.md](PROJECT.md).

## Лицензия

MIT
