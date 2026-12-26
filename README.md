# Research Navigator v11.3.2 — точечное исправление AIR 2027

Причина ошибки: конференция `air-2027` в `data/conferences.json` имеет официальный URL `https://theioes.org/conference/AIR2027/page/call-for-papers`, тогда как `topic_references.json` первоначально требовал домен `air-conf.org`. При сравнении доменов резервные Topics не добавлялись. Исправление сравнивает постоянный `conference_id` и сохраняет домен лишь как запасной способ поиска для других записей.

## Установка

1. Распакуйте архив.
2. Откройте https://github.com/username111213/research-navigator
3. Нажмите **Add file → Upload files** и перетащите **папку `scripts`** из архива (внутри `update_catalog.py` и `topic_references.json`).
4. Убедитесь, что GitHub предлагает пути `scripts/update_catalog.py` и `scripts/topic_references.json`. Нажмите **Commit changes**.
5. Откройте https://github.com/username111213/research-navigator/actions/workflows/update.yml и нажмите **Run workflow → Run workflow** (ветка `main`).
6. После завершения раскройте **Update catalog** и проверьте сообщение `Предварительные Topics из фрагмента официальной страницы: AIR 2027 ... тем: 13` или сообщение об извлеченных темах из официального сайта.
7. В https://github.com/username111213/research-navigator/blob/main/data/conferences.json через Ctrl+F найдите `"id": "air-2027"`. В его объекте поле `tracks` должно содержать массив, а не `[]`.
8. Откройте https://username111213.github.io/research-navigator/ и обновите Ctrl+F5. В карточке AIR должна появиться кнопка **Посмотреть тематики**.

## Безопасность данных

Файлы в `data/`, интерфейс `index.html`, `app.js`, `styles.css`, `semantic.js` и `.github/workflows/update.yml` НЕ заменять. Существующий каталог остается без потерь.

Список из 13 тем является **неполным предварительным** фрагментом предоставленного пользователем скриншота официального Topics, не независимой автоматической верификацией. При успешном получении сайта он может быть заменен актуальными данными.
