# RepoCity RadarAuditor

German version: [README.de.md](README.de.md)

RadarAuditor checks how easily a local business is found online. It looks at Google, Google Maps, Bing and Copilot, Apple, Gelbe Seiten and Das Örtliche and AI assistants such as ChatGPT and Claude. It scores the result against a fixed check catalogue, describes the findings in plain language and produces the sales report, the quote and the monthly before-after report.

There are two kinds of audit:

| Audit | Check catalogue | Scope |
|---|---|---|
| Visibility (`visibility`) | `config/pruefkatalog.yaml` | 72 checks in 7 areas: Google 32, Bing and Copilot 22, Apple 1, ChatGPT 5, Claude 4, Gelbe Seiten and Das Örtliche 2, paid visibility 6. 40 of them belong to the quick check. |
| Quality of a website (`quality`) | `config/qualitaetskatalog.yaml` | 35 checks in 4 areas: accessibility 22, legal information 5, structure of the start page 5, trust 3. |

## Division of work

| Part | Owns |
|---|---|
| RadarAuditor | checks, evaluation, reports, quotes and other documents, optimisation of website and Google profile, customer search |
| Kundenverwaltung (customer management) | customers and their status, sending mails, orders, subscriptions, invoices and payments, monthly audit dates |

The Kundenverwaltung queues the monthly audit of a subscription (`public.queue_monthly_audit`). The RadarAuditor then writes the before-after report. When the last change of an order is done, the database writes the event `optimization.finished`. The Kundenverwaltung then completes the order.

## Operation on the server

Everything runs on a rented Ubuntu server at Hostinger.

| Part | Where it runs | Purpose |
|---|---|---|
| `src/radarauditor/` | Docker container `radarauditor-worker-1` (service `worker`) | collects data, scores checks, renders reports and documents. Signs in to the database as role `radar_worker`, which has only the rights it needs. |
| service `login` | same image, started only when needed | browser for the one-time sign-ins in the server browser, through an SSH tunnel on `127.0.0.1:6080` |
| `.claude/` and `skills/` | Claude Code in the worker container | evaluation, optimisation, reply drafts, verdict of the quality audit (see below) |
| `supabase/migrations/` | Supabase, self-hosted on the same server | database, file storage, job queue. The worker reaches Supabase in the Docker network `supabase_default` at `http://supabase-envoy:8000`. |

Start in the folder `/opt/radarauditor`:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
```

The container restarts by itself after a crash. Every minute it checks with `radarauditor worker alive` whether the worker is still working.

## Operation by people

RadarAuditor has no user interface of its own. It is operated through two company programs on the same server. Both are reachable only in the private network and are not part of this repository.

| Program | What you do there |
|---|---|
| Kundenverwaltung, area Audits | start an audit (`public.start_field_audit`), overview, jobs, check results, enter answers of the quality audit, set the monthly cap of the measuring services, request documents |
| Cockpit, radar overview | worker heartbeat, costs, estimates, events, customer list, take over a customer from the Kundenverwaltung, start an audit (`public.queue_field_audit`) |
| Command line in the container | `docker compose exec worker radarauditor …` (see Commands) |

If wanted, the worker sends short notices to the phone through ntfy: audit started, finished with verdict and points, failed with reason. The notices contain text only.

## Where Claude Code works

Claude Code runs in the worker container. It signs in with the Anthropic Console key of the server (`ANTHROPIC_API_KEY`). The costs are taken from the Console credit.

| Call | Purpose |
|---|---|
| `/auswerten <folder>` | findings, fixes and report texts of an audit (job `analyse`) |
| `/optimieren <folder>` | optimisation drafts and monthly service (job `optimize`) |
| `/antworten <folder>` | reply drafts for reviews |
| `/qualitaet-auswerten <folder>` | verdict of the quality audit |
| `/audit-begleiten <audit>` | audit manager: carries an audit from collecting to the report |
| control agent | checks every measured check on three points: collected, data, evaluation |
| repair agent | takes over failed parts of an audit (job `repair`) |
| questions to Claude | in the area Claude, Claude itself is asked, one separate run per question |
| heartbeat | short probe every 10 minutes. Without an answer the worker takes no new collect jobs. |

## Documentation

| Document | Content |
|---|---|
| [Operating manual](Dokumentation/BETRIEBSANLEITUNG.md) ([Deutsch](Dokumentation/BETRIEBSANLEITUNG.de.md)) | an audit step by step, quote, optimisation and before-after report |
| [Setup](Dokumentation/SETUP.md) ([Deutsch](Dokumentation/SETUP.de.md)) | services, keys, `.env`, business data |
| [Server](Dokumentation/SERVER.md) ([Deutsch](Dokumentation/SERVER.de.md)) | operation on the Hostinger server: Docker, `.env`, migrations, one-time sign-ins, updates, backups |
| [Architecture](Dokumentation/ARCHITEKTUR.md) ([Deutsch](Dokumentation/ARCHITEKTUR.de.md)) | parts, data flow, customer search and monthly service, hand-off to Claude Code, limits |
| [Contact ways](Dokumentation/KONTAKTWEGE.md) ([Deutsch](Dokumentation/KONTAKTWEGE.de.md)) | which first approach of the customer search is lawful, with sources |
| [Audit flow](Dokumentation/audit_ablauf.md) (Deutsch) | the steps of an audit at a glance |
| [Data protection](Dokumentation/datenschutz/) (Deutsch) | record of processing activities, addition to the privacy policy, draft data processing agreement |

## Commands

On the server in the folder `/opt/radarauditor`:

```
docker compose exec worker radarauditor --help
```

| Command | Does |
|---|---|
| `docker compose exec worker radarauditor health` | checks the settings and the Supabase connection |
| `docker compose exec worker radarauditor worker run` | runs the job loop (the container does this by itself) |
| `docker compose exec worker radarauditor worker alive` | checks whether the worker gave a heartbeat in the last three minutes |
| `docker compose exec worker radarauditor audit run <customer> [--with-access]` | creates an audit for a customer and queues collection |
| `docker compose exec worker radarauditor audit run-jobs <audit> [--retry-failed]` | works through the due jobs of one audit one after the other |
| `docker compose exec worker radarauditor audit status <audit>` | shows the status of an audit and its jobs |
| `docker compose exec worker radarauditor audit events <audit> [--problems]` | lists the events of an audit, with `--problems` only the problems |
| `docker compose exec worker radarauditor audit inspect <audit>` | shows what the analysis and the report contain, to find gaps |
| `docker compose exec worker radarauditor audit note <audit> <text> [--problem]` | writes a note of the audit manager into the events |
| `docker compose exec worker radarauditor audit conclude <audit> <text> --verdict ok\|incomplete\|failed` | writes the final verdict of the audit manager |
| `docker compose exec worker radarauditor audit step <audit> <step>` | shows the stored state of one measuring step |
| `docker compose exec worker radarauditor audit raw <audit> [<name>]` | lists the stored raw answers or prints one of them |
| `docker compose exec worker radarauditor audit rerun-step <audit> <step> [--change <text>]` | runs a failed measuring step again |
| `docker compose exec worker radarauditor jobs pull` | writes waiting analysis jobs to the work folder for Claude Code |
| `docker compose exec worker radarauditor jobs push` | uploads finished analyses from the work folder |
| `docker compose exec worker radarauditor report sales <audit>` | renders the sales report PDF |
| `docker compose exec worker radarauditor report monthly <audit>` | renders the before-after report PDF |
| `docker compose exec worker radarauditor document build <kind> <customer> <data.json>` | renders a document, for example a quote, service description, contract or proof of service |
| `docker compose exec worker radarauditor google auth [--manual]` | grants the Google authorisation once for audits with customer access |
| `docker compose exec worker radarauditor social check <website> [--name <name>]` | finds the social media accounts of a website and reads their figures |
| `docker compose exec worker radarauditor bing compare <phrase> …` | compares the Bing results of the server browser and DataForSEO |
| `docker compose exec worker radarauditor keywords import <customer> <file.csv> [--nationwide]` | stores search phrases from a Google Ads Keyword Planner export |
| `docker compose --profile login up login` | starts the browser for the one-time sign-ins |

For work on the code on your own computer: `uv sync --all-extras`, then `uv run radarauditor …`.

## An audit from start to end

Details: [operating manual](Dokumentation/BETRIEBSANLEITUNG.md).

1. An audit is started in the Kundenverwaltung or in the Cockpit. The database creates a collect job for it.
2. The worker picks up the job. When the audit manager is on, Claude Code carries the audit to the end with `/audit-begleiten`.
3. Before the first paid request the worker estimates the costs and compares them with the credit and the monthly cap.
4. The worker collects the data: website, Google, Maps, Bing, Apple Maps, Gelbe Seiten, Das Örtliche and the answers of the AI assistants.
5. It scores every check against the check catalogue. The control agent checks every measured check again.
6. Claude Code writes findings, fixes and report texts with `/auswerten`.
7. The worker renders the report as PDF and stores it in the file storage.
8. Results, report and events are then shown in the Kundenverwaltung and in the Cockpit.

## Contact

RepoCity · Daniel Hütte · Münster · kontakt@repocity.io
