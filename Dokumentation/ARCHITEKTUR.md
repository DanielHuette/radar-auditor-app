# Architecture

German version: [ARCHITEKTUR.de.md](ARCHITEKTUR.de.md)

## Parts and data flow
**Context:** How worker, database, Claude Code and the operating programs work together on the Hostinger server. | **Input:** Website address, kind of audit and choice of checks. | **Output:** Check results, evaluation, report, recommendation, documents.

Everything runs on a rented Hostinger server (Ubuntu). The worker is a Docker container. The database is a self-hosted Supabase on the same server. People operate the system through two programs of the company (customer management and Cockpit) and through the command line. Neither program is part of this repository; both are reachable only in the private network.

```
Hostinger server
┌──────────────────────────────────────────────────────────────────────────────┐
│ Customer management ─┐  start audit, check results, request documents        │
│ Cockpit ─────────────┼─► Supabase, self-hosted (gateway supabase-envoy:8000,  │
│                      │   Docker network supabase_default)                     │
│                      │   database · file storage · job queue                  │
│                      │          ▲                         │                    │
│                      │          │ results, events         │ realtime signal,   │
│                      │          │                         ▼ poll every 15 s    │
│ Command line ────────┴──► Worker container radarauditor-worker-1              │
│ (docker compose exec          Python program radarauditor, server browser,    │
│  worker radarauditor …)       Claude Code with the Console key                │
└──────────────────────────────────────────────┬───────────────────────────────┘
                                               ▼
   business website · PageSpeed · Places · DataForSEO · Apify · OpenAI · Anthropic · ntfy (optional)
```

| Part | Folder | Runs where | What it does |
|---|---|---|---|
| Worker | `src/radarauditor/jobs/` | container `radarauditor-worker-1` (Compose project `radarauditor`, service `worker`) | takes jobs from the queue: `collect`, `score`, `analyse`, `report`, `serp_retry`, `repair`, `optimize`, `apply`; writes a heartbeat; while idle runs customer search, documents and event delivery |
| Collectors | `src/radarauditor/collectors/` | worker container | identifies business, address, phone, industry and search terms from the website (`identify.py`); reads the website (up to 60 pages); PageSpeed Insights; Google profile (Places API, then DataForSEO, then Google Maps in the browser); map searches and map grid through DataForSEO; Google search (DataForSEO, Apify, browser); Bing in the browser; image search through Apify; Apple Maps and Bing Maps through Apify; Gelbe Seiten through Google search, Das Örtliche directly; social networks; links and search data through DataForSEO; ads on Google and Meta; AI assistants (see below); with customer access the customer's Google accounts |
| AI assistants | `src/radarauditor/collectors/assistants.py` | worker container | ChatGPT through DataForSEO, then ChatGPT in the browser, then the OpenAI API; Gemini, Google AI mode and Copilot through DataForSEO; Claude through Claude Code |
| Scoring | `src/radarauditor/scoring/`, `config/pruefkatalog.yaml` | worker container | 72 checks in 7 areas (Google 32, Bing and Copilot 22, Apple 1, ChatGPT 5, Claude 4, Gelbe Seiten and Das Örtliche 2, paid visibility 6); per check passed, partial, failed or not measurable; points per area and in total |
| Quality | `src/radarauditor/quality/`, `config/qualitaetskatalog.yaml`, `config/axe/` | worker container | quality audit of a website: 35 checks in 4 areas (accessibility 22, mandatory information 5, structure of the home page 5, trust 3) |
| Control | `src/radarauditor/jobs/control_agent.py`, `control_run.py` | worker container | control agent: three verdicts per measured check before the evaluation starts |
| Audit manager | `src/radarauditor/jobs/audit_manager.py`, `.claude/commands/audit-begleiten.md` | worker container | leads every audit from collecting to the report and writes a verdict |
| Repair | `src/radarauditor/jobs/repair.py`, `repair_agent.py`, `SKILL.md` | worker container | job `repair`: takes over failed measuring steps |
| Reporting | `src/radarauditor/reporting/`, `templates/report/` | worker container | sales report and recommendation, before-after report, quality report as PDF |
| Documents | `src/radarauditor/documents/` | worker container | audit report with quote, quote, service description, contract, proof of service, review card, directory entries, reply drafts for reviews as PDF; invoices are written by the customer management |
| Customer search | `src/radarauditor/prospects/` | worker container | list of possible customers for a trade and a city |
| Optimisation | `src/radarauditor/optimization/` | worker container | optimisation drafts and monthly service (`optimize`); transfers approved changes to a WordPress website or the Google profile (`apply`) |
| Events | `src/radarauditor/feedback/`, `src/radarauditor/integrations/events.py` | worker container | events per audit in `audit_events`; notices through ntfy when `NTFY_TOPIC` is set; events such as "report ready" to the customer management when `EVENT_ENDPOINT` is set |
| Analysis | `.claude/commands/`, `skills/radar-auswerter/`, `skills/radar-optimierer/` | Claude Code in the worker container | findings, fixes, report texts, optimisation drafts, reply drafts, verdict in the quality audit |
| Sign-in to the server browser | service `login` (profile `login`), `scripts/browser_login.sh` | own container, only on `127.0.0.1:6080` through an SSH tunnel | screen in the browser (noVNC) to sign in once in the server browser |
| Database | `supabase/migrations/` (001 to 034) | self-hosted Supabase on the server | tables, access policies, private buckets (`raw`, `reports`, `documents`); own role `radar_worker` with only the rights it needs (migration 031); kind of audit and table `quality_answers` (migration 033); customer list and import from the customer management (migration 034) |

### Operation in the container

| Item | Value |
|---|---|
| Start | in the folder `/opt/radarauditor`: `docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build` |
| Network | `docker-compose.server.yml` attaches `worker` and `login` to the Docker network `supabase_default`; the worker reaches Supabase at `SUPABASE_URL=http://supabase-envoy:8000` |
| Sign-in to Supabase | `SUPABASE_SERVICE_KEY` (anon key) and `SUPABASE_ROLE_TOKEN` for the role `radar_worker` |
| Storage | volume `radarauditor_browser-profile` → `/data/browser-profile`, volume `radarauditor_work` → `/data/work`; reports under `REPORT_DIR=/data/work/berichte` |
| Project folder | `/opt/radarauditor` → `/project` (`ANALYSIS_PROJECT_DIR`); holds `.claude/commands`, `skills/` and `SKILL.md` |
| Health | `radarauditor worker alive` every 60 seconds; `restart: always` |
| Image content | Python 3.12, uv, Node 24, Claude Code, Playwright Chromium, Xvfb and noVNC; user `radar` (UID 1000); `CLAUDE_CONFIG_DIR=/home/radar/.claude` |

### Operation by people

| Way | What you do there |
|---|---|
| Customer management, area Audits | start an audit (`public.start_field_audit`), overview, jobs, check results, answers in the quality audit, monthly cap of the measuring services (settings key `sources`), request documents (row in `documents`) |
| Cockpit, radar overview | heartbeat of the worker, costs, cost estimates, events, customer list (`public.radar_kundenliste`), import a customer from the customer management (`public.radar_kunde_aus_crm`), start an audit (`public.queue_field_audit`) |
| Command line | `docker compose exec worker radarauditor <command>`: `health`, `worker run`, `worker alive`, `audit run <customer> [--with-access]`, `audit run-jobs <audit> [--retry-failed]`, `audit status`, `audit events [--problems]`, `audit inspect`, `audit note`, `audit conclude`, `audit step`, `audit raw`, `audit rerun-step`, `jobs pull`, `jobs push`, `report sales`, `report monthly`, `document build <kind> <customer> <data.json>`, `google auth [--manual]`, `social check`, `bing compare`, `keywords import` |

## Audit lifecycle
**Context:** From the start to the report, kind `visibility`. | **Input:** Website address and choice of checks. | **Output:** Check results, evaluation, report and recommendation as PDF.

| Step | Who | Result |
|---|---|---|
| 1 | the customer management calls `public.start_field_audit` with website, switched-off checks and kind of audit; the Cockpit calls `public.queue_field_audit` for a known customer; `radarauditor audit run <customer> [--with-access]` starts from the command line; `public.queue_monthly_audit` creates the monthly audit of a subscription (purpose `monthly`) | customer found by the website host or created; `link_crm_customer` links it to the customer management; audit `requested` with `audits.disabled_checks`, job `collect` |
| 2 | Audit manager | a realtime signal on new jobs in `jobs` wakes it; it works off the audit's jobs with `radarauditor audit run-jobs` |
| 3 | Worker, job `collect` | if a database change is missing, the audit halts with a German message; `identify.py` fills in missing values (first source wins: JSON-LD of the home page, legal notice, footer contact data, Places text search); no city found fails the audit at once; cost estimate in `audit_estimates`, not covered means no start; one probe call per paid route; all measurements; every raw answer in bucket `raw`; `raw.json` with the sources of the values, rankings in `rankings`; audit `collected`, job `score`; if a measuring step failed, job `repair` comes first |
| 4 | Worker, job `score` | `check_results` per check with potential points; switched-off checks as `skipped` without weight; audit `controlling` |
| 5 | Control agent | three verdicts per measured check; then audit `awaiting_analysis`, job `analyse` |
| 6 | Worker with Claude Code `/auswerten <folder>` | findings in `findings`, texts and `auswertung.json` in bucket `raw`, audit `analysed`, job `report` |
| 7 | Worker, job `report` | sales report and recommendation (`Auswertung_<site>.pdf`, `Empfehlung_<site>.pdf`), for a monthly audit with an earlier audit the before-after report; bucket `reports` and `REPORT_DIR`; audit `reported`, event `audit.reported` |
| 8 | Audit manager | checks the result with `radarauditor audit inspect` and writes its verdict (`ok`, `incomplete` or `failed`) with `radarauditor audit conclude`; ntfy notice when set up |
| 9 | Customer management and Cockpit | show check results, events, costs and report |

A failing job is retried up to three times; then job and audit are `failed` with the error text. Exceptions: `repair` and `analyse` come back later, `serp_retry` has its own waiting times.

## Quality audit
**Context:** Checks the quality of a website, kind `quality` (migration 033). | **Input:** Website address. | **Output:** Quality report as PDF.

| Step | Who | Result |
|---|---|---|
| Start | as for the visibility audit, with `p_audit_type` = `quality` | audit with `audit_type` `quality`, job `collect` |
| Collect | Worker (`quality/collect.py`) | opens pages in the browser, one representative page per page template; axe-core from `config/axe/` checks accessibility; captures of the pages on computer and phone; everything in bucket `raw` (`qualitaet.json`) |
| Verdict | Claude Code `/qualitaet-auswerten <folder>` | verdicts for the checks a person would have to judge (q17, q18, q19, q20, s5, t3) in `qualitaet_urteile.json` |
| Answers by hand | Customer management | answers `ja`, `nein` or `nicht_pruefbar` in `quality_answers` |
| Score | Worker | `check_results` per check |
| Report | Worker | template `templates/report/quality.html`, PDF in bucket `reports`, audit `reported` |

## Audit manager, control and repair
**Context:** Who leads, checks and repairs an audit. | **Input:** Running audit. | **Output:** Verdict, controlled checks, repaired measuring steps.

| Part | How it runs |
|---|---|
| Audit manager | switched on with `AUDIT_MANAGER_ENABLED` (default: on). A realtime subscription on new jobs in `jobs` wakes it. For each audit it starts Claude Code with `/audit-begleiten <audit_id>`. Claude Code may only run `radarauditor audit run-jobs`, `status`, `events`, `inspect`, `note` and `conclude`. At the end a verdict is stored as event "Audit-Manager: Ergebnis". With the audit manager off, the worker works off the jobs itself |
| Control agent | runs in the worker for every audit in status `controlling`. It asks Claude Code without tools (model `CONTROL_MODEL`) and gives three verdicts with evidence per measured check: data collected correctly, data correct, scoring correct. Checks that are planned as not measurable (m1, m2, m3, p5, p6, b12, j9) are not controlled. If the control fails, it waits 10, 30, 60 and then 300 seconds each time |
| Repair | if a measuring step fails while collecting (except `ads_google` and `ads_meta`), the worker creates the job `repair`. The repair agent reads `SKILL.md`, gets step and error message and may only use `radarauditor audit status`, `events`, `inspect`, `note`, `step`, `raw` and `rerun-step`. Paid retries are capped at 3 per step. After every 5 attempts of the same step a warning is stored in `audit_events`. If credit is missing, the step waits one hour |

## Division of work and documents
**Context:** What runs besides audits. The RadarAuditor checks, evaluates and creates documents. Customer status, invoices, payments, monthly audit dates and every outgoing mail belong to the customer management. | **Input:** Requests from customer management, Cockpit and command line. | **Output:** PDFs, events.

| Process | Trigger | Who does it | Result |
|---|---|---|---|
| Document | the customer management inserts a row in `documents` (for example `audit_quote`, `review_replies`, `review_card`, `directory_entries`) with `file_path` null; other kinds come from `radarauditor document build` | the worker renders requested documents while idle, when no job is queued | PDF in bucket `documents` |
| Monthly audit | call of `public.queue_monthly_audit` for a customer of the customer management | worker | audit with purpose `monthly`; its report is the before-after report |
| Order finished | the last change of an order leaves `draft`, `approved` and `manual`, and no `optimize` or `apply` job is open | database trigger (migration 013) | event `optimization.finished`; the customer management completes the order |
| Checks and sources | the choice of checks is stored with each audit in `audits.disabled_checks` (empty runs every check); the settings key `sources` sets per source `enabled`, `daily_cap` and optionally `monthly_cost_cap_eur` (shapes and defaults in `src/radarauditor/db/app_settings.py`) | the worker reads the choice when scoring and `sources` at the start of every job | switched-off checks as `skipped` without weight; each external request counted in `source_usage` via `consume_source_quota`; a reached cap makes the affected checks `not_measurable` with reason "Tageslimit erreicht" or "Monatslimit erreicht" |
| Heartbeat | every poll of the queue | worker | settings key `worker_heartbeat`: time, version, capabilities (Chromium, Claude Code and its sign-in, browser profile, `analysis_available` with the German `analysis_reason` when false). `analysis_available` is true when Claude Code answers a short question without tools (`Antworte nur mit OK.`, model `haiku`), checked every 10 minutes. While it is false the worker claims no new `collect` jobs; all other kinds go on. The Cockpit shows the heartbeat |

## Customer search, reply drafts and monthly service
**Context:** Finding new customers, showing reply drafts for reviews, preparing replies and profile care every month of a subscription (migration 016). | **Input:** Trade and city, an analysed audit, a finished monthly audit. | **Output:** Ranked list with reasons and contact ways, PDF of reply drafts, drafts to approve.

| Process | Trigger | Who does it | Result |
|---|---|---|---|
| Customer search | `public.request_prospect_search(trade, city)`; a search of the same trade and city younger than `public.prospect_cache_hours()` (24 hours) or still running is reused | worker before every job claim (`prospects/search.py`): `claim_prospect_search` (first deletes the Places fields of lists older than 24 hours; identifier, link to the customer management and objection mark stay; the pg_cron schedule `radar-prospect-purge` does the same hourly in the database, also while the worker is stopped), up to three pages of the Places API Text Search (`collectors/places.py`, `search_prospects`, every page one request of source `prospect_search` with its own daily and monthly cap), ranking by `config/kundensuche.yaml` (`prospects/assessment.py`), `finish_prospect_search` or `fail_prospect_search` with a German reason | rows in `prospect_results` with reasons, signals and contact ways; objections from `public.advertising_objections` as mark `objected`; `public.add_prospect_to_crm` creates a lead in the customer management (refused on an objection found by name and city, phone number or `place_id`) |
| Reply drafts as PDF | a `documents` row of kind `review_replies` with `data.audit_id` | worker while idle (`documents/review_replies.py`): at most five reviews without a reply from `raw.json`, `claude -p "/antworten <folder>"` may only write `antworten.json`, exactly one reply per review, template `templates/report/review_replies.html` | PDF in bucket `documents`, drafts in `data.replies`, event `document.issued`; nothing goes to Google |
| Monthly service | report of a monthly audit (`purpose` `monthly`) | worker: `public.queue_monthly_service` queues an `optimize` job on the order of the subscription only once its first optimisation is finished (event `optimization.finished`); a run replaces only the open drafts of the same audit; `optimization/prepare.py` also writes `monatsservice.json` (new unanswered reviews since the previous audit, profile facts); `/optimieren` drafts only replies, profile changes and work by hand, never a website change | drafts in `optimization_changes`, event `optimization.drafted` with `purpose`; each change is decided on its own with `decide_change`; no second `optimization.finished` |

Legal situation of the contact ways with sources: [KONTAKTWEGE.md](KONTAKTWEGE.md).

## Hand-off to Claude Code
**Context:** The worker writes no plain-language text; Claude Code does, in the container, signed in with the server's Anthropic Console key (`ANTHROPIC_API_KEY`). Costs come from the Console credit, are converted to euro with `ANTHROPIC_EUR_PER_USD` and booked per audit in `audit_costs`. | **Input:** Folder `work/analyse/<job-id>/`. | **Output:** Findings, texts and verdicts in Supabase.

This is where the program calls Claude Code:

| Call | Purpose |
|---|---|
| `/auswerten <folder>` (job `analyse`, `skills/radar-auswerter`) | findings, fixes, report texts |
| `/optimieren <folder>` (job `optimize`, `skills/radar-optimierer`) | optimisation drafts, monthly service |
| `/antworten <folder>` | reply drafts for reviews (document `review_replies`) |
| `/qualitaet-auswerten <folder>` | verdict in the quality audit |
| `/audit-begleiten <audit_id>` | audit manager |
| Control agent (`CONTROL_MODEL`) | three verdicts per measured check |
| Repair agent (reads `SKILL.md`) | failed measuring steps (job `repair`) |
| Claude as an asked AI assistant (`CLAUDE_MODEL`) | one `claude -p` per question with WebSearch and WebFetch |
| Heartbeat | `Antworte nur mit OK.` every 10 minutes |

Files in the analysis folder:

| File | Direction | Content |
|---|---|---|
| `audit.json` | worker → Claude Code | audit, customer, locations, competitors, keywords |
| `raw.json` | worker → Claude Code | all raw data of the audit |
| `check_results.json` | worker → Claude Code | outcome and measurements per check |
| `katalog.json` | worker → Claude Code | catalogue with customer question and benefit |
| `rankings.json` | worker → Claude Code | positions of this and the previous audit |
| `vorheriges_audit.json` | worker → Claude Code | follow-up audits only: the last audit |
| `findings.json` | Claude Code → worker | one finding per failed or partial check with severity 1 to 3, explanation, customer impact, fix and copyable result (`fix_payload`) |
| `texte.json` | Claude Code → worker | introduction, summary, subscription reason, offer text, talk text (`talk_text`: about five sentences the operator says to the customer word for word), before-after text for follow-ups, post suggestions and review replies |
| `urteile.json` | Claude Code → worker | only when checks wait for a verdict (reason `agent_judgement`): verdict with evidence per check |

`jobs push` validates `findings.json` against the model and the audit's checks (no unknown or duplicate checks, severity 1 to 3), `texte.json` against the text model and `urteile.json` against the waiting checks. A new evaluation without `talk_text` is rejected. Invalid folders stay in `work/analyse/`; valid ones move to `work/erledigt/`.

The worker runs these steps itself for every `analyse` job:

| Step | What happens |
|---|---|
| Prepare | same folder as `jobs pull` |
| Claude Code | `claude -p "/auswerten <folder>" --output-format json --permission-mode dontAsk --no-session-persistence --setting-sources project --strict-mcp-config --tools Read,Glob,Grep,Write --allowedTools Read Glob Grep "Edit(<folder>/findings.json)" "Edit(<folder>/texte.json)" "Edit(<folder>/urteile.json)" --add-dir <folder>` in `ANALYSIS_PROJECT_DIR` (`/project` in the container) with `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`; with `ANALYSIS_MODEL` also `--model`; stopped after `ANALYSIS_TIMEOUT_SECONDS`. Everything except reading and writing these files is denied without asking. The project's commands and skills stay; plugins, servers and `CLAUDE.md` are not loaded |
| Claude as assistant | one run per question, `claude -p "<question>" --output-format json --permission-mode dontAsk --no-session-persistence --setting-sources "" --strict-mcp-config --disable-slash-commands --tools WebSearch,WebFetch --model <CLAUDE_MODEL>` in an empty folder: fresh context, no plugins, servers or skill list; up to `CLAUDE_PARALLEL_QUESTIONS` questions at a time |
| ChatGPT in the browser | second route for ChatGPT when DataForSEO does not answer: a browser of its own with its own profile under `BROWSER_PROFILE_DIR/assistants/<name>` (`BROWSER_CHANNEL`, never signed in); a new chat per question; the duration of each assistant and phase is in `raw.json` under `timings` |
| No answer | Claude Code is the only author of the analysis, there is no substitute. When it is missing, not signed in, out of credit, too slow or writes invalid files, the job is re-queued via `jobs.run_after` after 10 minutes, 30 minutes, 2 hours and then every 6 hours. The audit stays `awaiting_analysis`. The job error holds the German reason ("Claude Code ist nicht installiert", "Claude Code ist nicht mit dem Server-Schlüssel angemeldet", "Das Console-Guthaben von Anthropic ist aufgebraucht", "Claude Code hat nicht rechtzeitig geantwortet", "Claude Code hat mit einem Fehler geantwortet", "Claude Code hat ungültige Dateien geschrieben") |
| Push | same validation and upload as `jobs push`; `auswertung.json` (`path`: `claude_code` from the worker or `manual` from `jobs push`) goes to bucket `raw` at `<audit_id>/auswertung.json` |

Potential per check (stored on `check_results` at scoring time):

| Column | Calculation |
|---|---|
| `potential_points` | total score with this check passed minus today's total score, using the same area weighting as the scoring; 0 for passed, skipped and not measurable checks and for area m |
| `uplift_low`, `uplift_high` | stored as 0; there is no forecast |

## Limits
**Context:** What the system cannot do today. | **Input:** State of 14 December 2026. | **Output:** Honest list for sales and operation.

| Limit | Consequence | Way out |
|---|---|---|
| Google searches can fail on every route, for example on a captcha page or a daily cap | rankings arrive later; the audit is scored without them first | the open searches are retried automatically after 15 minutes, 1 hour, 4 hours and 12 hours (job `serp_retry`), then the audit is re-scored |
| Description, services and attributes of the Google profile (f4, f5, f13) are not delivered by every route | when no route delivers the field, the check reads "not measurable" and does not count | the operator checks them in the profile |
| DataForSEO checks (i1, j5, c12) when DataForSEO is switched off or has reached its cap | "not measurable" with "Tageslimit erreicht" or "Monatslimit erreicht" | raise the cap in the settings key `sources` (customer management); DataForSEO credentials in the environment |
| The Business Profile interfaces need Google's approval of the Cloud project; in publishing status Testing the authorisation ends after seven days | until approved, profile figures (m1) are "not measurable" with a warning | apply once and publish the consent screen, [SETUP.md](SETUP.md), section "Google access for audits with customer access" |
| Without customer access m1, m2, m3, p5 and p6 are planned as not measurable | they do not count | audit with customer access (`radarauditor audit run <customer> --with-access`) |

## Decisions
**Context:** Rules in force. | **Input:** State of 14 December 2026. | **Output:** Requirements.

| Decision | Reason |
|---|---|
| Claude Code in the container, signed in with the server's Anthropic Console key | runs without signing in by hand; costs come from the Console credit and are listed per audit in `audit_costs` |
| DataForSEO as first route for Google search, map search and ChatGPT; Apify, browser and the Places API as further routes | complete audits; spend limited by cost estimate, probe call and monthly cap |
| Supabase self-hosted on the Hostinger server | database and files stay on the company's own server; the worker reaches them in the Docker network `supabase_default` |
| Worker as a container on the Hostinger server | runs with fixed content; restarts by itself after a failure (`restart: always`) and reports its health |
| Own database role `radar_worker` (migration 031) | the worker has only the rights it needs |
| Operation through customer management, Cockpit and command line | no user interface of its own in the RadarAuditor |
| Billing, customer status, monthly audit dates and outgoing mail only in the customer management | one number range and one place for money; the RadarAuditor stays a tool for audits and documents |
| No forecasts | reports show measured values and how many ratable checks stand behind each value |
