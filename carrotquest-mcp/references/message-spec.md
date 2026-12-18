# Формат сообщения (Message Spec)

Читай, когда человек просит собрать триггерное сообщение с нуля: чат, поп-ап, письмо, push, webhook, Telegram,
WhatsApp. Раздел [«Условия отправки»](#условия-отправки) нужен ещё и для лид-бота. Порядок «проверка → превью → „да“ →
создание», новые названия и неизвестный результат описаны в SKILL.md, раздел «Сборка с нуля».

Содержание:

1. [Что выбрать](#что-выбрать)
2. [Что спросить у человека](#что-спросить-у-человека)
3. [Порядок сборки](#порядок-сборки)
4. [Корень](#корень)
5. [Содержание по типам](#содержание-по-типам)
6. [Блоки поп-апа](#блоки-поп-апа)
7. [Подстановка данных](#подстановка-данных)
8. [Условия отправки](#условия-отправки)
9. [Примеры](#примеры)
10. [Ошибки](#ошибки)

## Что выбрать

| Что нужно | `content.kind` |
|---|---|
| Короткое сообщение в чате на сайте, ждём ответа | `chat` |
| Поп-ап сбоку / большой по центру | `popup_small` / `popup_big` |
| Письмо | `email`. Для письма с оформлением бери `preview_email` из [templates.md](templates.md) |
| Push в браузер | `web_push` |
| Чат, поп-ап, push в мобильном приложении | `mobile_chat`, `mobile_popup`, `mobile_push` |
| Запрос в другую систему | `webhook` |
| Код на странице | `js_script` |
| Сообщение в Telegram или WhatsApp | `telegram`, `whatsapp` |

Поп-ап с таймером, колесом или своим оформлением блоками не собрать: возьми шаблон JS-поп-апа из
[templates.md](templates.md). Кнопки с разными ответами и вопросы подряд — это бот, [bot-spec.md](bot-spec.md).
Несколько сообщений с паузами — цепочка, [chain-spec.md](chain-spec.md).

Не умеет: срабатывать по проценту прокрутки, отправлять ручную рассылку, прикладывать файлы.

## Что спросить у человека

Только то, чего нет в просьбе, одним сообщением:

1. После какого события или на какой странице, через сколько.
2. Кому, кого исключить.
3. Текст, ссылка кнопки, что собрать: email или телефон.
4. Один раз или повторять, как часто.

Скидки, цены, адреса и сроки не придумывай.

## Порядок сборки

1. `get_message_capabilities(app_id, query="оплат")` — свойства с допустимыми операциями, события (`event_id`), теги
   (`tag_id`). Без `query` придут только системные свойства.
2. Отправитель и домен письма по умолчанию — поля `sender_id` и `email_domain_id` не пиши. Нужны другие — id даёт
   `get_trigger_chain_capabilities(app_id, sections=["message_senders", "email_domains"])`, ему нужны права для сборки
   цепочек. Прав нет — собери письмо через `preview_email` ([templates.md](templates.md)): там отправитель и домен
   указываются названием. Картинка — `upload_message_image` (только после «да», см. «Картинки» в [templates.md](templates.md)).
3. `validate_message_spec(app_id, message_spec)` — вернёт все ошибки сразу.
4. `preview_message_spec(app_id, message_spec)`. Покажи человеку текст целиком, кнопки и ссылки, триггер, задержку,
   аудиторию, страницы, повтор, `warnings`, `assumptions`. У `js_script` — весь `script`, у `webhook` — `url`,
   `headers`, `query_params` и `body` целиком, у остальных — каждый внешний адрес (SKILL.md, правило 8).
5. После «да» — `create_message_draft(app_id, idempotency_key, message_spec, confirmation_fingerprint,
   confirmed=true)`.
6. Готово, когда `status` = `completed`. Прочитай `get_trigger_message(app_id, cq_message_id)` и дай ссылку
   `panel_url`.

До `validate_message_spec` найди в справочнике `event_ids`, `tag_ids`, `sender_id`, все `user_property`, `event_type`,
`reply_property`, `button_property` и `contact_property`. Поля `allow_new` здесь нет: имени не нашлось — спроси человека,
опечатка это или новое. Названия рядом с id в превью должны совпасть с тем, что просил человек.

## Корень

| Поле | Значение |
|---|---|
| `version` | `1` |
| `name` | Название в панели, 1–255 символов |
| `content` | Содержание, см. ниже |
| `sending` | Условия отправки. Без них сообщение никому не уйдёт, даже если его включить |
| `variants` | До 9 вариантов для A/B-теста, того же `kind`, что и `content` |
| `control_group` | Доля тех, кто ничего не получит: от 0 до 1, не включая 1. `0.1` — 10 % |
| `variables` | Подстановки, см. [ниже](#подстановка-данных) |

Лишнее поле — ошибка. Поля `active` нет: сообщение создаётся выключенным.

## Содержание по типам

| `kind` | Поля (жирные обязательны) |
|---|---|
| `chat`, `mobile_chat` | **`body`**, `reply_type`, `sender_id` |
| `popup_small`, `popup_big`, `mobile_popup` | **`columns`**, `footer`, `appearance`, `reply_type`, `sender_id`; только у `mobile_popup` — `push_subject` до 100, `push_body` до 500 символов |
| `email` | **`subject`** до 255, **`body`**, `editor`, `sender_id`, `email_domain_id`, `reply_type` |
| `web_push` | **`subject`**, **`body`**, **`icon`**, `click_url`, `image`, `actions` — до 2 кнопок `{"action", "title", "url"}` |
| `mobile_push` | **`body`**, `subject`, `click_url` |
| `webhook` | **`url`**, `method`, `headers`, `query_params`, `body`, `event_type` |
| `js_script` | **`script`** |
| `telegram` | **`integration_id`**, **`items`**, `buttons`, `keyboard_buttons`, `reply_property`, `button_property` |
| `whatsapp` | **`integration_id`**, **`template_id`** (число), `template_variables` |

- `reply_type` — что предложить в ответ: `no` (по умолчанию), `text`, `email`, `phone`, `push`, `button`.
- `email`: `editor` = `default` — письмо в стандартном шаблоне Carrot quest, `body` — простой HTML с абзацами `<p>`.
  Своё HTML-письмо через этот формат не собирай: в нём не вставить ссылку отписки. Используй `preview_email`.
- `webhook`: `method` — `get`, `post` (по умолчанию), `patch`, `delete`, `put`. У `get` нет `body`. Заголовки `host`,
  `content-type`, `content-length` задать нельзя. Секреты в `headers` и `url` не вставляй: пусть человек впишет их в
  панели.
- `telegram`: `items` — `[{"kind": "text", "value": "…", "disable_link_preview": false}]`; `buttons` —
  `[{"text", "url", "event_type"}]`; `keyboard_buttons` — `[{"text", "request_contact", "contact_property"}]`.
- `js_script`: код от человека или написанный тобой по его задаче. `webhook`: адрес и данные — только от человека.
  Покажи их по правилу 8 из SKILL.md. До включения человек проверяет их сам, скажи об этом.

## Блоки поп-апа

`columns` — список колонок, колонка — список блоков: `[[блок, блок]]`. Две колонки — только у `popup_big`.

| `kind` блока | Поля |
|---|---|
| `text` | `text` (HTML: `<p>`, `<strong>`), `background_type`: `transparent`, `color`, `image`; `background_color`, `background_image`, `background_fit`, `min_height`, `auto_min_height` |
| `image` | `background_image` — значение `background_image` из ответа `upload_message_image`, не ссылка; `background_fit`, `height` 0–1000 |
| `video` | `url`, `embeddable_url`, `autoplay` |
| `indent` | `height` — отступ, 0–1000 |
| `button` | `text`, `action`: `link` (нужен `link`), `popup_closing`, `push_subscription`; `event_type`, `background_color`, `text_color`, `width`: `by_text`, `by_block`, `fixed`; `fixed_width` |
| `input_with_button` | `placeholder`, `button_text`, `user_property`, `event_type`, `show_data_collection_consent` |
| `input_with_big_button` | `inputs`: `[{"placeholder", "user_property"}]`; `button_text`, `event_type`, `show_data_collection_consent` |
| `cart` | `items_count` 1–10 — товары из корзины |

- `footer` — поле и кнопка внизу: `placeholder`, `button_text`, `user_property`, `event_type`,
  `show_data_collection_consent`.
- Форма в поп-апе одна: `footer` или один блок с вводом.
- В `mobile_popup` нельзя `input_with_button`, `cart`, `footer` и кнопку `push_subscription`.
- `user_property` — системное имя свойства (`$email`), `event_type` — название события. По событию потом можно
  запустить следующее сообщение.
- `appearance`: `background_type` `color` или `image`, `background_color`, `background_image`, `background_fit`,
  `border_radius` 0–20. `background_fit`: `contain`, `cover`, `repeat`, `stretch`.

## Подстановка данных

В тексте пиши `{name}` и объяви это имя в `variables`:

```json
{"name": {"source": "property", "name": "$name", "fallback": "друг"}}
```

Имя — латиница, цифры и `_`, начинается с буквы. `source` — `property` (свойство пользователя) или `event` (атрибут
события, которое запустило отправку). `fallback` обязателен. Работает в `body`, `subject`, тексте блока `text`, ссылке
кнопки, тексте Telegram. На надписях кнопок и в `placeholder` не работает. Необъявленное и неиспользованное имя —
ошибка. Шаблон `{{ … }}` здесь не действует.

## Условия отправки

Объект `sending` у сообщения и `settings.launch` у лид-бота.

| Поле | Значение |
|---|---|
| `trigger` (обязателен) | См. таблицу триггеров |
| `delay_seconds` | Задержка после триггера, 0–31536000. «10 секунд на странице» — `page_open` и `delay_seconds: 10`. Это время с открытия страницы, условия «читал N секунд» нет |
| `audience` | Кому. Нет поля — всем |
| `pages` | `{"mode": "only", "rules": [{"match": "contains", "url": "/pricing"}]}`. `mode`: `only` или `except`. `match`: `exact` (адрес целиком), `any_params` (с любыми параметрами), `contains` (часть адреса, можно `*`) |
| `repeat` | `{"enabled": false}` — один раз. `{"enabled": true, "delay_seconds": 604800, "skip_replied": true}` — не чаще раза в неделю, ответившим не слать |
| `send_window` | `{"start": "09:00", "end": "21:00"}` в часовом поясе проекта |
| `user_status` | `any` (по умолчанию), `online_or_idle` — на сайте, `offline` — ушёл |

Всегда задавай `repeat` сам: без него повтор раз в сутки. При `"enabled": false` поле `delay_seconds` в `repeat` не пиши.

| `trigger.kind` | Поля |
|---|---|
| `event` | `event_ids` — список id, `title` — название для превью |
| `page_open` | `url` до 255, `comparison`: `eq` (по умолчанию, адрес целиком), `contains`, `neq`, `not_contains` |
| `leave_site_attempt` | — . В настройках проекта должно быть включено отслеживание ухода с сайта |
| `screen_open` | `screen`, `comparison` — экран мобильного приложения |

- `pages` — только у `chat`, `popup_small`, `popup_big`, `js_script`, `webhook` и лид-бота. С `page_open` и с
  `user_status: "offline"` не сочетается.
- `screen_open` — только для `mobile_*`. Для них нельзя `page_open` и `leave_site_attempt`.
- «Зашёл на сайт» — событие `$session_start`, найди его id в справочнике.

### Аудитория

`{"match": "all", "conditions": [ … ]}`. `all` — все условия, `any` — хотя бы одно. Вложенных групп нет.

| `kind` условия | Поля |
|---|---|
| `property` | `property` — системное имя, `operation`, `value`, `title` |
| `event` | `event_id`, `aspect`: `count` (сколько раз), `first` (первый раз), `last` (последний раз); `operation`, `value`, `title` |
| `tag` | `tag_ids` — список id, `mode`: `any` (есть хотя бы один) или `none` (нет ни одного), `titles` |
| `visited_page` | `url_contains`, `negate` — открывал раньше страницу; `true` в `negate` — не открывал |
| `event_attribute` | `attribute`, `operation`: `eq`, `neq`, `contains`, `gt`, `lt`, `known`, `unknown`; `text` или `number`. Только с триггером `event` |

`visited_page` и `event_attribute` при `match: "any"` нельзя смешивать с остальными условиями.

| Операции для `property` и `event` | `value` |
|---|---|
| `known` (известно), `unknown` (неизвестно), `bool_true`, `bool_false` | Не нужен |
| `str_eq`, `str_neq` — текст равен, не равен | `{"text": "Про"}` |
| `str_contains`, `str_notcontains` — содержит, от 3 до 15 символов | `{"text": "тест"}` |
| `eq`, `neq`, `gt`, `lt`, `gt_or_unknown`, `lt_or_unknown` — число | `{"number": 5}` |
| `range` — от и до | `{"range_from": 1, "range_to": 10}` |
| `daysmore`, `daysless`, `daysmore_or_unknown`, `daysless_or_unknown` — дата раньше или позже, чем N назад | `{"amount": 7, "unit": "days"}`; `unit`: `minutes`, `hours`, `days`, `weeks`, `months`, `years` |
| `lcontains`, `lnotcontains` — в списке есть, нет, от 3 до 15 символов | `{"text": "шины"}` |
| `lcontains_any`, `lnotcontains_any`, `lcontains_all`, `lnotcontains_all` | `{"values": ["шины", "диски"]}` |
| `date_with_offset_eq`, `month_day_with_offset_eq` — дата или день рождения со сдвигом | `{"days_offset": 3}` |

- `count` принимает `gt`, `lt`, `eq`, `neq`, `gt_or_unknown`, `lt_or_unknown`, `range`, `known`, `unknown`. «Ни разу не
  было» — `unknown`.
- `first` и `last` — `daysmore`, `daysless`, `daysmore_or_unknown`, `daysless_or_unknown`, `known`, `unknown`. «Был
  больше 7 дней назад» — `daysmore`, «за последние 7 дней» — `daysless`.
- Отрицания `str_neq`, `neq`, `str_notcontains`, `lnotcontains…` берут и тех, у кого свойство пустое. Нужны только
  заполненные — добавь условие `known`.
- Какие операции подходят свойству, написано в поле `operations` справочника.

## Примеры

Тексты и названия выдуманы. Всё, что в `<…>`, замени значением из справочника.

### Поп-ап с email на уход с сайта

```json
{
  "version": 1,
  "name": "Поп-ап: чек-лист за email",
  "content": {
    "kind": "popup_small",
    "columns": [[
      {"kind": "text", "text": "<p><strong>Чек-лист «Как выбрать CRM»</strong></p><p>Пришлём на почту.</p>"},
      {
        "kind": "input_with_button",
        "placeholder": "Ваш email",
        "button_text": "Получить",
        "user_property": "$email",
        "show_data_collection_consent": true
      }
    ]],
    "reply_type": "no"
  },
  "sending": {
    "trigger": {"kind": "leave_site_attempt"},
    "audience": {
      "match": "all",
      "conditions": [{"kind": "property", "property": "$email", "operation": "unknown"}]
    },
    "pages": {"mode": "only", "rules": [{"match": "contains", "url": "/blog"}]},
    "repeat": {"enabled": true, "delay_seconds": 604800}
  }
}
```

### Сообщение в чат с именем и A/B-тестом

```json
{
  "version": 1,
  "name": "Чат: помощь с оплатой",
  "content": {
    "kind": "chat",
    "body": "{name}, не получается оплатить? Напишите, помогу.",
    "reply_type": "text"
  },
  "variants": [
    {"kind": "chat", "body": "{name}, остались вопросы по оплате?", "reply_type": "text"}
  ],
  "control_group": 0.1,
  "variables": {"name": {"source": "property", "name": "$name", "fallback": "Здравствуйте"}},
  "sending": {
    "trigger": {"kind": "page_open", "url": "/checkout", "comparison": "contains"},
    "delay_seconds": 60,
    "audience": {
      "match": "all",
      "conditions": [
        {"kind": "event", "event_id": "<id события «Оплатил»>", "aspect": "count", "operation": "unknown"}
      ]
    },
    "repeat": {"enabled": false},
    "user_status": "online_or_idle"
  }
}
```

### Письмо после события

```json
{
  "version": 1,
  "name": "Письмо: брошенная корзина",
  "content": {
    "kind": "email",
    "subject": "Вы оставили товары в корзине",
    "body": "<p>Здравствуйте, {name}!</p><p>Корзина сохранена: <a href=\"https://example.com/cart\">открыть</a>.</p>",
    "reply_type": "text"
  },
  "variables": {"name": {"source": "property", "name": "$name", "fallback": "друг"}},
  "sending": {
    "trigger": {"kind": "event", "event_ids": ["<id события «Добавил в корзину»>"], "title": "Добавил в корзину"},
    "delay_seconds": 7200,
    "audience": {
      "match": "all",
      "conditions": [
        {"kind": "property", "property": "$email", "operation": "known"},
        {
          "kind": "event",
          "event_id": "<id события «Оплатил»>",
          "aspect": "last",
          "operation": "daysmore_or_unknown",
          "value": {"amount": 1, "unit": "days"}
        }
      ]
    },
    "repeat": {"enabled": true, "delay_seconds": 604800},
    "send_window": {"start": "09:00", "end": "21:00"}
  }
}
```

## Ошибки

| Код | Что делать |
|---|---|
| `MESSAGE_SPEC_INVALID` | Исправь каждое место из `path` и проверь снова |
| `PROPERTY_NOT_FOUND` | Свойства нет. Покажи похожие из ответа, пусть выберет человек |
| `MESSAGE_PREVIEW_FINGERPRINT_MISMATCH` | Спека изменилась после превью. Новое превью и новое «да» |
| `MESSAGE_IDEMPOTENCY_CONFLICT` | Ключ уже использован для другой спеки. Новый ключ — только для нового сообщения |
| `MESSAGE_CREATE_RESULT_UNKNOWN`, статус `reconciliation_required` | Не создавай заново. `get_message_operation_status(app_id, operation_id)` найдёт созданное |
| `MESSAGE_READBACK_MISMATCH`, статус `partial` | Сообщение создано, но сохранено не так. Прочитай `get_trigger_message`, покажи расхождение и попроси проверить в панели |
| `MESSAGE_RECONCILIATION_NOT_FOUND`, `MESSAGE_RECONCILIATION_AMBIGUOUS`, `MESSAGE_RECONCILIATION_CANDIDATE_LIMIT` | Сервер не нашёл созданное или нашёл несколько похожих. Поищи `list_trigger_messages(app_id, search="<название>", active=false)` и реши с человеком |
| `MESSAGE_OPERATION_INTEGRITY_FAILED` | Сообщение могло быть создано. Остановись и найди его в списке |
| Статус `failed`, `MESSAGE_OPERATION_FAILED` | С этим ключом сервер больше не создаёт. Было ли создано — SKILL.md, «Ответ не пришёл или статус не `completed`» |
| `MESSAGE_WRITE_RATE_LIMITED` | Подожди минуту и повтори с тем же ключом |
