# Формат цепочки (Chain Spec)

Читай, когда человек просит собрать триггерную цепочку с нуля или заполнить сегмент в готовом каркасе. Порядок
«проверка → превью → „да“ → создание», новые названия и неизвестный результат описаны в SKILL.md, раздел «Сборка с нуля».

Содержание:

1. [Что цепочка умеет](#что-цепочка-умеет)
2. [Что спросить у человека](#что-спросить-у-человека)
3. [Порядок сборки](#порядок-сборки)
4. [Корень и ссылки](#корень-и-ссылки)
5. [Шаги](#шаги)
6. [Шаг «сообщение»](#шаг-сообщение)
7. [Сегмент](#сегмент)
8. [Правила схемы](#правила-схемы)
9. [Примеры](#примеры)
10. [Ошибки](#ошибки)

## Что цепочка умеет

Умеет: начаться по событию, странице, уходу с сайта или по расписанию; отправить несколько сообщений с паузами; ждать
событие; ветвиться по сегменту; делить людей на группы для теста; записывать свойства, события, теги; запускать лид-бота.

Не умеет: начаться от бота, ждать даты из свойства (поле `wait_until_property` у паузы сервер не принимает), идти
по двум веткам сразу, возвращаться к прошлому шагу. Пауза — до 90 дней.

Сначала посмотри готовые каркасы: `list_chain_skeletons()`. Подходит — возьми его, порядок в
[templates.md](templates.md). Одно сообщение без паузы и ожидания — не цепочка, а [message-spec.md](message-spec.md).

## Что спросить у человека

Только то, чего нет в просьбе, одним сообщением:

1. С чего начинается: событие или расписание. Кого не брать.
2. Какие сообщения, каналы и паузы.
3. Какое событие — цель. Достиг цели — дальше не пишем.
4. Может ли человек пройти цепочку повторно.

Цель не назвали — предложи событие из справочника. Не нашлось — собери без неё и скажи об этом в превью.

## Порядок сборки

1. `get_trigger_chain_capabilities(app_id, sections=["events", "properties"], entity_query="регистр")` — точные названия
   и id. Другие разделы: `steps`, `user_tags`, `lead_bots`, `message_senders`, `email_domains`, `integrations`,
   `templates`.
2. Письмо с оформлением собери заранее через `preview_email`, JS-поп-ап — через `preview_js_popup`
   ([templates.md](templates.md)), в шаг передай номер сборки.
3. `validate_trigger_chain_spec(app_id, chain_spec)` — исправь ошибки.
4. `preview_trigger_chain_spec(app_id, chain_spec)`. Проверь, что `valid` = `true`. Полные тексты сообщений превью не
   возвращает: покажи их человеку сам, вместе со схемой, паузами, сегментами и `warnings`. Код, webhook и внешние адреса
   в сообщениях — целиком (SKILL.md, правило 8).
5. После «да» — `create_trigger_chain_draft(app_id, idempotency_key, chain_spec, confirmation_fingerprint,
   confirmed=true)`.
6. Готово, когда `status` = `completed`. Прочитай `get_trigger_chain(app_id, cq_chain_id)` и дай ссылку `canvas_url`.

## Корень и ссылки

| Поле | Значение |
|---|---|
| `version` | `1` |
| `name` | Название в панели, 1–255 символов |
| `entry` | Ключ первого шага |
| `steps` | Объект «ключ шага → шаг», от 2 до 200 шагов. Ключ — латиница, цифры, `_`, `-`, начинается с буквы, до 64 символов |

Событие, свойство, тег, бот, отправитель — это объект **ровно с одним** полем: `{"id": "…"}`, `{"system_name": "…"}`
или `{"display_name": "…"}`. Строкой их не пиши. Надёжнее `id`.

## Шаги

У каждого шага есть `kind`. `next` — ключ следующего шага, `on_failure` — куда идти, если условие не выполнено.

| `kind` | Поля | Что делает |
|---|---|---|
| `trigger` | `triggers`, `next`, `repeat_delay_seconds`, `audience` | Старт по событию или странице |
| `scheduled_trigger` | `schedule`, `audience` (обязательна), `max_users`, `timezone`, `next` | Старт по расписанию |
| `message` | см. [ниже](#шаг-сообщение), `next` | Отправляет сообщение |
| `delay` | `seconds`, `next` | Пауза, от 1 до 7776000 (90 дней) |
| `reaction` | `event`, `timeout_seconds`, `next`, `on_failure` | Ждёт событие. Произошло — `next`, время вышло — `on_failure` |
| `filter` | `filters`, `next`, `on_failure` | Входит в [сегмент](#сегмент) — `next`, нет — `on_failure` |
| `jinja_filter` | `template` до 500 символов, `next`, `on_failure` | Шаблон, который возвращает `True` или `False` |
| `action` | `actions`, `next` | Записывает данные |
| `split` | `branches`: `[{"next": "a", "share": 0.5}, …]` | Делит людей на 2–5 групп, доли в сумме 1 |
| `condition` | `conditions`: `[{"kind": "telegram_subscription", "chat_id", "integration_id"}]`, `match`, `next`, `on_failure` | Подписан ли на канал Telegram |
| `chat_bot` | `bot`, `next`, `on_failure` | Запускает лид-бота |
| `exit` | `result`: `success` или `dropped_off` | Конец: цель достигнута или нет |

**`triggers`** — список, достаточно одного:

- `{"kind": "event", "event": {"id": "<id события>"}}`;
- `{"kind": "url", "url": "/pricing", "comparison": "contains"}` — `comparison`: `eq` (по умолчанию), `contains`, `neq`,
  `not_contains`;
- `{"kind": "sdk_page", "page": "Cart", "comparison": "eq"}` — экран мобильного приложения;
- `{"kind": "leave_site_attempt"}`.

`repeat_delay_seconds` — через сколько секунд человек может войти снова. Не указано — проходит один раз. Ставь от 300.
От 30 до 299 подходит не каждому проекту: создание может закончиться отказом. Меньше 30 — ошибка.

**`schedule`**: `{"kind": "once", "date": "2030-03-15", "time": "10:00"}`, `{"kind": "daily", "time"}`,
`{"kind": "weekly", "time", "days_of_week": [0, 3]}` (0 — понедельник, 6 — воскресенье),
`{"kind": "monthly", "time", "days_of_month": [1, 15]}` (до 7 чисел). `max_users` — не больше скольких людей за запуск,
по умолчанию 10000. `timezone` — по умолчанию `Europe/Moscow`, уточни у человека.

**`actions`** в шаге `action`:

- `{"kind": "set_property", "property": {"system_name": "…"}, "value": "…", "allow_new": false}`;
- `{"kind": "create_event", "event": {"system_name": "…"}, "allow_new": false}`;
- `{"kind": "add_tag", "tag": {"system_name": "…"}, "allow_new": false}`;
- `{"kind": "amocrm_notification", "integration": {"id": "…"}, "comment": "…", "tags": []}`.

`allow_new: true` — только когда человек подтвердил название нового свойства, события или тега. Новое указывай через
`system_name`.

## Шаг «сообщение»

Основная форма — `content`, то же содержание, что в [message-spec.md](message-spec.md#содержание-по-типам), и
`variables` для подстановок. Условий отправки у шага нет: их задают старт и фильтры.

```json
{
  "kind": "message",
  "content": {"kind": "chat", "body": "{name}, всё получилось?", "reply_type": "text"},
  "variables": {"name": {"source": "property", "name": "$name", "fallback": "Здравствуйте"}},
  "next": "done"
}
```

Каждую подстановку из текста объяви в `variables`, имя — латиницей.

Без `content` есть три случая:

| Что | Поля шага |
|---|---|
| HTML-письмо из `preview_email` | `"channel": "email"`, `email_build_id`, `sender`, `email_domain` |
| JS-поп-ап из `preview_js_popup` | `"channel": "js"`, `popup_build_id` |
| Письмо, которое пишет AI | `"channel": "email"`, `subject`, `ai`: `{"integration": {"id"}, "goal"}`; `goal` — задача письма, 100–5000 символов |

Вместе с `content` эти поля не работают.

## Сегмент

Поля `audience` у старта и `filters` у шага `filter`. **Формат не такой, как аудитория сообщения.**

```json
{
  "type": "and",
  "filters": [
    {"property_name": "$email", "type": "known"},
    {"property_name": "Тариф", "type": "str_eq", "value": {"value": "Пробный"}}
  ]
}
```

- `type` группы: `and` — все условия, `or` — хотя бы одно. Вложенных групп нет.
- `property_name` — системное имя свойства, посимвольно как в справочнике. Сверь его сам, новое свойство здесь указать
  нельзя.
- `type` условия — операция, названия те же, что в таблице операций в [message-spec.md](message-spec.md#аудитория).

| Операция | `value` |
|---|---|
| `known`, `unknown`, `bool_true`, `bool_false` | Не пиши |
| `str_eq`, `str_neq`, `str_contains`, `str_notcontains`, `eq`, `neq`, `gt`, `lt`, `gt_or_unknown`, `lt_or_unknown`, `lcontains`, `lnotcontains` | `{"value": "Пробный"}` или `{"value": 5}` |
| `lcontains_any`, `lnotcontains_any`, `lcontains_all`, `lnotcontains_all` | `{"value": ["шины", "диски"]}` |
| `range` | `{"value1": 1, "value2": 10}` |
| `daysmore`, `daysless`, `daysmore_or_unknown`, `daysless_or_unknown` | `{"value": 7, "unit": "days"}` |
| `date_with_offset_eq`, `month_day_with_offset_eq` | `{"days_offset": 3}` |

- Отрицания (`str_neq`, `neq`, `str_notcontains`, `lnotcontains…`) берут и тех, у кого свойство пустое.
- Событие: `property_name` = `$event_<id>_count`, `$event_<id>_first` или `$event_<id>_last`, где `<id>` — id события.
  «Ни разу не платил» — `{"property_name": "$event_<id>_count", "type": "unknown"}`.
- Тег: `{"property_name": "$tags", "type": "lcontains_any", "value": {"value": ["<id тега>"]}}`. Нет тега —
  `lnotcontains_any`.

## Правила схемы

- Старт один — `trigger` или `scheduled_trigger`, на него указывает `entry`, и никто на него не ведёт.
- Каждая ветка доходит до `exit`. Кругов нет. В каждый шаг можно попасть.
- `next` и `on_failure` ведут в разные шаги. Ветки `split` — тоже.
- После сообщения ставь `reaction` с событием-целью, а не `delay`: кто достиг цели, выходит с `success` и не получает
  напоминание. `delay` — когда цели нет.
- Часть людей не должна получить одно из сообщений — поставь перед ним `filter`, а `on_failure` веди на следующий шаг
  или в `exit`.
- Перед письмом проверь, что email известен: в `audience` старта или шагом `filter`.
- В начале каждой ветки `split` поставь тег или событие, иначе группы потом не сравнить.
- Расписание `daily`, `weekly`, `monthly` берёт человека снова при каждом запуске, пока он в сегменте. Исключи тех, кто
  уже прошёл: по свойству или тегу, который цепочка записывает сама.
- Цепочка по расписанию пишет всему сегменту. Прочитай человеку, кого она возьмёт и какой `max_users`.

## Примеры

Тексты и названия выдуманы. Всё, что в `<…>`, замени значением из справочника.

### Новые регистрации: письмо и напоминание через 2 дня

Письмо сразу после регистрации. Если за 2 дня человек не создал первый проект — напоминание, потом ещё 3 дня ожидания.

```json
{
  "version": 1,
  "name": "Онбординг: письмо и напоминание",
  "entry": "registered",
  "steps": {
    "registered": {
      "kind": "trigger",
      "triggers": [{"kind": "event", "event": {"id": "<id события «Зарегистрировался»>"}}],
      "audience": {"type": "and", "filters": [{"property_name": "$email", "type": "known"}]},
      "next": "welcome"
    },
    "welcome": {
      "kind": "message",
      "content": {
        "kind": "email",
        "subject": "С чего начать",
        "body": "<p>Здравствуйте, {name}!</p><p>Создайте первый проект: <a href=\"https://example.com/new\">открыть</a>.</p>",
        "reply_type": "text"
      },
      "variables": {"name": {"source": "property", "name": "$name", "fallback": "друг"}},
      "next": "wait_2_days"
    },
    "wait_2_days": {
      "kind": "reaction",
      "event": {"id": "<id события «Создал проект»>"},
      "timeout_seconds": 172800,
      "next": "done",
      "on_failure": "reminder"
    },
    "reminder": {
      "kind": "message",
      "content": {
        "kind": "email",
        "subject": "Помочь с первым проектом?",
        "body": "<p>Вы ещё не создали проект. Если что-то не получается, ответьте на это письмо.</p>",
        "reply_type": "text"
      },
      "next": "wait_3_days"
    },
    "wait_3_days": {
      "kind": "reaction",
      "event": {"id": "<id события «Создал проект»>"},
      "timeout_seconds": 259200,
      "next": "done",
      "on_failure": "not_done"
    },
    "done": {"kind": "exit", "result": "success"},
    "not_done": {"kind": "exit", "result": "dropped_off"}
  }
}
```

Цели нет — вместо первого `reaction` поставь `{"kind": "delay", "seconds": 172800, "next": "reminder"}`, из напоминания
веди в `exit`.

### По расписанию: вернуть ушедших, сравнить два письма

Каждый вторник, до 1000 человек за запуск: кто не заходил больше 60 дней и ещё не получал этих писем. Кому какое письмо
ушло, записывает свойство «Письмо возврата». По нему же старт исключает тех, кому уже писали, иначе человек получал бы
письмо каждый вторник. Свойство уже есть в проекте: с несуществующим свойством сегмент не пройдёт проверку. Нет его —
предложи разовый запуск, `"kind": "once"`. Теги новые, человек их подтвердил.

```json
{
  "version": 1,
  "name": "Возврат: два письма",
  "entry": "tuesday",
  "steps": {
    "tuesday": {
      "kind": "scheduled_trigger",
      "schedule": {"kind": "weekly", "time": "11:00", "days_of_week": [1]},
      "timezone": "Europe/Moscow",
      "max_users": 1000,
      "audience": {
        "type": "and",
        "filters": [
          {"property_name": "$email", "type": "known"},
          {"property_name": "$last_seen", "type": "daysmore", "value": {"value": 60, "unit": "days"}},
          {"property_name": "Письмо возврата", "type": "unknown"}
        ]
      },
      "next": "groups"
    },
    "groups": {
      "kind": "split",
      "branches": [{"next": "mark_a", "share": 0.5}, {"next": "mark_b", "share": 0.5}]
    },
    "mark_a": {
      "kind": "action",
      "actions": [
        {"kind": "set_property", "property": {"system_name": "Письмо возврата"}, "value": "A"},
        {"kind": "add_tag", "tag": {"system_name": "Возврат A"}, "allow_new": true}
      ],
      "next": "letter_a"
    },
    "mark_b": {
      "kind": "action",
      "actions": [
        {"kind": "set_property", "property": {"system_name": "Письмо возврата"}, "value": "B"},
        {"kind": "add_tag", "tag": {"system_name": "Возврат B"}, "allow_new": true}
      ],
      "next": "letter_b"
    },
    "letter_a": {
      "kind": "message",
      "content": {"kind": "email", "subject": "Что нового за два месяца", "body": "<p>Коротко о главных обновлениях.</p>"},
      "next": "wait_payment"
    },
    "letter_b": {
      "kind": "message",
      "content": {"kind": "email", "subject": "Чего вам не хватило?", "body": "<p>Ответьте одним предложением, мы прочитаем.</p>", "reply_type": "text"},
      "next": "wait_payment"
    },
    "wait_payment": {
      "kind": "reaction",
      "event": {"id": "<id события «Оплатил»>"},
      "timeout_seconds": 604800,
      "next": "paid",
      "on_failure": "not_paid"
    },
    "paid": {"kind": "exit", "result": "success"},
    "not_paid": {"kind": "exit", "result": "dropped_off"}
  }
}
```

## Ошибки

| Код | Что делать |
|---|---|
| `CHAIN_SPEC_INVALID` | Поле лишнее, не того типа или пропущено. Сверь с таблицами выше |
| `CHAIN_TARGET_MISSING` | Ключ ведёт в несуществующий шаг. Исправь его первым: ошибки с `caused_by` — следствия и уйдут сами |
| `CHAIN_TRIGGER_COUNT`, `CHAIN_ENTRY_NOT_TRIGGER`, `CHAIN_TRIGGER_HAS_INCOMING` | Старт должен быть один, первым, без входящих переходов |
| `CHAIN_STEP_UNREACHABLE`, `CHAIN_BRANCH_WITHOUT_EXIT` | Добавь переход в шаг или доведи ветку до `exit` |
| `CHAIN_CYCLE_FORBIDDEN`, `CHAIN_SELF_TRANSITION` | Убери возврат назад. Нужен повтор — поставь копию шага дальше |
| `CHAIN_BRANCH_TARGET_DUPLICATE` | Разведи ветки в разные шаги |
| `CHAIN_DELAY_TOO_LONG` | Пауза больше 90 дней |
| `CHAIN_BOT_TRIGGER_UNSUPPORTED` | Начни цепочку с события, которое записывает бот |
| `CHAIN_ENTITY_NOT_FOUND`, `CHAIN_ENTITY_AMBIGUOUS` | Имя не найдено или их несколько. Покажи варианты человеку, потом укажи `id` |
| `CHAIN_NEW_ENTITY_CONFIRMATION_REQUIRED` | Такого имени нет. Спроси, опечатка это или новое |
| `CHAIN_ENTITY_FIELD_MISSING` | Объект найден, но для этого места не подходит: у него нет нужного поля. Выбери другой |
| `CHAIN_PROPERTY_VALUE_REQUIRED` | Добавь `value` в `set_property` |
| `CHAIN_PROPERTY_DELAY_UNSUPPORTED` | Убери `wait_until_property`, поставь паузу `seconds` |
| `CHAIN_REPEAT_DELAY_TOO_SHORT` | `repeat_delay_seconds` меньше 30. Поставь от 300 |
| `CHAIN_SKELETON_PLACEHOLDER_LEFT` | В каркасе остался `<<параметр>>` |
| `CHAIN_PREVIEW_FINGERPRINT_MISMATCH` | Спека изменилась после превью. Новое превью и новое «да» |
| `CHAIN_IDEMPOTENCY_CONFLICT` | Ключ уже использован для другой спеки. Новый ключ — только для новой цепочки |
| `CHAIN_WRITE_RATE_LIMITED` | Подожди минуту и повтори с тем же ключом |
| `CHAIN_WRITES_DISABLED_INCOMPATIBLE_API` | Создание цепочек сейчас закрыто на сервере. Не повторяй, человек пишет в поддержку Carrot quest |
| `CHAIN_READBACK_MISMATCH`, статус `partial` | Цепочка создана, но сохранена не так. Прочитай `get_trigger_chain`, покажи расхождение |
| `CHAIN_CREATE_RESPONSE_BOUNDARY_MISMATCH` | Цепочка создана, но ответ не совпал с запросом. Найди её в списке, проверь, что она выключена, и покажи человеку |
| `CHAIN_RECONCILIATION_NOT_FOUND`, `CHAIN_RECONCILIATION_AMBIGUOUS`, `CHAIN_RECONCILIATION_CANDIDATE_LIMIT` | Сервер не нашёл созданное или нашёл несколько похожих. Поищи `list_trigger_chains(app_id, search="<название>")` и реши с человеком |
| `CHAIN_OPERATION_INTEGRITY_FAILED` | Цепочка могла быть создана. Остановись и найди её в списке |
| Статус `failed`, `CHAIN_OPERATION_FAILED` | С этим ключом сервер больше не создаёт. Было ли создано — SKILL.md, «Ответ не пришёл или статус не `completed`» |

Предупреждения: `NO_SUCCESS_EXIT` — в цепочке нет выхода «цель достигнута», спроси про событие-цель.
`CHAIN_REPEAT_DELAY_SHORT` — повтор короче 300 секунд, поставь 300 или больше.

Результат создания неизвестен: вызови `get_trigger_chain_operation_status(app_id, operation_id)`, он найдёт созданное.
Не создавай цепочку заново с новым ключом.
