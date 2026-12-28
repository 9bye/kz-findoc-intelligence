# Деплой `kz-findoc-intelligence` на Oracle Cloud (OCI Always Free, ARM64)

Пошаговая инструкция для запуска 24/7 прода/демо (`FastAPI` + `PostgreSQL 16 pgvector` + `RapidOCR CPU` + `Streamlit UI` + `Caddy HTTPS`) с автоматическим CI/CD через GitHub Actions.

## 1. Создание VM в Oracle Cloud

1. **Home Region:** `Sweden Central (Stockholm)` или `Netherlands Northwest (Amsterdam)` (в `Frankfurt` бесплатные ARM-инстансы чаще заняты).
2. **Compute → Instances → Create Instance:**
   - **Image:** `Canonical Ubuntu 24.04 Minimal aarch64` (или стандартный `Ubuntu 24.04 aarch64`).
   - **Shape:** `VM.Standard.A1.Flex` → **`4 OCPU`**, **`24 GB RAM`**.
   - **Boot Volume:** `100–200 GB` (в Always Free входит до `200 GB`).
   - **SSH Key:** скачай приватный ключ `oci_key.pem`.
3. *(Рекомендуется)* Перевести аккаунт в **Pay-As-You-Go** — при использовании только Always Free ресурсов счёт остаётся `$0.00/мес`, но снимается риск остановки VM за простой.

## 2. Открыть порты 80 и 443 (два места!)

1. **В панели OCI:** `Networking → Virtual Cloud Networks → <твоя VCN> → Subnet → Security List → Add Ingress Rules`:
   - Source CIDR: `0.0.0.0/0`, Protocol: `TCP`, Destination Port Range: `80,443`.
2. **Внутри Ubuntu VM по SSH** (образ OCI по умолчанию блокирует `80/443` в `iptables`):

```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save
```

*(Если `netfilter-persistent` не установлен: `sudo apt-get update && sudo apt-get install -y iptables-persistent && sudo netfilter-persistent save`.)*

## 3. Установить Docker Engine и Docker Compose

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"
newgrp docker
docker --version && docker compose version
```

## 4. Подготовить проект и `.env.prod`

```bash
git clone https://github.com/9bye/kz-findoc-intelligence.git ~/app
cd ~/app
cp .env.prod.example .env.prod
nano .env.prod
```

Обязательно заполни в `.env.prod`:
- `DOMAIN` — твой домен или бесплатный `duckdns.org` (либо `<PUBLIC_IP>.nip.io` для быстрого теста HTTPS);
- `POSTGRES_PASSWORD` — случайный длинный пароль (например, `openssl rand -hex 24`);
- `OPENAI_API_KEY` (или `OPENAI_BASE_URL` + ключ от OpenRouter / Gemini OpenAI-compat).

> Примечание: если используешь `OpenAI`, `text-embedding-3-small` автоматически запрашивается с `dimensions=1024`, чтобы совпадать с индексом `pgvector vector(1024)` из миграции `0005`.

## 5. Первый запуск и загрузка демо-документов

```bash
cd ~/app
docker compose --env-file .env.prod -f docker-compose.prod.yml pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
curl -fsS http://127.0.0.1:8000/health
docker compose --env-file .env.prod -f docker-compose.prod.yml exec api uv run python deploy/seed_demo.py --api-url http://127.0.0.1:8000
```

После запуска:
- Веб-интерфейс: `https://<DOMAIN>/`
- API health: `https://<DOMAIN>/health`
- API маршруты: `https://<DOMAIN>/api/documents`, `https://<DOMAIN>/api/docs`

## 6. Автоматический CI/CD (GitHub Actions)

В репозитории GitHub перейди в `Settings → Secrets and variables → Actions`:

- **Secrets:**
  - `OCI_HOST` — публичный IP Oracle VM
  - `OCI_USER` — `ubuntu`
  - `OCI_SSH_KEY` — содержимое приватного SSH-ключа для входа на VM
- **Variables:**
  - `OCI_DEPLOY_ENABLED` — `true` *(пока переменная не задана, workflow собирает ARM64-образ в GHCR, но пропускает SSH-деплой)*

При каждом `push` в `main` запускается `.github/workflows/deploy.yml`:
1. `test` — `ruff check .` + `pytest`
2. `build-arm64` — сборка нативного `linux/arm64` образа на раннере `ubuntu-24.04-arm` и пуш в GHCR
3. `deploy-oci` — SSH на Oracle VM, обновление `APP_IMAGE`, `alembic upgrade head`, проверка `/health` и автоматический откат на предыдущий образ при сбое.

*(Если GHCR-пакет приватный, один раз сделай его Public в GitHub Packages или выполни `docker login ghcr.io` на VM с read-only PAT.)*

## 7. Полезные команды обслуживания

```bash
# Статус и логи
docker compose --env-file .env.prod -f docker-compose.prod.yml ps
docker compose --env-file .env.prod -f docker-compose.prod.yml logs -f --tail=100 api

# Бэкап PostgreSQL
docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T db pg_dump -U postgres invoice_intelligence | gzip > ~/backup_$(date +%F).sql.gz
```
