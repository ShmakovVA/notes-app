# Telegram-напоминания по дате заметки — отчёт по задаче

Реализация фичи из тестового задания: пользователь получает Telegram-напоминание в момент
наступления даты заметки. Ветка: **`feat/telegram-reminders`**.

---

## 1. Что сделано

### Поток целиком

1. **Привязка Telegram (deep-link `/start`).** В Settings кнопка «Подключить Telegram» вызывает
   `POST /api/account/telegram/connect`, который генерирует одноразовый код и возвращает ссылку
   `https://t.me/<bot>?start=<код>`. Пользователь жмёт **Start** в Telegram.
2. **Тик (внешний планировщик).** Бэкенд намеренно остаётся HTTP-only и без фонового потока.
   Отдельный контейнер `scheduler` раз в минуту делает `POST /api/internal/tick`, защищённый
   секретом `INTERNAL_TOKEN` (заголовок `X-Internal-Token`). Каждый тик:
   - через `getUpdates` ловит сообщения `/start <код>`, находит пользователя по коду, привязывает
     `telegram_chat_id`, шлёт подтверждение (offset хранится в таблице `telegram_state` →
     обработка ровно один раз);
   - рассылает напоминания по «созревшим» заметкам.
3. **Созревание + идемпотентность.** Заметка «созрела», когда `note_date` достигла
   `REMINDER_HOUR` в `REMINDER_TZ`. После успешной отправки ставится `reminder_sent_at` —
   повторно не уйдёт. **Retries:** штамп ставится только при успехе, поэтому сбой сети/429/5xx
   просто повторяется на следующем тике и дубля нет. Перенос даты или повторное включение
   напоминания сбрасывают штамп (пере-вооружение).
4. **Управление в настройках.** Привязка/отвязка + мастер-тумблер «Присылать напоминания»
   (`users.notifications_enabled`). Гранулярность — чек-бокс «🔔 Напомнить в Telegram» на каждой
   заметке (`notes.remind`).

### Решения по архитектуре

- **Почему отдельный `scheduler`, а не поток в бэкенде.** `docs/architecture.md` явно фиксирует:
  бэкенд «exposes HTTP only — no background jobs» и единственный, кто ходит в БД. Внешний
  планировщик-«часы» сохраняет оба правила: вся логика и доступ к БД — в бэкенде, тик —
  request-driven, а не фоновый тред.
- **Токен бота опционален (требование DoD).** Без `TELEGRAM_BOT_TOKEN` весь Telegram-слой
  no-op: `make up` и `make seed` работают, фича просто неактивна.
- **Таймзоны (per-user).** `note_date` — это дата; «наступление» трактуем как `REMINDER_HOUR`
  в таймзоне **пользователя** (`users.timezone`, авто-детект из браузера в Settings; fallback —
  глобальный `REMINDER_TZ`, по умолчанию UTC). Считаем «сейчас» отдельно для каждого юзера
  через `zoneinfo` (добавлен `tzdata`). `REMINDER_HOUR` пока общий.

### Затронутые слои

| Слой | Файлы |
| --- | --- |
| Конфиг / env | [backend/app/config.py](backend/app/config.py), [backend/.env.example](backend/.env.example) |
| Модель + миграции | [backend/app/models.py](backend/app/models.py), [0003_telegram_reminders.py](backend/alembic/versions/0003_telegram_reminders.py), [0004_user_timezone.py](backend/alembic/versions/0004_user_timezone.py) |
| Внешняя интеграция | [backend/app/telegram.py](backend/app/telegram.py) (httpx, мокается в тестах) |
| Тик (линковка + рассылка) | [backend/app/routers/internal.py](backend/app/routers/internal.py) |
| Привязка/тумблер | [backend/app/routers/account.py](backend/app/routers/account.py) |
| Схемы / API | [backend/app/schemas.py](backend/app/schemas.py), [backend/app/routers/notes.py](backend/app/routers/notes.py), [backend/app/main.py](backend/app/main.py) |
| Seed | [backend/scripts/seed.py](backend/scripts/seed.py) (`remind=True` на датированных заметках) |
| Инфраструктура | [docker-compose.yml](docker-compose.yml) (сервис `scheduler`), [backend/requirements.txt](backend/requirements.txt) (`tzdata`) |
| Фронтенд | [frontend/src/api.js](frontend/src/api.js), [frontend/src/pages/Settings.jsx](frontend/src/pages/Settings.jsx), [frontend/src/components/NoteEditor.jsx](frontend/src/components/NoteEditor.jsx), [frontend/src/i18n.jsx](frontend/src/i18n.jsx), [frontend/src/styles.css](frontend/src/styles.css) |
| Тесты | [backend/tests/test_internal.py](backend/tests/test_internal.py), [backend/tests/test_telegram.py](backend/tests/test_telegram.py), дополнения в [test_account.py](backend/tests/test_account.py)/[test_notes.py](backend/tests/test_notes.py), [frontend/src/components/NoteEditor.test.jsx](frontend/src/components/NoteEditor.test.jsx) |
| Документация | [docs/architecture.md](docs/architecture.md), [docs/telegram-demo.md](docs/telegram-demo.md) |

### Новые/изменённые эндпоинты

| Метод | Путь | Назначение |
| --- | --- | --- |
| POST | `/api/account/telegram/connect` | Выдать deep-link `t.me/<bot>?start=<код>` |
| GET | `/api/account/telegram` | `{ linked, notifications_enabled }` |
| PATCH | `/api/account/telegram` | Переключить `notifications_enabled` |
| DELETE | `/api/account/telegram` | Отвязать Telegram |
| POST | `/api/internal/tick` | Только для планировщика (`X-Internal-Token`): линковка + рассылка |
| — | `note.remind` | Новое поле в `NoteIn`/`NoteOut` |

---

## 2. Definition of Done — статус

| # | Требование | Результат |
| --- | --- | --- |
| 1 | `make up && make seed` на чистой машине не сломан | ✅ миграции `0001→0004`, seed = 4 заметки; токен бота опционален |
| 2 | `make test` зелёный, backend coverage ≥ порога `pytest.ini` (80%) | ✅ backend **53 passed, 94.98%**; frontend **11 passed** |
| 3 | `make lint` зелёный | ✅ ruff check + format, eslint — чисто |
| 4 | Новый/изменённый endpoint → обновлён `backend/openapi.json` | ✅ перегенерирован, drift-тест проходит |
| 5 | Новая миграция с рабочим `downgrade()`; `make seed` после неё работает | ✅ down/up обратимы, seed после них работает |
| 6 | Каждая новая UI-строка есть в EN и RU | ✅ `settings.telegram*`, `editor.remind` в обоих |
| 7 | Новый env-var отражён в `.env.example` | ✅ `TELEGRAM_BOT_TOKEN`, `INTERNAL_TOKEN`, `REMINDER_TZ/HOUR` (username бота выводится из токена через `getMe`) |

Живой smoke против Postgres: тик → `403` без токена, `200 {"linked":0,"reminders_sent":0}` с
токеном; контейнер `scheduler` реально стучится (`POST /api/internal/tick 200 OK`).

---

## 3. Как запустить и проверить

Полный сценарий с реальным ботом — в [docs/telegram-demo.md](docs/telegram-demo.md). Кратко:

```bash
export TELEGRAM_BOT_TOKEN="..."        # от @BotFather, опционально (username выведется из токена)
export INTERNAL_TOKEN="dev-internal-token-change-me"
make up && make seed
# Settings → Connect Telegram → Start в боте → дождаться тика (или дёрнуть вручную):
curl -fsS -X POST -H "X-Internal-Token: $INTERNAL_TOKEN" \
  http://localhost:8000/api/internal/tick
make test && make lint
```

---

## 4. Чем делал

- **Инструмент / модель:** Claude Code (CLI-агент) на Claude Opus 4.8.
- **Почему именно это:** brownfield-репозиторий с устоявшимися правилами (слои, «routers
  владеют ORM», i18n EN/RU, drift-тест OpenAPI). Агент с полным доступом к файлам, тестам и
  Docker-стеку позволяет сперва изучить контекст и согласовать план, а затем держать инвариант
  «не сломать существующее», прогоняя `make test`/`make lint` на каждом шаге.

## 5. Что заметил в scaffold

- **Стейл-том БД с чужой схемой.** В `db_data` нашлась схема от *другой, ранней реализации этой
  же фичи* (`timezone`, `telegram_link_code`, `telegram_notifications_enabled` — их нет в
  git-дереве). Из-за коллизии revision-id `0003` `alembic upgrade head` на этом томе был бы
  no-op. На чистой машине проблемы нет; для честной проверки я пересоздал том. **Улучшил бы:**
  CI/quickstart на свежем томе, чтобы такие расхождения ловились.
- **`ruff` без верхней границы версии** (`ruff>=0.5`). Свежий образ ставит ruff 0.15, который
  иначе форматирует — пострадал уже существующий `tests/test_auth.py` (на чистой машине это был
  бы красный `make lint`). Поправил форматирование; **улучшил бы:** запинить версию ruff.
- **Тесты бэкенда на SQLite, прод — Postgres.** Удобно и быстро, но схему против Postgres тесты
  не валидируют (поэтому я добавил живой smoke тика против реального Postgres).

## 6. Что бы сделал следующим заходом (вне scope)

- Произвольное время напоминания на пользователя (сейчас `REMINDER_HOUR` общий, час дня один).
- Webhook вместо `getUpdates` long-poll (меньше задержка привязки, не нужен поллинг).
- Бэкофф/лимиты на отправку (Telegram 429) и метрики по тикам.
- Перевести `make test-backend` на Postgres (или прогон обоих) ради валидации реальной схемы.

## 7. Known caveats (что не доделал / не проверил)

- E2E с **реальным** ботом BotFather локально не гонял (нет токена в окружении) — проверял
  через моки в тестах и ручной `curl` тика; путь подтверждён, но «живое» сообщение не снято на
  видео.
- Таймзона теперь per-user (выставляется в Settings, авто-детект из браузера). Общим остаётся
  только `REMINDER_HOUR` (час дня) — для разных пользователей он одинаковый.
- Деструктивно: при проверке я выполнил `docker compose down -v` (см. п. 5) — потеряны только
  демо-данные, восстановлены `make seed`.
