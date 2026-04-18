# GitSignal

**Early-warning radar для GitHub-репо.** Ловим velocity *до* того как репо попадёт в Trending — алертим в Telegram пока ниша ещё открыта.

```
watchlist topics → периодический crawl → star/fork-velocity vs 7d baseline → alerts
```

## Зачем

К моменту когда репо попадает в [github.com/trending](https://github.com/trending) — все знают. Indie hacker опоздал сделать wrapper, рекрутер опоздал захантить мейнтейнера, тех-блогер опоздал с постом. GitSignal алертит за 1–7 дней.

## Что делает

- Подписываешься на topic (`langchain`, `mcp`, `rust-cli`, `agents`)
- Crawler каждый час тянет top 50 репо в этом topic, сохраняет snapshot (stars/forks/issues)
- Velocity engine: `score = 24h_star_delta / max(7d_baseline_daily_rate, 0.5)`
  - `score ≥ 2.0` = "взлетает" — alert
  - `score < 1.0` = тихо
- Веб-фид с цветными бейджами + Telegram alerts

## Кому

| ICP | Зачем |
|---|---|
| Indie hacker | поймать новую tech до wrapper-конкурентов |
| Recruiter | rising-star authors за неделю до big-tech offer |
| Dev / тех-блогер | контент про "вот эта штука взлетает" пока ниша пуста |
| OSS maintainer | мониторить competing-проекты в своём пространстве |
| VC junior | early deal-sourcing без $20K/мес enterprise |

## Quick start

```bash
cp .env.example .env       # set GITHUB_TOKEN + опц. TELEGRAM_BOT_TOKEN
make install               # uv sync
make dev                   # http://localhost:8896

make smoke                 # tests
make docker                # build + run в docker
```

### Env

| Variable | Required | Default | Покрывает |
|---|---|---|---|
| `GITHUB_TOKEN` | recommended | — | 5000 req/h vs 60 анонимных |
| `TELEGRAM_BOT_TOKEN` | optional | — | без него алертов нет, dashboard работает |
| `DB_PATH` | no | `/data/gitsignal.db` | SQLite path (auto-fallback на cwd если /data нет) |
| `CRAWL_INTERVAL_MIN` | no | `60` | tick crawler |
| `REPOS_PER_TOPIC` | no | `50` | top-N репо crawl/topic |
| `SNAPSHOT_RETENTION_DAYS` | no | `14` | сколько хранить time-series |
| `VELOCITY_THRESHOLD` | no | `2.0` | alert когда score ≥ это |
| `MIN_STARS_FOR_ALERT` | no | `50` | игнор крошечных репо |
| `PORT` | no | `8896` | uvicorn listen |

## API

| Метод | Path | Описание |
|---|---|---|
| GET | `/api/health` | service status + version + token configured flags |
| GET | `/api/topics` | список зарегистрированных topics |
| POST | `/api/topics` | `{"topic":"langchain"}` → upsert + initial crawl |
| GET | `/api/feed/{topic}?limit=20` | top hot репо по velocity |
| POST | `/api/subscribe` | `{"telegram_chat_id":123,"topics":["mcp","agents"]}` |
| DELETE | `/api/subscribe/{chat_id}` | отписаться |
| GET | `/` | dashboard |

OpenAPI: `/docs`.

## Архитектура

```
src/gitsignal/
├── api/            # FastAPI controllers (health, topics, feed, subscribe)
├── core/           # config, database (aiosqlite + WAL)
├── schemas/        # pydantic DTOs
├── services/
│   ├── github.py        # GitHub REST client
│   ├── crawler.py       # APScheduler tick → snapshot tables
│   ├── velocity.py      # rolling-window calc
│   ├── feed.py          # feed builder из snapshots
│   ├── alerts.py        # threshold filter + dispatch
│   └── telegram_bot.py  # sendMessage + dedup via alerts table
├── static/index.html    # dashboard (vanilla JS)
└── main.py              # app factory + APScheduler lifespan
```

### Tables (aiosqlite)

- `topics` — anonymous crawl registry
- `repo_snapshots` — time-series `(repo_full_name, ts, stars, forks, ...)` с retention
- `subscribers` — `(telegram_chat_id, topics_csv)`
- `alerts` — sent log для dedup (no double-alert per repo per 24h)

### Velocity formula

```
v24h     = stars(now) − stars(now − 24h)
b24h     = (stars(now) − stars(now − 7d)) / 7
score    = v24h / max(b24h, 0.5)
```

Floor 0.5 защищает от div-by-zero pump на новых репо. `score >= 2.0` = двукратное ускорение vs обычного → шлём alert.

## Privacy

- Watchlist topics — общие/анонимные (нет user accounts)
- Telegram chat_id — единственное "user data", хранится только если юзер сам подпишется
- Дашборд stateless, всё рендерится из публичных API
- Никаких raw GitHub tokens юзеров — наш server-side `GITHUB_TOKEN` для crawl

## Экономика

| Tier | $/мес | Лимит | LTV @ 8mo |
|---|---|---|---|
| Free | 0 | 5 topics, web only, daily refresh | $0 (lead-gen) |
| Pro | 9 | unlimited topics, Telegram realtime | $72 |
| Team | 29 | 5 seats, shared topics, Slack/Discord | $232 |
| VC | 99 | velocity export CSV, founder contact aggregation | $792 |

**Cost:** GitHub API free, hosting $20/мес VPS на single-tenant. Margin **~95%**.

**LTV/CAC:** at $9 plan + $25 CAC (Show HN + organic Twitter) → **2.9x**. Скромно но distrib органический → масштабируемо.

## TAM / SAM / SOM

- **TAM:** ≈4M активных GitHub разработчиков + 100K рекрутеров + 5K VC analysts → $5M/y ARR (ARPU $5/мес)
- **SAM:** англоязычный сегмент с 2+ year dev experience: **$1.5M/y**
- **SOM (24mo):** 10K free MAU → 4% paid → 400 × $9/мес = **$43K ARR**

## Сравнение с существующим

| Tool | Что делает | Чего нет |
|---|---|---|
| [Trendshift](https://trendshift.io) | архив `/trending`, language stats | нет alerts, нет early-velocity |
| [star-history.com](https://star-history.com) | график прошлых звёзд | реактивный, нет watchlist |
| [git-velocity](https://github.com/ibarsi/git-velocity) | CLI commit-velocity per repo | один репо, нет cross-repo radar |
| [github.com/trending](https://github.com/trending) | официальный лидерборд | only после факта popularity |
| [Paradox Intelligence](https://www.paradoxintelligence.com) | B2B GitHub adoption analytics для VC | $$$ enterprise, не для devs |

**GitSignal differentiation:** real-time push-alerts на early-velocity (24h vs 7d baseline), per-user topic watchlist, dev-friendly pricing.

## Risks

| Риск | Митигация |
|---|---|
| GitHub API rate-limit при росте | OAuth юзера в Pro tier — у каждого свой 5000 req/h |
| Velocity false-positives (бот-stars) | filter: contributor diversity check (план для v0.2) |
| GitHub сделает то же | small enough угол что Microsoft/GitHub не будут париться |
| Telegram заблокирует mass-send | per-chat rate limit + dedup через alerts таблицу |

## License

MIT.
