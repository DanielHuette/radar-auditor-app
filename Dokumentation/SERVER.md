# Server: running RadarAuditor on the Hostinger server

German version: [SERVER.de.md](SERVER.de.md)

Every check, analysis, report and optimisation runs in the worker's Docker container on the rented Hostinger server (Ubuntu). The self-hosted Supabase with the database and file storage runs on the same server. Audits are started and viewed in the company's customer management and cockpit; neither belongs to this repository. How to set up the services and keys is in [SETUP.md](SETUP.md).

## 1. What runs on the server

| Part | Where | What for |
|---|---|---|
| Folder `/opt/radarauditor` | server | program files, `docker-compose.yml`, `docker-compose.server.yml`, `.env` |
| Container `radarauditor-worker-1` | Compose project `radarauditor`, service `worker`, image `radarauditor-worker:latest` | takes jobs from the database and works them off |
| Service `login` | only when needed (profile `login`) | visible browser for the one-time login |
| Docker network `supabase_default` | server | connects the worker with Supabase |
| Supabase | containers `supabase-db`, `supabase-rest`, `supabase-auth`, `supabase-storage`, `supabase-studio` and more, reached through `supabase-envoy` | database, file storage, job queue |

The image holds Python 3.12, uv, Node 24, Claude Code, Playwright Chromium and, for the login, Xvfb with noVNC. Inside the container the user `radar` (UID 1000) does the work.

## 2. Folder and `.env`

Everything lives in `/opt/radarauditor`. The `.env` there is made from `.env.example`:

```
cd /opt/radarauditor
cp .env.example .env
chmod 600 .env
```

The `.env` holds keys. It stays on the server, never goes into the repository and is never copied into a message.

The main lines:

| Variable | What goes in |
|---|---|
| `SUPABASE_URL` | `http://supabase-envoy:8000`, the address of the Supabase gateway on the Docker network |
| `SUPABASE_SERVICE_KEY` | the public key (anon) of the self-hosted Supabase |
| `SUPABASE_ROLE_TOKEN` | the signed token of the role `radar_worker` ([SETUP.md](SETUP.md) section 1) |
| `GOOGLE_API_KEY` | key for PageSpeed Insights and Places API (New); required |
| `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` | DataForSEO access |
| `APIFY_TOKEN` | Apify access |
| `OPENAI_API_KEY` | optional, fallback route for ChatGPT |
| `ANTHROPIC_API_KEY` | key from the Anthropic Console for Claude Code in the container |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | only for audits with customer access |
| `NTFY_SERVER`, `NTFY_TOPIC`, `NTFY_TOKEN` | optional, notice to the phone; an empty `NTFY_TOPIC` switches it off |
| `EVENT_ENDPOINT` | receiving address of the customer management for events; empty switches delivery off |

`.env.example` explains every other line; left empty, the program default applies. The Compose files set these values in the container themselves, whatever the `.env` says: `BROWSER_PROFILE_DIR=/data/browser-profile`, `RADAR_WORK_DIR=/data/work`, `ANALYSIS_PROJECT_DIR=/project`, `CLAUDE_CONFIG_DIR=/home/radar/.claude` and on the server `REPORT_DIR=/data/work/berichte`.

**Shortcut on the RepoCity server.** The program `/opt/betrieb/radar_zugang.py` fills the `.env` and starts the worker:

```
sudo python3 /opt/betrieb/radar_zugang.py
```

It sets `SUPABASE_URL` to `http://supabase-envoy:8000`, takes the public key from the Supabase settings, creates the token of the role `radar_worker` once, fetches the Anthropic key from the Supabase vault (entry `anthropic_api_key`) and asks for the Google, DataForSEO, Apify and OpenAI keys without showing them. Enter alone keeps a stored value. Then it starts the service `worker`.

## 3. Starting

In the folder `/opt/radarauditor`:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
```

`docker-compose.server.yml` attaches `worker` and `login` to the existing network `supabase_default`; through it the worker reaches `supabase-envoy`. Supabase creates that network; if it is missing, the start stops with a message.

The first build takes a few minutes (Chromium, Claude Code, Python packages). The container starts by itself after a server restart (`restart: always`).

All following commands run in `/opt/radarauditor`.

## 4. Volumes and project folder

| What | In the container | Content |
|---|---|---|
| Volume `radarauditor_browser-profile` | `/data/browser-profile` | cookies and logins of the server browser |
| Volume `radarauditor_work` | `/data/work` | hand-off folders of running jobs, finished reports before upload (`/data/work/berichte`), heartbeat file |
| Project folder `/opt/radarauditor` | `/project` | working folder of Claude Code with `.claude/commands`, `skills/` and `SKILL.md` |

The project folder comes in through `PROJECT_DIR`; without it, it is the folder you start the Compose command in. Because reports are made in `/data/work/berichte` on the server, the container user does not need write access to the project folder.

## 5. State and log

```
docker ps --filter name=radarauditor
docker compose -f docker-compose.yml -f docker-compose.server.yml logs -f worker
```

`docker ps` shows `radarauditor-worker-1` first with `(health: starting)`, then with `(healthy)`. The health check in the image runs `radarauditor worker alive` every minute. It fails when the worker has stored no heartbeat for three minutes; Docker then shows `(unhealthy)` and the log names the reason.

After the start the log says `Worker started, polling every 15 seconds`. Ctrl+C leaves the log; the worker keeps running.

The raw heartbeat values are in the database:

```sql
select value from settings where key = 'worker_heartbeat';
```

Under `capabilities` you find `chromium`, `claude_cli`, `claude_logged_in`, `browser_profile` and `analysis_available`. When all are `true`, the worker is fully ready. The customer management and the cockpit show the same heartbeat.

You run program commands inside the running container, for example:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml exec worker radarauditor health
docker compose -f docker-compose.yml -f docker-compose.server.yml exec worker radarauditor audit status <audit>
```

## 6. Claude Code in the container

Claude Code is installed in the image and logs in with the key from the Anthropic Console (`ANTHROPIC_API_KEY`). Costs are drawn from the Console credit; `ANTHROPIC_EUR_PER_USD` converts them to euros. The program calls Claude Code for the analysis (`/auswerten`), optimisation (`/optimieren`), draft replies to reviews (`/antworten`), the verdict in the quality audit (`/qualitaet-auswerten`), the audit manager (`/audit-begleiten`), the control agent, the repair agent and the questions to Claude in the Claude area.

Check:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml exec worker claude auth status
```

The answer shows `"loggedIn": true` and `"authMethod": "api_key"`. Every ten minutes the worker sends a short probe to Claude Code. If it does not answer, the worker takes no new audits; the log then says `No new audits while Claude Code is unavailable: …`.

## 7. One-time login in the server browser

The worker reads some pages (ChatGPT, Google) in a persistent Chromium profile. You log in once in a visible copy of exactly this browser. The picture comes through noVNC on `127.0.0.1:6080` and can only be reached through an SSH tunnel.

1. **On your PC** open a terminal, start the tunnel and leave it open:

   ```
   ssh -L 6080:127.0.0.1:6080 <user>@<server>
   ```
2. **On the server** stop the worker, because both use the same profile, and start the login browser:

   ```
   cd /opt/radarauditor
   docker compose -f docker-compose.yml -f docker-compose.server.yml stop worker
   docker compose -f docker-compose.yml -f docker-compose.server.yml --profile login run --rm --service-ports login
   ```

   It prints `Browser ready: open http://localhost:6080/vnc.html through the SSH tunnel.`
3. **On your PC** open http://localhost:6080/vnc.html and click **Connect**. A Chromium window with two tabs appears:
   - **chatgpt.com**: log in with the OpenAI account.
   - **google.de**: log in with the Google account. Google may ask on your phone because the server is a new device; confirm it.
4. **Close the Chromium window.** The server terminal says `Browser closed, profile saved in /data/browser-profile.` and the login container ends.
5. **Start the worker again** and close the tunnel:

   ```
   docker compose -f docker-compose.yml -f docker-compose.server.yml start worker
   ```

The login is kept in the volume `radarauditor_browser-profile` and survives restarts and updates. Repeat it only when a check reports that a page asks for a login.

## 8. Applying database changes

The database changes are in `supabase/migrations/`, numbered `001` to `034`. Some numbers do not exist (008, 026 to 029). They run in order against the database of the self-hosted Supabase. From `006` on they need the tables of the customer management (schema `crm`) in the same database; if they are missing, `006` stops with a clear message. Apply each file only once.

1. **Stop the worker** so it does not work with tables that are changing:

   ```
   docker compose -f docker-compose.yml -f docker-compose.server.yml stop worker
   ```
2. **Apply the new file** with `psql` in the container `supabase-db`:

   ```
   docker exec -i supabase-db psql -U postgres -d postgres -v ON_ERROR_STOP=1 < supabase/migrations/034_kunden_aus_kundenverwaltung.sql
   ```

   Each file prints lines such as `ALTER TABLE`, `CREATE FUNCTION` or `DO`. An `ERROR:` stops it and names the reason. Apply several files one after the other in number order. Alternatively, paste the content into the **SQL Editor** of Supabase Studio and click **Run**.
3. **Rebuild and start the worker** with the program version that matches the database (section 3).

## 9. Updating

1. Bring the new program version into `/opt/radarauditor`. The `.env` there stays and is not overwritten.
2. If the new version brings a new file in `supabase/migrations/`, apply it as in section 8.
3. Rebuild and start:

   ```
   cd /opt/radarauditor
   docker compose -f docker-compose.yml -f docker-compose.server.yml build --pull --no-cache
   docker compose -f docker-compose.yml -f docker-compose.server.yml up -d
   docker image prune -f
   ```

`--no-cache` also fetches the newest Claude Code. For a fixed Claude Code version build with `--build-arg CLAUDE_CODE_VERSION=<version>`. Browser profile and hand-off folder stay in their volumes.

## 10. Backups

| Volume | Content | Back up |
|---|---|---|
| `radarauditor_browser-profile` | cookies and logins of ChatGPT and Google | yes, saves section 7 |
| `radarauditor_work` | hand-off folders of running jobs, temporary only | no |

All business data (customers, audits, results, reports) live in the database and file storage of the self-hosted Supabase, not in the worker's volumes. Back up the `.env` separately and keep it as safe as a password.

Back up the browser profile with the worker stopped so it is complete:

```
mkdir -p ~/backups
docker compose -f docker-compose.yml -f docker-compose.server.yml stop worker
docker run --rm -v radarauditor_browser-profile:/volume:ro -v ~/backups:/backup debian:bookworm-slim \
  tar czf /backup/browser-profile-$(date +%F).tar.gz -C /volume .
docker compose -f docker-compose.yml -f docker-compose.server.yml start worker
chmod 600 ~/backups/*.tar.gz
```

The archive holds logins: keep it as safe as a password. Restoring:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml up --no-start
docker run --rm -v radarauditor_browser-profile:/volume -v ~/backups:/backup debian:bookworm-slim \
  sh -c "tar xzf /backup/browser-profile-<date>.tar.gz -C /volume && chown -R 1000:1000 /volume"
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d
```

## 11. When something does not work

| What you see | Reason and fix |
|---|---|
| `docker ps` shows `(unhealthy)` | no heartbeat for three minutes; the log names the reason (Supabase unreachable, wrong key, wrong token) |
| Log: `missing environment variables: …` | the named line in the `.env` is empty; fill it in and restart with `up -d` |
| Start stops: network `supabase_default` missing | Supabase is not running; start Supabase first |
| Log: `No new audits while Claude Code is unavailable` | `ANTHROPIC_API_KEY` is missing or invalid, or the Anthropic Console credit is used up; check `claude auth status` (section 6) |
| Login container: `error: no Playwright Chromium` | the image build was interrupted; rebuild with `build --no-cache` |
| http://localhost:6080 does not load | the SSH tunnel from section 7 is not open, or the login container is not running |

Questions: kontakt@repocity.io
