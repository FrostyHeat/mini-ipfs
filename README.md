# Mini-IPFS

Упрощенная реализация распределенной файловой системы с адресацией по содержимому (Content Addressing). Файлы разбиваются на чанки, хешируются, а метаданные хранятся в манифесте. Поддерживается P2P-репликация блоков между независимыми нодами.

## Архитектура

- **ipfs-node** — ядро системы. Хранит блоки и манифесты, обслуживает HTTP-запросы, обменивается данными с пирами.
- **uploader** — клиентский сервис. Генерирует тестовые данные (изображения) и загружает их в кластер нод.
- **Хранилище** — PostgreSQL (для полноценного развертывания) или in-memory (для локальной демонстрации логики без БД).

## Зависимости

- Python 3.12+
- Docker & Docker Compose (для развертывания с PostgreSQL)
- Библиотеки: `fastapi`, `uvicorn`, `httpx`, `pydantic`, `psycopg`, `pytest`

## Установка

Перейти в директорию проекта:

    cd mini-ipfs

Создать и активировать виртуальное окружение:

    python -m venv .venv
    .venv\Scripts\activate     # Windows
    source .venv/bin/activate  # Linux/Mac

Установить зависимости:

    python -m pip install -r requirements-dev.txt

## Локальный запуск (без Docker)

Для запуска системы без Docker используется in-memory хранилище. Это позволяет продемонстрировать всю логику репликации без необходимости поднимать PostgreSQL.

### Быстрый запуск (Windows)

Выполнить скрипт, который автоматически запустит две ноды и клиент в отдельных окнах:

    start_all.bat

### Ручной запуск

Открыть три отдельных терминала и выполнить команды.

**Терминал 1 — Нода 1 (Seed):**

    set PYTHONPATH=node
    set IPFS_SELF_URL=http://127.0.0.1:8001
    python -m uvicorn ipfs_node.main_inmem:app --host 127.0.0.1 --port 8001

**Терминал 2 — Нода 2 (Peer):**

    set PYTHONPATH=node
    set IPFS_SELF_URL=http://127.0.0.1:8002
    set IPFS_PEER=http://127.0.0.1:8001
    python -m uvicorn ipfs_node.main_inmem:app --host 127.0.0.1 --port 8002

**Терминал 3 — Uploader:**

    set PYTHONPATH=uploader
    set IPFS_NODE_URL=http://127.0.0.1:8001
    python -m uvicorn uploader.main:app --host 127.0.0.1 --port 8000

После запуска открыть Swagger UI:

- Node 1: http://127.0.0.1:8001/docs
- Node 2: http://127.0.0.1:8002/docs
- Uploader: http://127.0.0.1:8000/docs

## Развертывание с Docker

Запускает две независимые ноды и базу данных PostgreSQL:

    docker compose up -d --build

Endpoints:

- Node 1: http://127.0.0.1:8001/docs
- Node 2: http://127.0.0.1:8002/docs
- Uploader: http://127.0.0.1:8000/docs

## Тестирование

Запуск всех тестов (юнит-тесты чанкинга + интеграционный тест P2P-репликации в памяти):

    python -m pytest -v

Ожидается: `16 passed` (15 юнит-тестов + 1 интеграционный тест).

## API

### Uploader (`:8000`)

- `POST /images` — генерация изображения и загрузка в ноду. Возвращает CID манифеста.
- `GET /images/{cid}` — скачивание изображения по CID.

### IPFS Node (`:8001`, `:8002`)

- `PUT /files` — загрузка файла (разбиение на чанки, сохранение блоков и манифеста).
- `GET /files/{cid}` — получение файла (сборка из чанков, при отсутствии локально — автоматический запрос к пирам).
- `POST /peers` — регистрация пира в сети.

## Структура проекта

    mini-ipfs/
    ├── node/ipfs_node/       # Ядро ноды (chunking, storage, service, routes)
    ├── uploader/uploader/    # Клиентский сервис загрузки
    ├── tests/                # Юнит- и интеграционные тесты
    ├── docker-compose.yml    # Конфигурация для развертывания кластера
    ├── start_all.bat         # Скрипт быстрого запуска in-memory кластера
    └── requirements-dev.txt  # Зависимости