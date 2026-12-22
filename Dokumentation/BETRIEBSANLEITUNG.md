# Operating manual RepoCity RadarAuditor

German version: [BETRIEBSANLEITUNG.de.md](BETRIEBSANLEITUNG.de.md)

How you work with RadarAuditor day to day: start an audit, follow its progress, look at the result and the report, request documents, monthly check and monthly service, and what you do on the command line when something is stuck.

These parts work together:

| Part | Where | What it does |
|---|---|---|
| RadarAuditor (worker) | Docker container `radarauditor-worker-1` on the Hostinger server, folder `/opt/radarauditor` | identifies the business from its website, measures, scores, has Claude Code write the analysis, renders reports and documents as PDF |
| Customer management (CRM) | company program on the same server, private network only | area **Audits** (start, view), area **Freigaben** (approvals), customer file with tab **Prüfungen**, optimisation of an order |
| Cockpit | company program on the same server, private network only | page **Sichtbarkeits-Prüfung**: heartbeat of the worker, costs, start an audit for a customer of the customer management |
| Command line | in the container: `docker compose exec worker radarauditor …` | status, events, follow-up work |
| Claude Code | in the container, signed in with the server's Anthropic Console key | writes the analysis, texts and drafts; the worker calls it itself |

Setting up and starting the container is described in [SERVER.md](SERVER.md) and [SETUP.md](SETUP.md). Run all commands below on the server in the folder `/opt/radarauditor`.

## 1. Is the worker running?

1. **Look at the cockpit.** On the page **Sichtbarkeits-Prüfung** the box **Sammler** shows "Online" or "Offline" and the last heartbeat ("Letztes Lebenszeichen vor … · Version …"). The worker writes its heartbeat every 15 seconds; if it is older than two minutes, the cockpit shows "Offline", and new audits wait until the worker is back.
2. **Or ask the container.** `docker ps --filter name=radarauditor` shows the worker as `(healthy)`. Docker checks this every minute with `radarauditor worker alive`; after three minutes without a heartbeat it shows `(unhealthy)`. You see the log with `docker compose logs -f worker`.
3. **If Claude Code cannot analyse right now,** the box **Sammler** shows a red note with the reason, and starting shows "Starten gesperrt: …". What to do then is in [section 11](#11-when-claude-code-does-not-answer).

## 2. Start an audit

There are two kinds: **visibility** ("Sichtbarkeit", catalogue `config/pruefkatalog.yaml`, 72 checks in 7 areas: Google, Bing and Copilot, Apple, ChatGPT, Claude, Gelbe Seiten and Das Örtliche, paid visibility) and **website quality** ("Qualität der Webseite", catalogue `config/qualitaetskatalog.yaml`, 35 checks in 4 areas: accessibility, legal information, structure of the home page, trust). Each kind exists as a quick check and as a full audit.

### In the customer management (area Audits)

1. **Open the area Audits.** At the top it says "Neuen Lauf starten".
2. **Choose what is checked:** "Sichtbarkeit" or "Qualität der Webseite".
3. **Enter the business's website,** for example `meisterbetrieb-muster.de`. You do not enter name, city or trade; RadarAuditor identifies them itself while collecting.
4. **Start the run.** For visibility, **Kurz-Check starten** runs the 40 quick-check checks without cost per run; **Audit starten** runs all 72 with the paid measuring services. For quality, the quick check covers the home page on phone and computer with 26 checks without Claude Code, the audit covers all pages and all 35 checks. Then the page of the run opens.

If it says RadarAuditor has not reported these checks yet, the check catalogue is missing in the database. The worker writes it on every start; starting is only possible once it runs.

### In the cockpit (Sichtbarkeits-Prüfung)

1. **Search the customer in the box "Audit starten".** The list contains the customers of the customer management (database function `public.radar_kundenliste`).
2. **Choose the customer, "Audit starten", then "Ja, starten".** This takes the customer over into RadarAuditor (`public.radar_kunde_aus_crm`) and queues a full visibility audit (`public.queue_field_audit`). The cockpit reports "Audit für … ist eingereiht."

## 3. Follow the progress and view the result

### In the customer management

**Letzte Läufe** in the area Audits lists the last 100 runs with business, kind (Kurz-Check, Audit, Qualitäts-Kurz-Check, Qualitäts-Audit, Monatsprüfung), time, state and points. A click opens the page of the run; its address ends in `/audit/<audit number>`. You need this number on the command line.

On the page of the run (refreshes every 10 seconds while it runs):

- **Stand** with the state (Angefordert, Sammelt Daten, Daten gesammelt, Bewertet, Kontrolle läuft, Wartet auf Auswertung, Ausgewertet, Bericht fertig, Fehlgeschlagen, Angehalten), the points out of 100, the number of checks that could not be measured, and an error text if there is one.
- **Bericht öffnen** once the report is ready.
- **The work steps** with state (wartet, läuft, erledigt, fehlgeschlagen), attempt and "nicht vor …" when a step is repeated later: Daten sammeln, Bewerten, Auswerten mit Claude, Bericht erstellen, Google-Suchen nachholen, Nachmessen.
- **Every check per area** with its result (bestanden, teilweise, nicht bestanden, nicht messbar, übersprungen, trifft nicht zu, nicht vorgesehen) and, for checks not measured, the reason.

In the customer file the tab **Prüfungen** lists all runs of this customer with their report under "Prüfungen im RadarAuditor".

### What happens in the background

1. **Collect.** The worker first estimates the cost of the paid requests (cost estimate) and then measures website, loading time, Google profile, search results, maps, Gelbe Seiten, Das Örtliche, advertising and the AI assistants.
2. **Score.** It scores by the catalogue. The control agent (Claude Code) checks every measured check three times: collected, data, scoring.
3. **Analyse.** Claude Code writes findings, solutions and report texts with `/auswerten`.
4. **Report.** The worker renders the report as PDF and puts it into file storage.

The audit manager (Claude Code with `/audit-begleiten`) accompanies the whole run. It works through the steps with `radarauditor audit run-jobs`, looks at status and events and writes a verdict at the end: Fertig, Unvollständig or Fehlgeschlagen. The repair agent takes over failed parts (step "Nachmessen").

If Google answered a search with a block page, the step "Google-Suchen nachholen" shows up. The worker tries again after 15 minutes, 1 hour, 4 hours and 12 hours and then rescores; you do not need to do anything.

## 4. Heartbeat, costs and verdict in the cockpit

The page **Sichtbarkeits-Prüfung** refreshes every 30 seconds.

- **Sammler:** online or offline, last heartbeat, version, and if so the reason why Claude Code cannot analyse right now.
- **Kosten im Monat je Dienst:** requests, cost and cap per measuring service in the current month, with a bar for how much of the cap is used. The button **DataForSEO aufladen** takes you to your DataForSEO account.
- **The audits per customer** with state, the audit manager's verdict (Fertig, Unvollständig, Fehlgeschlagen) and its reason, the label "Monatsprüfung", the points, the number of failed measurements and the messages of the repair agent.
- **Kosten und Kostenvoranschlag** (expand): the cost estimate before collecting with the assessment "Limits reichen", "Limit reicht nicht" or "Limits nicht geprüft", and below it the actual cost statement per service.

You set the common cap for all measuring services in the customer management, area Audits, under **Monatslimit der Messdienste** (euros per month, **Speichern**). Empty means only the caps per service apply. Once the cap is reached, further paid checks in that month count as not measurable.

## 5. Approval and sending

Finished runs appear in the customer management in the area **Freigaben**. The link "Alle Prüfungen und den Bericht dieses Laufs ansehen" opens the page of the run.

1. **Confirm the quality.** If all checks are measured, **Freigeben** confirms the result. If measurements are missing, they are listed with their reason; **Diese Prüfungen wiederholen** measures them again, **So freigeben** accepts them as not measurable. After two repetitions only repeating is possible.
2. **Send.** Then choose **Verschicken** (optionally with an e-mail address if the customer has none on file) or **Nicht verschicken**.

## 6. Request documents

The page of a visibility run has the box **Unterlagen für den Kunden**:

1. **Bewertungskarte erstellen** (review card). Enter the review link from the Google profile first (under "Rezensionen anfordern"); if empty, the worker builds the link from the Google identifier.
2. **Antwortentwürfe auf Bewertungen** (only after the analysis): Claude Code writes drafts with `/antworten` for reviews without an owner's reply.
3. **Verzeichniseinträge** (only after the analysis): ready-made entries for Apple Maps, Bing, Gelbe Seiten and Das Örtliche where the business is missing.

Each button adds a row to the table `documents`. The worker renders the PDF as soon as it has no audit work. The list below shows "wird erstellt", "fehlgeschlagen" with the reason, or **Öffnen**. None of it goes to the customer by itself.

## 7. Quality audit

1. **Start** as in section 2, with "Qualität der Webseite".
2. **Measure.** The worker opens the pages in the server browser and checks them with axe-core and its own measurements.
3. **Verdict.** In the full audit, Claude Code judges with `/qualitaet-auswerten` the points that cannot be measured purely by machine.
4. **Your checklist.** What only a person can check (for example text in images, subtitles of videos, forms, reading out with a screen reader) appears in the approval as a checklist. Per item **Ja**, **Nein** or **Nicht prüfbar**, optionally with a note for the report. Every answer is stored in `quality_answers`, counts towards the points at once, and the report is rendered again. Unanswered items appear in the report as not measured.
5. **Hand over the report.** The approval does not send quality reports. Choose **Nicht verschicken** there, open the report with **Bericht öffnen** and pass it on yourself.

## 8. Optimisation after an order

1. **Open the order** in the customer management in the area **Verkauf** and there **Optimierung**.
2. **Änderungen vorbereiten lassen.** Claude Code prepares the changes from the last audit as drafts with `/optimieren`.
3. **Decide.** Per draft **Freigeben** or **Ablehnen**. With access to the website (WordPress) or the Google profile, the worker applies approved changes itself. Everything else is shown as ready text (**Text kopieren**); once you have done it, **Erledigt**.

## 9. Monthly check and monthly service

1. **Start the monthly check.** Every subscription with a check becomes due once a month. In the customer file, tab **Prüfungen**, section **Monatsprüfungen**, you start it with **Prüfung jetzt starten**. It checks visibility with the same selection as the last audit, with customer access once access to the Google profile is recorded (section 10).
2. **Monthly report.** If there is a previous audit, the worker renders a before-after report instead of the sales report.
3. **Monthly service.** After the monthly report the worker queues the monthly service if the customer has an active subscription and the first optimisation of that order is finished. Claude Code writes with `/optimieren` a reply draft for every new review without a reply and suggestions for profile care (opening hours, photos, posts, description); with the Plus package also new texts, entries on Bing and Apple Maps and link suggestions. The monthly service never changes the website.
4. **Approve.** The drafts appear on the page **Optimierung** of the subscription order and are approved or rejected as in section 8. With access to the Google profile the worker publishes an approved reply itself.
5. **Proof of service** is created on the command line (section 12, `document build`).

## 10. Audits with customer access

1. **Get the access.** Send the customer the [instructions for the customer](#appendix-instructions-for-the-customer).
2. **Record the access** in the table `public.customer_access` (through the Studio of the self-hosted Supabase): `google_business_profile_granted` to `true`, `search_console_property` (for example `sc-domain:meisterbetrieb-muster.de`), `google_location_name` (`locations/` and the digits of the business profile ID), if used `analytics_property_id` (digits only), for WordPress `wordpress_url`, `wordpress_user` and the application password in `wordpress_app_password_encrypted`, plus `granted_at`.
3. **Grant the Google permission once** with `docker compose exec worker radarauditor google auth --manual` (see [SETUP.md](SETUP.md)).
4. **Start an audit with access:** `docker compose exec worker radarauditor audit run <customer number> --with-access`. The customer number is the `id` from `public.customers`. The command prints the audit number.

## 11. When Claude Code does not answer

Claude Code runs in the container and signs in with the server's Anthropic Console key (`ANTHROPIC_API_KEY`). You need no subscription and no manual sign-in; the costs are taken from the Console credit. Every 10 minutes the worker checks whether Claude Code is installed, signed in with the key, and answers a short probe ("Antworte nur mit OK."). If it does not answer, the worker takes no new audits. It retries running analyses after 10 minutes, 30 minutes, 2 hours and then every 6 hours; the audit manager also restarts on this schedule.

The cockpit shows the reason in the box **Sammler**:

| Message | What you do |
|---|---|
| Claude Code ist nicht installiert (not installed) | rebuild and start the container: `docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build` |
| Claude Code ist nicht mit dem Server-Schlüssel angemeldet (not signed in with the server key) | `docker compose exec worker claude auth status` must show `"loggedIn": true` and `"authMethod": "api_key"`. Otherwise check the key `ANTHROPIC_API_KEY` in the server configuration (see [SERVER.md](SERVER.md)) and restart the container (command as above) |
| Das Console-Guthaben von Anthropic ist aufgebraucht (Console credit used up) | top up the credit in the Anthropic Console; within 10 minutes the worker takes audits again |
| Claude Code hat nicht rechtzeitig geantwortet / hat mit einem Fehler geantwortet (timeout / error) | wait, the next probe comes after 10 minutes; `docker compose logs worker` shows the exact error |

Once Claude Code answers again and you do not want to wait: `docker compose exec worker radarauditor audit run-jobs <audit number> --retry-failed` puts the failed steps back into the queue and works through the audit right away.

## 12. Command line in the container

All commands run in the folder `/opt/radarauditor` as `docker compose exec worker radarauditor <command>`. The audit number is in the address of the run page in the customer management.

| Command | What for |
|---|---|
| `health` | check settings and the database connection; exit code 1 on failure |
| `worker alive` | exit code 1 if the worker stored no heartbeat for three minutes |
| `audit status <audit>` | state and points of the audit, every step with state, attempts, "run_after" and error |
| `audit events <audit>` | all events of the audit; with `--problems` only failed, suspended and open steps |
| `audit inspect <audit>` | what the analysis and the report contain, to find gaps |
| `audit step <audit> <step>` | stored state of one measuring step |
| `audit raw <audit> [name]` | list the stored raw answers or print one |
| `audit rerun-step <audit> <step>` | run one failed measuring step again, first as a single probe, then in full. A paid step needs `--change "<what was changed at the cause>"` and enough credit. Exit code 1 while it still fails |
| `audit run-jobs <audit>` | work through the due steps of the audit one after the other (collect, score, analyse, report, deferred Google searches). `--retry-failed` puts failed steps back first. The full log is in the file named on the last line |
| `audit run <customer> [--with-access]` | create a new audit for a customer and queue it |
| `jobs pull` | write waiting analyses to `/data/work/analyse/<job>/` |
| `jobs push` | upload finished analyses from `/data/work/analyse/` |
| `report sales <audit>` / `report monthly <audit>` | render the sales report or the before-after report again as PDF; the path is printed (on the server under `/data/work/berichte`) |
| `document build <kind> <customer> <data.json>` | create a business document: `quote`, `service_description`, `contract`, `proof_of_service`. The file must be inside the container, for example in the project folder (`/project`). Which fields it needs is in `src/radarauditor/documents/builder.py` (classes `QuoteFields`, `ServiceDescriptionFields`, `ContractFields`, `ProofOfServiceFields`). The PDF goes into file storage |

You only need `jobs pull` and `jobs push` when an analysis is to be made by hand: after `jobs pull` the inputs are in the job's folder; `findings.json`, `texte.json` and, where required, `urteile.json` must be created there (rules in `skills/radar-auswerter/SKILL.md`, for example with `/auswerten <folder>`). `jobs push` rejects invalid files with the error message; the folder then stays until it is valid.

## 13. Other problems

| Sign | Cause | Remedy |
|---|---|---|
| Cockpit shows "Offline", run stays at "Angefordert" | worker not running or hung | `docker ps --filter name=radarauditor`; log with `docker compose logs worker`; restart with the command from [SERVER.md](SERVER.md) |
| Run is "Fehlgeschlagen" | a service was unreachable three times, or the business could not be identified from its website | read the error text on the run page; `audit events <audit> --problems`; then start again or `audit run-jobs <audit> --retry-failed` |
| many checks "nicht messbar" | cap of a measuring service or the monthly cap reached, credit empty, or measurement failed | the reason is shown at the check; check costs and caps in the cockpit; single measuring steps with `audit rerun-step` |
| Cockpit: "Limit reicht nicht" | the cost estimate exceeds a cap or the credit | raise the cap in the area Audits or top up DataForSEO |
| Verdict "Unvollständig" or "Fehlgeschlagen" | the audit manager found gaps or did not finish the audit | read the reason in the cockpit; `audit events <audit>` and `audit inspect <audit>` |
| A document is "fehlgeschlagen" | data missing, for example the company details (`supplier`) or the customer's address | the reason is in the list; add the data and request again |
| Measurements that run in the server browser (ChatGPT, Google) fail | the one-time sign-in in the server browser is missing | sign in as described in [SERVER.md](SERVER.md) (service `login`) |

## 14. Customer search

The customer search looks up to 60 businesses of a trade in a city through Google Places and ranks them by the gaps in their Google profile (points and thresholds in `config/kundensuche.yaml`). It is started through the database function `public.request_prospect_search(trade, city)`; the worker works on it when it is free. The results are in `public.prospect_results`, each with the permitted ways of contact. A business is taken over through the database function `public.add_prospect_to_crm`. Which ways of contact are permitted and why is in [Contact ways](KONTAKTWEGE.md).

## Appendix: instructions for the customer

You can send this section to the customer as it is (it is in German, because the customers are). Replace `<deine Google-Adresse>` with the address of your Google account.

---

**Zugang für Ihre SEO-Betreuung**

Damit wir Ihre Einträge pflegen und die Wirkung messen können, brauchen wir Zugang zu Ihrem Google-Unternehmensprofil, zur Google Search Console und, falls Sie es nutzen, zu Google Analytics. Sie behalten die volle Kontrolle und können den Zugang jederzeit wieder entfernen. Ihr Passwort brauchen wir nicht.

**1. Google-Unternehmensprofil (etwa 2 Minuten)**

1. Melden Sie sich mit dem Google-Konto an, mit dem Sie Ihr Unternehmensprofil verwalten.
2. Suchen Sie bei Google nach dem Namen Ihres Betriebs. Über dem Suchergebnis erscheint Ihr Profil mit Bearbeitungsknöpfen.
3. Tippen Sie auf das Menü mit den drei Punkten und dann auf **Unternehmensprofil-Einstellungen**.
4. Wählen Sie **Personen und Zugriff** und dann **Hinzufügen** (Symbol mit Person und Plus).
5. Tragen Sie `<deine Google-Adresse>` ein, wählen Sie als Rolle **Manager** und tippen Sie auf **Einladen**.

**2. Google Search Console (etwa 2 Minuten, nur wenn Sie sie nutzen)**

1. Öffnen Sie https://search.google.com/search-console und wählen Sie oben links Ihre Website.
2. Links unten **Einstellungen**, dann **Nutzer und Berechtigungen**.
3. **Nutzer hinzufügen**, `<deine Google-Adresse>` eintragen, Berechtigung **Eingeschränkt**, **Hinzufügen**.

**3. Google Analytics (etwa 1 Minute, nur wenn Sie es nutzen)**

1. Öffnen Sie https://analytics.google.com und wählen Sie oben Ihre Website.
2. Links unten **Verwaltung** (Zahnrad), dann bei **Property** **Property-Zugriffsverwaltung**.
3. Oben rechts **+**, **Nutzer hinzufügen**, `<deine Google-Adresse>` eintragen, Rolle **Betrachter**, **Hinzufügen**.
4. Schicken Sie uns die **Property-ID** (unter **Verwaltung** → **Property-Details**, nur Ziffern).

**4. WordPress (nur wenn Ihre Website mit WordPress läuft)**

1. Melden Sie sich in WordPress an, links **Benutzer** → **Neuen Benutzer hinzufügen**.
2. Benutzername `radarauditor`, E-Mail `<deine Google-Adresse>`, Rolle **Redakteur**, **Neuen Benutzer hinzufügen**.

Sie erhalten keine weiteren Fragen von uns; wir melden uns, sobald alles eingerichtet ist.

---

Questions about operation: kontakt@repocity.io
