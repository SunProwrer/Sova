# ER-диаграмма PostgreSQL

```mermaid
erDiagram
    USERS ||--o{ QUIZZES : owns
    USERS ||--o{ GAME_SESSIONS : hosts
    QUIZZES ||--o{ QUESTIONS : contains
    QUESTIONS ||--o{ ANSWER_OPTIONS : contains
    QUIZZES ||--o{ GAME_SESSIONS : launches
    GAME_SESSIONS ||--o{ PARTICIPANTS : contains
    GAME_SESSIONS ||--o{ PARTICIPANT_ANSWERS : records
    PARTICIPANTS ||--o{ PARTICIPANT_ANSWERS : submits
    ACCESS_TYPES ||--o{ QUIZZES : access
    ACCESS_TYPES ||--o{ GAME_SESSIONS : access
    QUIZ_STATUSES ||--o{ QUIZZES : status
    SESSION_STATUSES ||--o{ GAME_SESSIONS : status
    ANSWER_TYPES ||--o{ QUESTIONS : type
```

Справочники вместо ENUM: `access_types`, `quiz_statuses`, `session_statuses`, `answer_types`. Статусы игры: lobby, running, paused, finished, cancelled. Роли не требуют справочника: ведущий хранится в users, гость — в participants; JWT различает их типом `kind`.

В `game_sessions.snapshot` хранится неизменяемая JSON-копия названия, времени и вопросов с вариантами на момент запуска. `participant_answers.question_index` и `selected` ссылаются на позиции в этом снимке, а не на редактируемые вопросы. Уникальность пары `(participant_id, question_index)` запрещает двойное начисление очков. `room_code` уникален для активных сессий, по завершении очищается; `original_code` сохраняется для отчёта. Удаление викторины логическое (deleted), история остаётся.

Физическая схема: `backend/migrations/versions/0001_schema.sql`; миграция Alembic: `0001_initial.py`. Отметки времени хранятся как Unix seconds (UTC). Вопросы и варианты нормализованы для редактирования, снимок намеренно денормализован для истории.
