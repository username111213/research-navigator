# Research Navigator v12.3 — Owner-only Admin & Community Suggestions

**Статус комплекта:** готовый код, протестированный локально. После распаковки требуется **однократная настройка GitHub OAuth, Cloudflare Worker, GitHub PAT и Turnstile**. Никакие секреты не включены в ZIP. В опубликованном GitHub-репозитории изменения пока не применены.

## Что умеет релиз

- Только владелец GitHub-аккаунта, проверенный по постоянному **numeric GitHub user ID**, может публиковать.
- Любой посетитель может предложить **HTTPS-ссылку** на конференцию с необязательным комментарием. Заявка попадает в GitHub Issues и **не появляется в каталоге** без одобрения.
- В административной панели: очередь предложений, проверка ссылки, автозаполнение `title`, `description`, `og:image`, редактирование всех основных полей, контроль дублей, публикация, отклонение заявок.
- Вы можете загрузить JPG/PNG/WebP (до 1,5 МБ). Встроенный OCR запускается кнопкой, распознает английский и русский текст, результат доступен для проверки и предварительного извлечения. Казахский OCR и сканированный PDF пока не поддерживаются полноценно.
- Изображение сохраняется в GitHub `assets/conference-images/`. В каталоге оно появляется благодаря дополнительному скрипту `admin-extras.js` (требует подключения в `index.html`).
- Администратор может добавить конференцию **из любой страны**, например Китай. Для стран вне автоматического мониторинга появляется отдельный раздел «Конференции за пределами региона мониторинга»; существующий фильтр семи стран не ломается.
- Действующие `data/conferences.json`, `data/sections.json`, `scripts/update_catalog.py`, ИИ, SEO, Google Search Console, аналитика Cloudflare остаются на месте. Каталог обновляется через GitHub Contents API с защитой SHA от одновременной записи.
- Новый `seo-after-admin.yml` пересобирает SEO-страницы после изменения `data/conferences.json`, если присутствует существующий `scripts/generate_seo.py`.

## Схема

`Посетитель → suggest.html → Cloudflare Turnstile → Worker → GitHub Issue`;
`Владелец → admin.html → GitHub OAuth → Worker (проверка ID) → каталог JSON → GitHub Pages / SEO`.

## ЧАСТЬ A. Загрузка файлов в GitHub

1. Откройте https://github.com/username111213/research-navigator и сохраните резервную копию **Code → Download ZIP**.
2. Распакуйте архив. Загрузите содержимое папки `site/` **в корень репозитория** (не папку `site`). Должны появиться `admin.html`, `suggest.html`, `admin.js`, `suggest.js`, `admin.css`, `config.js`, `admin-links.js`, `admin-extras.js`.
3. Загрузите `.github/workflows/seo-after-admin.yml` в одноименную папку (либо через **Add file → Create new file** и путь `.github/workflows/seo-after-admin.yml`).
4. Файл `worker/index.js` **не публикуйте на GitHub Pages** — он будет размещен в Cloudflare Worker. Секретов в нем нет, но он серверный.
5. Не заменяйте `index.html`, `app.js`, `data/` или другие ранее настроенные файлы.
6. В действующем `index.html` непосредственно **перед `</body>`** добавьте две строки:

```html
<script defer src="admin-links.js?v=12.3"></script>
<script defer src="admin-extras.js?v=12.3"></script>
```

7. Сохраните **Commit changes**. Обновление главной страницы, ИИ-поиска, избранного и Cloudflare не требуется. Эти две строки просто добавляют ссылки и изображения.

## ЧАСТЬ B. Создание Worker

1. В https://dash.cloudflare.com/ откройте **Compute (Workers & Pages) → Create → Worker**. Выберите имя `research-navigator-admin` (если доступно). Нажмите Deploy.
2. В **Edit code** замените стартовый код **полным** содержимым `worker/index.js`. Нажмите Deploy. Запомните адрес `https://...workers.dev` — его Cloudflare выдаст автоматически.
3. В разделе **Settings → Variables and Secrets** добавьте текстовые переменные:

| Имя | Значение |
|---|---|
| `REPO_OWNER` | `username111213` |
| `REPO_NAME` | `research-navigator` |
| `SITE_URL` | `https://username111213.github.io/research-navigator/` |
| `OWNER_GITHUB_ID` | постоянный числовой GitHub ID владельца, см. ниже |
| `TURNSTILE_SITEKEY` | публичный Site Key из Cloudflare Turnstile |

4. Найдите числовой ID своей учетной записи: откройте https://api.github.com/users/username111213 и найдите поле `"id"`. Используйте **значение `id`**, не `node_id` и не имя аккаунта. Настоящий ID не угадывайте.

## ЧАСТЬ C. GitHub OAuth (авторизация владельца)

1. Откройте https://github.com/settings/developers → **OAuth Apps → New OAuth App**.
2. Название: `Research Navigator Admin`.
3. Homepage URL: `https://username111213.github.io/research-navigator/`.
4. Authorization callback URL: **адрес вашего Worker + `/auth/callback`**. Пример формы: `https://имя-воркера.ваш-поддомен.workers.dev/auth/callback`; вместо примерного адреса вставьте реально полученный в Cloudflare.
5. После создания возьмите **Client ID**, сгенерируйте **Client Secret**.
6. На Cloudflare Worker добавьте **секреты**, не обычные публичные переменные: `OAUTH_CLIENT_ID`, `OAUTH_CLIENT_SECRET`.
7. Сгенерируйте криптографически случайную длинную строку (не менее 32 байт) и сохраните как секрет `SESSION_KEY`. Можно использовать генератор паролей менеджера паролей.

## ЧАСТЬ D. GitHub PAT

1. Откройте https://github.com/settings/personal-access-tokens → **Fine-grained tokens → Generate new token**.
2. Resource owner: `username111213`, **Only select repositories → research-navigator**.
3. Repository permissions: **Contents: Read and write; Issues: Read and write** (Metadata read предоставляется автоматически).
4. Срок жизни ограничьте разумным периодом; после истечения замените токен.
5. В Cloudflare Worker добавьте его как **секрет `GITHUB_PAT`**. Никогда не вставляйте PAT в `config.js`, HTML, скриншоты или публичный репозиторий.
6. В настройках репозитория GitHub Issues должны быть включены (**Settings → General → Features → Issues**).

## ЧАСТЬ E. Cloudflare Turnstile (публичная форма без регистрации)

1. В Cloudflare Dashboard откройте **Turnstile → Add widget**.
2. Название: `Research Navigator submissions`. Hostname: `username111213.github.io`.
3. Сохраните **Site Key** в переменную `TURNSTILE_SITEKEY` Worker.
4. Сохраните **Secret Key** как секрет `TURNSTILE_SECRET` Worker.
5. Дополнительно в Cloudflare можно установить rate limit для `/api/suggest`; Turnstile защищает от большинства автоматизированных заявок, но не гарантирует полную защиту от спама.

## ЧАСТЬ F. Соединяем сайт с Worker

1. Откройте `https://github.com/username111213/research-navigator/blob/main/config.js`.
2. Нажмите значок карандаша. В строке `api: ''` вместо пустой строки укажите **полный HTTPS-адрес** вашего Worker **без `/` на конце**. Например, значения адреса до публикации у нас нет: Cloudflare присвоит его при создании.
3. Сохраните **Commit changes**.
4. Откройте `https://username111213.github.io/research-navigator/suggest.html`. Отправьте тестовый URL после Turnstile. Убедитесь, что в https://github.com/username111213/research-navigator/issues появилась открытая заявка с префиксом `[RN suggestion]`.
5. Откройте `https://username111213.github.io/research-navigator/admin.html`. Нажмите «Войти через GitHub». После авторизации должна появиться очередь.
6. Откройте тестовую заявку, нажмите «Получить сведения с сайта», вручную проверьте все поля и нажмите «Опубликовать». **Проверьте на тестовом URL, которого еще нет в каталоге.**
7. Проверьте, что запись появилась в `data/conferences.json`, сайт обновился, а заявка закрылась. `seo-after-admin.yml` пересоздаст отдельные SEO-страницы и карту сайта. Если она не запустилась — откройте GitHub Actions и проверьте журнал.

## Важные нюансы

- В публичном репозитории GitHub Issues видны всем. Поэтому форма **не запрашивает ФИО, email и не принимает персональные данные**.
- Подключенная к сайту аналитика Cloudflare не используется для определения имен посетителей.
- Конкретные сведения об индексации Scopus/WoS устанавливаются **только после дополнительной проверки**. Автоматически из рекламного текста они не подтверждаются.
- Не публикуйте чужие рекламные изображения без права на использование. Используйте официальный логотип с разрешения или собственный баннер.
- Версия 12.3 не предоставляет автоматическое структурированное распознавание всех полей произвольных PDF и изображений. Для JPG/PNG/WebP предусмотрено OCR и ограниченное заполнение полей; для PDF можно вставить текст или ссылку.
- Ссылка может вести на сайт с Cloudflare-защитой или редиректом; если метаданные не получены, поля можно заполнить вручную. Это не блокирует публикацию.
- Поля в текущем каталоге расширяемы. Для изображений используется `image_url`, а в каталоге и вне региона — `admin-extras.js`.
- Если существующий сборщик каждую неделю очищает вручную добавленные записи, проверьте сохранение `discovery: "admin"` в его логике — текущая реализация не изменяет сборщик и не должна удалять эти записи.

## Локальные тесты

```bash
node --check worker/index.js
node --check site/admin.js
node --check site/suggest.js
node tests/test_worker.mjs
python tests/test_static.py
```

Тесты используют имитации GitHub API, Turnstile и OAuth. Они **не подтверждают** развертывание на вашем реальном аккаунте. Первый сетевой тест нужно выполнить после настройки секретов.
