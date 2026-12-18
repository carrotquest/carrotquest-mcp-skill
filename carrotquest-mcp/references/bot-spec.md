# Формат бота (Bot Spec)

Читай, когда человек просит собрать кнопочного бота с нуля. Порядок «проверка → превью → „да“ → создание», новые
названия и неизвестный результат описаны в SKILL.md, раздел «Сборка с нуля». Здесь — что передать в `bot_spec`.

Содержание:

1. [Что бот умеет](#что-бот-умеет)
2. [Какой тип выбрать](#какой-тип-выбрать)
3. [Что спросить у человека](#что-спросить-у-человека)
4. [Порядок сборки](#порядок-сборки)
5. [Корень и настройки](#корень-и-настройки)
6. [Условия показа лид-бота](#условия-показа-лид-бота)
7. [Блоки](#блоки)
8. [Действия](#действия)
9. [Правила сценария](#правила-сценария)
10. [Примеры](#примеры): лид-бот, Welcome-бот, Telegram
11. [Ошибки](#ошибки)

## Что бот умеет

Умеет: писать текст, показывать кнопки, спрашивать email, телефон и другие данные, записывать свойства, события и теги,
ветвиться по свойствам и рабочему времени, передавать диалог в канал, оператору или AI-ассистенту, записывать на встречу,
отправлять данные в amoCRM.

Не умеет: отвечать на вопросы свободным текстом (это AI-агент, другой раздел панели), ждать часы или дни внутри
сценария (это цепочка, [chain-spec.md](chain-spec.md)), отправлять письма, вызывать webhook. Файлы и видеокружки
сервер не загружает: нужен id вложения, которое уже есть в проекте.

## Какой тип выбрать

| Что просит человек | `type` | В панели |
|---|---|---|
| Бот сам появляется на сайте по условию: страница, время, уход, событие | `lead` | Лид-бот |
| Бот встречает того, кто сам открыл чат | `routing` | Welcome-бот |
| Бот встроен в страницу | `widget` | Встроенный бот |
| Бот в Telegram, ВКонтакте, Max | `telegram`, `vk`, `max` | Бот мессенджера |
| Бот в Facebook | `facebook` | Бот Facebook |

`routing` и `facebook` в проекте могут быть только по одному. Перед сборкой вызови `list_chat_bots(app_id, type="routing")`.
Бот уже есть — не собирай второй, предложи поправить существующий.

## Что спросить у человека

Спрашивай только то, чего нет в просьбе. Одним сообщением, не больше пяти вопросов:

1. Где и когда бот появляется: страница, через сколько секунд, кому не показывать.
2. Какие вопросы задать и какие ответы предложить кнопками.
3. Какой контакт взять: email или телефон.
4. Куда передать диалог: канал, оператор или просто в неотвеченные. Что ответить в нерабочее время.
5. Показывать повторно или один раз.

Если человек сказал «сделай сам», собери вариант и перечисли в превью, что выбрал ты. Цены, скидки, сроки ответа,
адреса и обещания не придумывай.

## Порядок сборки

1. `get_bot_capabilities(app_id, bot_type)` — действия, свойства, события, теги, каналы, операторы, интеграции. Список
   длинный — ищи по слову: `entity_query="телефон"`. Системные свойства, кроме `$email` и `$phone`, ищи через
   `get_message_capabilities(app_id, query="…")`.
2. Есть встреча, AI-текст, amoCRM или мессенджер — `check_bot_integrations(app_id, spec)`. `single`: подставь
   `integration_id` из ответа. `choice`: пусть выберет человек. `missing` или `inactive`: подключить или включить
   интеграцию может только человек в панели, без неё бот не создастся.
3. `validate_bot_spec(app_id, bot_spec)` — исправь все ошибки.
4. `preview_bot_spec(app_id, bot_spec)`. Покажи человеку: когда и кому показывается бот, каждый блок с полным текстом и
   кнопками, куда ведёт каждая ветка, что запишется в свойства и теги, `warnings`, `assumptions`. Адреса ссылок —
   целиком.
5. После «да» — `create_bot_draft(app_id, idempotency_key, bot_spec, confirmation_fingerprint, confirmed=true)`.
   Поля `prompt` и `model` не заполняй.
6. Готово, когда `status` = `completed` и есть `readback_verified_at`. Прочитай бота `get_chat_bot(app_id, cq_bot_id)`
   и дай ссылку `canvas_url`, если она есть.

## Корень и настройки

| Поле | Значение |
|---|---|
| `version` | `1` |
| `name` | Название в панели, 1–255 символов |
| `type` | См. таблицу типов |
| `entry` | Ключ первого блока |
| `interrupt` | Ключ блока, который сработает, если человек напишет своё вместо нажатия кнопки. Не задан — сервер добавит ветку с текстом «Диалог прерван пользователем» |
| `blocks` | Объект «ключ блока → блок». Ключ — до 100 символов, удобнее латиницей |
| `settings` | Настройки ниже |

| `settings.` | Для кого | Значение |
|---|---|---|
| `launch` | `lead` | Условия показа. Без них лид-бот не покажется |
| `show_on` | `lead` | `web` (по умолчанию) или `mobile` — в мобильном приложении |
| `integration_id` | мессенджеры | id подключённого мессенджера |
| `triggers` | мессенджеры | Чем запускается: `{"kind": "command", "command": "/start"}` или `{"kind": "first_user_reply"}`. У `telegram` и `vk` — ровно один, у `max` можно без него. Команда — строчная латиница, цифры, `_`, до 32 символов |
| `allow_user_replies` | все | Можно ли писать своё во время сценария. По умолчанию `true` |

Лишнее или выдуманное поле — ошибка. Не добавляй `active`: бот всегда создаётся выключенным.

## Условия показа лид-бота

Объект `settings.launch`. Формат тот же, что у `sending` в сообщении. Частые поля:

| Поле | Пример |
|---|---|
| `trigger` (обязателен) | `{"kind": "page_open", "url": "/pricing", "comparison": "contains"}` — открыл страницу |
| | `{"kind": "leave_site_attempt"}` — уводит курсор с сайта |
| | `{"kind": "event", "event_ids": ["<id события>"]}` — произошло событие |
| `delay_seconds` | `30` — через 30 секунд после триггера |
| `audience` | `{"match": "all", "conditions": [{"kind": "property", "property": "$email", "operation": "unknown"}]}` — только те, чей email неизвестен |
| `repeat` | `{"enabled": false}` — один раз; `{"enabled": true, "delay_seconds": 604800}` — не чаще раза в неделю |
| `user_status` | `any` (по умолчанию), `online_or_idle`, `offline` |

- Всегда задавай `repeat` сам: без него бот повторяется раз в сутки.
- `comparison` по умолчанию `eq` — адрес целиком. Для части адреса пиши `contains`.
- Остальное — события и теги в аудитории, операции сравнения, страницы, часы отправки — в
  [message-spec.md](message-spec.md#условия-отправки).

## Блоки

Блок — объект с полем `block` и, по желанию, `name` (название в панели, до 70 символов).

| `block` | Поля | Что делает |
|---|---|---|
| `message` | `text`, `attachments`, затем **ровно одно** из `buttons`, `input`, `finish`; `save_button_to` | Пишет и ждёт ответа или завершает диалог |
| `condition` | `when`: `app_online`; `then`, `otherwise` | Рабочее время: да или нет |
| `audience_filter` | `match`, `conditions`, `then`, `otherwise` | Ветвление по свойствам, событиям, тегам |
| `actions` | `set_properties`, `events`, `tags`, `next` | Записывает данные и идёт дальше |
| `meeting` | `text`, `button_text`, `url`, `title`, `integration_id`, `target` | Кнопка записи на встречу, нужен Calendly |
| `ai_personalization` | `integration_id`, `context` от 100 символов, `mark_unanswered` | Приветствие от AI, только первый блок `lead` |

Поля `message`:

| Поле | Формат |
|---|---|
| `text` | Строка или список строк: каждая строка — отдельное сообщение |
| `attachments` | Список id вложений |
| `buttons` | `[{"text": "Тарифы", "target": "prices"}]`. Можно добавить `url`: `http`, `https`, `tel`, `mailto`, `viber`. `target` нужен и кнопке со ссылкой |
| `save_button_to` | Имя свойства, куда запишется текст нажатой кнопки. Только вместе с `buttons` |
| `input` | `{"property": "$email", "target": "next_block", "placeholder": "Ваш email", "phone_mask": false}`. `placeholder` до 25 символов |
| `finish` | Ровно одно: `channel_id`, `operator_id`, `assistant_type`, `"mark_unanswered": true` (в неотвеченные), `"close": true` (закончить) |

- От ответа зависит, куда идти дальше, — спрашивай кнопками: «До 3», «4–10», «Больше 10», у каждой свой `target`.
  Поле ввода бери для ответов, по которым бот не ветвится: в него напишут «человек пять», и сравнение с числом не
  сработает.
- Кнопки и поле ввода в одном блоке не совмещаются. Нужна кнопка «Не хочу оставлять» — поставь её в блоке перед вводом.
- `conditions` в `audience_filter` — те же, что в аудитории сообщения: `property`, `event`, `tag`. Условия
  `visited_page` и `event_attribute` здесь нельзя. Вместо `conditions` можно передать `jinja` — шаблон, который
  возвращает `true` или `false`.
- В `actions` значения `set_properties` — строки: `{"Источник": "Бот на ценах"}`. `events` и `tags` — списки названий.
- В тексте можно подставить свойство: `{{ user['$name'] | default('друг') }}`. Запасное значение обязательно.

**Новое свойство, событие или тег** в этих блоках указать нельзя: нет поля `allow_new`. Запиши блок списком действий.
Для `save_button_to` и `audience_filter` это не поможет, см. [«Правила сценария»](#правила-сценария).

## Действия

Вместо `block` можно дать `actions` — список действий. Вместе они не работают. Нужно для нового свойства или тега,
amoCRM и кнопок мессенджеров. Последним должно стоять то, что ведёт дальше или завершает.

| `kind` | Поля |
|---|---|
| `say` | `text`, `disable_link_preview` |
| `file`, `video_note` | `attachment_id`. `video_note` — только мессенджеры |
| `choice` | `text`, `target`, `url` — кнопка |
| `telegram_keyboard` | `text`, `target`, `request_contact`, `contact_property` — кнопка под полем ввода; с `request_contact: true` берёт телефон, тогда `contact_property` обязателен |
| `vk_keyboard` | `text`, `target` |
| `save_button_text` | `property` |
| `collect` | `property`, `target`, `placeholder`, `phone_mask`, `allow_new` |
| `set_property` | `property`, `value` (строка), `allow_new` |
| `create_event` | `event`, `allow_new`. Новое имя — латиница, цифры, `_ . : -` |
| `add_tag` | `tag`, `allow_new` |
| `amocrm_notification` | `integration_id`, `comment` до 500 символов, `tags` |
| `meet` | `button_text`, `url`, `title`, `integration_id`, `target` |
| `ai_content` | `integration_id`, `context` |
| `condition` | `target` и ровно одно: `expression` (шаблон `true`/`false`), `filters`, `app_online: true`, `default: true`. Последним ставь `default` |
| `telegram_subscription` | `chat_id` (`@канал` или `-100…`), `target`, `integration_id` |
| `handoff` | Ровно одно: `channel_id`, `operator_id`, `assistant_type`, `mark_unanswered: true` |
| `go` | `target` |
| `finish` | — |

`assistant_type`: `chat_gpt`, `ai_sales`, `dialogflow`, `sdr`. Спроси человека, что у него подключено.

`allow_new: true` ставь, только когда человек подтвердил точное название. Новый тег и переход дальше:

```json
{"actions": [{"kind": "add_tag", "tag": "Лид с цен", "allow_new": true}, {"kind": "go", "target": "hours"}]}
```

Новое свойство из поля ввода: вместо `block` с `input` — `say` и `collect`. Это же исправляет ошибку
`NEW_ENTITY_CONFIRMATION_REQUIRED` в блоке с `input`:

```json
{
  "actions": [
    {"kind": "say", "text": "Как называется ваша компания?"},
    {"kind": "collect", "property": "Компания", "target": "hours", "placeholder": "Название", "allow_new": true}
  ]
}
```

## Правила сценария

- Каждая ветка заканчивается кнопкой, вводом, переходом или завершением. Все `target` ведут в существующие блоки, и в
  каждый блок можно попасть.
- В основном сценарии есть хотя бы одно сообщение.
- Ночной ответ и передача в канал совмещаются: в ветке `otherwise` напиши «ответим утром» и поставь `finish` с тем же
  `channel_id`.
- Вернуться назад («В начало») можно только через кнопку или ввод. Круг из одних условий и переходов — ошибка.
- Блок `interrupt` и всё, куда он ведёт, — отдельная ветка: блоки основного сценария в ней использовать нельзя, кнопок и
  ввода в ней нет. Обычно это текст и `finish`.
- `routing`: первый блок — сообщение с кнопками или проверка рабочего времени. В нём нельзя сразу передать диалог
  оператору или ассистенту, поставить `go` или `audience_filter`.
- В блоке до 20 действий и до 10 кнопок, до 5 тегов, одно поле ввода, одна встреча.
- Текст кнопки: до 300 символов на сайте, до 50 в Telegram. Пиши 2–4 слова.
- Имена свойств в `save_button_to`, `save_button_text`, `audience_filter` и `launch.audience` найди в справочнике до
  `validate_bot_spec` и сверь посимвольно. Нет имени — спроси человека, опечатка это или новое. Успешная проверка
  не значит, что свойство в проекте есть.
- Текст сообщения в Telegram — до 4096 символов.

## Примеры

Тексты и названия выдуманы. Всё, что в `<…>`, замени значением из `get_bot_capabilities`.

### Лид-бот на странице цен

Через 30 секунд на странице цен, один раз, тем, чей телефон неизвестен. Два вопроса, телефон, тег, проверка рабочего
времени. Свойства «Задача» и «Размер команды» уже есть в проекте, тег новый, человек его подтвердил.

```json
{
  "version": 1,
  "name": "Лид-бот: страница цен",
  "type": "lead",
  "entry": "hello",
  "interrupt": "own_words",
  "settings": {
    "launch": {
      "trigger": {"kind": "page_open", "url": "/pricing", "comparison": "contains"},
      "delay_seconds": 30,
      "audience": {
        "match": "all",
        "conditions": [{"kind": "property", "property": "$phone", "operation": "unknown"}]
      },
      "repeat": {"enabled": false}
    }
  },
  "blocks": {
    "hello": {
      "name": "Приветствие",
      "block": "message",
      "text": ["Здравствуйте! Помогу выбрать тариф.", "Что хотите настроить в первую очередь?"],
      "buttons": [
        {"text": "Заявки с сайта", "target": "team_size"},
        {"text": "Поддержку клиентов", "target": "team_size"},
        {"text": "Пока смотрю", "target": "bye"}
      ],
      "save_button_to": "Задача"
    },
    "team_size": {
      "name": "Размер команды",
      "block": "message",
      "text": "Сколько человек будет работать в сервисе?",
      "buttons": [
        {"text": "До 5", "target": "phone"},
        {"text": "6–20", "target": "phone"},
        {"text": "Больше 20", "target": "phone"}
      ],
      "save_button_to": "Размер команды"
    },
    "phone": {
      "name": "Телефон",
      "block": "message",
      "text": "Оставьте телефон, менеджер подберёт тариф под вашу задачу.",
      "input": {"property": "$phone", "target": "mark", "placeholder": "Ваш телефон", "phone_mask": true}
    },
    "mark": {
      "name": "Тег",
      "actions": [
        {"kind": "add_tag", "tag": "Лид с цен", "allow_new": true},
        {"kind": "go", "target": "hours"}
      ]
    },
    "hours": {
      "name": "Рабочее время",
      "block": "condition",
      "when": "app_online",
      "then": "to_sales",
      "otherwise": "later"
    },
    "to_sales": {
      "name": "В продажи",
      "block": "message",
      "text": "Спасибо! Передаю диалог менеджеру.",
      "finish": {"channel_id": "<id канала продаж>"}
    },
    "later": {
      "name": "Нерабочее время",
      "block": "message",
      "text": "Спасибо! Сейчас мы не в сети. Менеджер ответит в рабочее время.",
      "finish": {"mark_unanswered": true}
    },
    "bye": {
      "name": "Пока смотрит",
      "block": "message",
      "text": "Хорошо. Появится вопрос — напишите сюда.",
      "finish": {"close": true}
    },
    "own_words": {
      "name": "Написал своё",
      "block": "message",
      "text": "Понял, передаю ваш вопрос менеджеру.",
      "finish": {"mark_unanswered": true}
    }
  }
}
```

### Welcome-бот с ветвлением

Встречает того, кто открыл чат. Три темы, клиентов с тарифом отправляет в поддержку, остальных — в продажи.

```json
{
  "version": 1,
  "name": "Welcome-бот: выбор темы",
  "type": "routing",
  "entry": "menu",
  "interrupt": "own_words",
  "blocks": {
    "menu": {
      "name": "Меню",
      "block": "message",
      "text": "Здравствуйте! С чем помочь?",
      "buttons": [
        {"text": "Узнать о доставке", "target": "delivery"},
        {"text": "Вопрос по заказу", "target": "order"},
        {"text": "Позвать человека", "target": "is_client"}
      ]
    },
    "delivery": {
      "name": "Доставка",
      "block": "message",
      "text": "Условия доставки — на отдельной странице. Нужно что-то ещё?",
      "buttons": [
        {"text": "Открыть условия", "target": "menu", "url": "https://example.com/delivery"},
        {"text": "В начало", "target": "menu"},
        {"text": "Позвать человека", "target": "is_client"}
      ]
    },
    "order": {
      "name": "Номер заказа",
      "block": "message",
      "text": "Напишите номер заказа, передам его в поддержку.",
      "input": {"property": "Номер заказа", "target": "support", "placeholder": "Например, 1024"}
    },
    "is_client": {
      "name": "Клиент или нет",
      "block": "audience_filter",
      "match": "all",
      "conditions": [{"kind": "property", "property": "Тариф", "operation": "known"}],
      "then": "support",
      "otherwise": "sales"
    },
    "support": {
      "name": "В поддержку",
      "block": "message",
      "text": "Передаю диалог в поддержку.",
      "finish": {"channel_id": "<id канала поддержки>"}
    },
    "sales": {
      "name": "В продажи",
      "block": "message",
      "text": "Передаю диалог менеджеру.",
      "finish": {"channel_id": "<id канала продаж>"}
    },
    "own_words": {
      "name": "Написал своё",
      "block": "message",
      "text": "Понял, сейчас позову человека.",
      "finish": {"mark_unanswered": true}
    }
  }
}
```

### Бот для Telegram

Запускается командой `/start`, берёт телефон кнопкой Telegram. Свойство «Интерес» уже есть в проекте.

```json
{
  "version": 1,
  "name": "Telegram: запись на консультацию",
  "type": "telegram",
  "entry": "start",
  "interrupt": "own_words",
  "settings": {
    "integration_id": "<id интеграции Telegram>",
    "triggers": [{"kind": "command", "command": "/start"}]
  },
  "blocks": {
    "start": {
      "name": "Старт",
      "block": "message",
      "text": "Здравствуйте! Записываем на бесплатную консультацию. Какая тема?",
      "buttons": [
        {"text": "Подбор курса", "target": "contact"},
        {"text": "Оплата", "target": "contact"}
      ],
      "save_button_to": "Интерес"
    },
    "contact": {
      "name": "Телефон",
      "actions": [
        {"kind": "say", "text": "Нажмите кнопку внизу, чтобы отправить номер."},
        {
          "kind": "telegram_keyboard",
          "text": "Отправить номер",
          "target": "done",
          "request_contact": true,
          "contact_property": "$phone"
        }
      ]
    },
    "done": {
      "name": "Передать менеджеру",
      "block": "message",
      "text": "Спасибо! Менеджер напишет вам здесь.",
      "finish": {"mark_unanswered": true}
    },
    "own_words": {
      "name": "Написал своё",
      "block": "message",
      "text": "Передаю ваше сообщение менеджеру.",
      "finish": {"mark_unanswered": true}
    }
  }
}
```

## Ошибки

В ошибке есть `path` — место в спеке. Исправь его и проверь снова.

| Код | Что делать |
|---|---|
| `BOT_SPEC_INVALID` | Поле лишнее, не того типа или пропущено. Сверь с таблицами выше |
| `TARGET_NOT_FOUND`, `ENTRY_NOT_FOUND`, `INTERRUPT_NOT_FOUND` | Ключ ведёт в несуществующий блок. Похожие ключи — в `suggestions` |
| `UNREACHABLE_BLOCK` | В блок никто не ведёт: добавь переход или удали блок |
| `BRANCH_NOT_TERMINATED`, `FINISH_NOT_LAST` | В конце блока поставь переход или завершение |
| `AUTOMATIC_CYCLE` | Круг без участия человека: поставь в нём кнопку или ввод |
| `FLOW_OVERLAP`, `INTERRUPT_USER_ACTION` | Ветка `interrupt` использует общий блок или кнопки. Сделай для неё отдельный блок с `finish` |
| `ROUTING_START_ACTION_RESTRICTED` | Первый блок Welcome-бота: оставь сообщение с кнопками |
| `MESSENGER_TRIGGER_REQUIRED` | Добавь один `settings.triggers` |
| `LAUNCH_CONDITIONS_NOT_SUPPORTED` | `launch` есть только у `lead`. Убери его или смени тип |
| `ACTION_NOT_AVAILABLE` | Действие не подходит этому типу бота |
| `ACTION_LIMIT`, `ACTION_TYPE_LIMIT` | Раздели блок на два |
| `APP_ENTITY_NOT_FOUND`, `APP_ENTITY_AMBIGUOUS` | Имя не найдено или их несколько. Покажи человеку `suggestions`, не выбирай сам |
| `NEW_ENTITY_CONFIRMATION_REQUIRED`, `NEW_EVENT_CONFIRMATION_REQUIRED` | Такого имени в проекте нет. Спроси, опечатка это или новое. Новое — действием с `allow_new: true`, для поля ввода — `collect`, пример в разделе [«Действия»](#действия) |
| `NEW_EVENT_SYSTEM_NAME_INVALID` | Имя нового события — латиницей без пробелов |
| `BOT_INTEGRATION_UNAVAILABLE` | Интеграция не подключена или выключена. Подключает человек |
| `ROUTING_BOT_EXISTS`, `FACEBOOK_BOT_EXISTS` | Такой бот уже есть, иногда среди удалённых. Предложи править существующий или разобраться в панели |
| `BOT_PREVIEW_FINGERPRINT_MISMATCH` | Спека изменилась после превью. Новое превью и новое «да» |
| `BOT_IDEMPOTENCY_CONFLICT` | Ключ уже использован для другой спеки. Новый ключ — только для нового бота |
| `BOT_READBACK_MISMATCH` | Бот создан, но сохранён не так, как задумано. Прочитай его `get_chat_bot` и покажи расхождение |
| `BOT_RECONCILIATION_NOT_FOUND`, `BOT_RECONCILIATION_AMBIGUOUS`, `BOT_RECONCILIATION_CANDIDATE_LIMIT`, те же с `LEAD_MESSAGE_` | Сервер не нашёл созданное или нашёл несколько похожих. Поищи `list_chat_bots(app_id, search="<название>")` и реши с человеком |
| `BOT_OPERATION_INTEGRITY_FAILED` | Бот мог быть создан. Остановись и найди его в списке |

Результат создания неизвестен: `get_operation_status(app_id, operation_id)` покажет статус. `partial` или
`reconciliation_required` — спроси «да» и вызови `resume_bot_operation(app_id, operation_id, confirmed=true)`: сервер
найдёт созданное и продолжит, второго бота не сделает. Не создавай бота заново с новым ключом. Статус
`failed` — SKILL.md, «Ответ не пришёл или статус не `completed`».
