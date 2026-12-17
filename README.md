# Denver Appliance Lead Bot

Асинхронный монитор публичных объявлений и обсуждений о ремонте техники Sub-Zero и Wolf в Denver Metro Area. Бот классифицирует найденные публикации с помощью OpenAI или Gemini, сохраняет обработанные записи в SQLite и присылает подходящие лиды в Telegram.

Бот предназначен только для поиска и уведомлений. Он не отвечает авторам, не публикует объявления и не отправляет сообщения в Reddit или Craigslist.

## Требования

- Python 3.11+
- Telegram bot token и chat ID
- API key выбранного LLM-провайдера
- Для Reddit OAuth не обязателен: без учетных данных используется публичный JSON endpoint. Для регулярного запуска рекомендуется задать Reddit API credentials.

## Установка и запуск

```bash
git clone <repository-url>
cd denver-appliance-lead-bot
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Заполните `.env`. Не публикуйте этот файл и не добавляйте его в систему контроля версий.

```dotenv
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
LLM_PROVIDER=openai
LLM_API_KEY=...
LLM_MODEL=gpt-4o-mini
```

Для Gemini укажите `LLM_PROVIDER=gemini`, ключ Gemini и, при необходимости, `LLM_MODEL=gemini-2.5-flash`. При пустом `LLM_MODEL` выбирается модель по умолчанию для провайдера.

Запустите из корня проекта:

```bash
python -m src.main
```

Бот запускает сканирование сразу, затем повторяет его с интервалом `CHECK_INTERVAL_MINUTES`. Путь к SQLite по умолчанию — `data/leads.db`.

## Запуск как Linux systemd service

Создайте отдельного пользователя и установите приложение, например, в `/opt/denver-appliance-lead-bot`. Создайте виртуальное окружение и заполните `/opt/denver-appliance-lead-bot/.env` с правами доступа только для пользователя сервиса.

`/etc/systemd/system/denver-appliance-lead-bot.service`:

```ini
[Unit]
Description=Denver appliance lead monitor
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=leadbot
Group=leadbot
WorkingDirectory=/opt/denver-appliance-lead-bot
EnvironmentFile=/opt/denver-appliance-lead-bot/.env
ExecStart=/opt/denver-appliance-lead-bot/.venv/bin/python -m src.main
Restart=on-failure
RestartSec=10
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now denver-appliance-lead-bot
sudo systemctl status denver-appliance-lead-bot
journalctl -u denver-appliance-lead-bot -f
```

## Источники и ограничения

- Reddit: новые публикации в `Denver`, `Colorado`, `boulder`, `Littleton`, `AuroraCO`, а также `Appliances`, `Cooking` и `LuxuryHomes`. Для профильных сабреддитов требуется совпадение с географией Колорадо/Денвера.
- Craigslist Denver: поиск в разделах `bbb` и `wan`. Публикации запрашиваются через обычные HTTP-страницы; запросы выполняются последовательно с паузой.
- Источники могут ограничивать автоматизированные запросы и менять разметку. Соблюдайте актуальные правила Reddit и Craigslist, используйте собственные API credentials, если применимо, и увеличьте интервал при ошибках/ограничениях.
- LLM-ответ — только вспомогательная классификация, возможны ошибки. Проверяйте оригинал до любых дальнейших действий. Предлагаемый английский текст не отправляется автоматически.

## Тесты

```bash
pytest
```
