# Architektur

Englische Fassung: [ARCHITEKTUR.md](ARCHITEKTUR.md)

## Teile und Datenflüsse
**Context:** Wie Worker, Datenbank, Claude Code und die Bedienprogramme auf dem Hostinger-Server zusammenspielen. | **Input:** Website-Adresse, Art des Audits und Auswahl der Prüfungen. | **Output:** Prüfergebnisse, Auswertung, Bericht, Handlungsempfehlung, Dokumente.

Alles läuft auf einem gemieteten Server bei Hostinger (Ubuntu). Der Worker ist ein Docker-Container. Die Datenbank ist ein selbst betriebenes Supabase auf demselben Server. Menschen bedienen das System über zwei eigene Programme der Firma (Kundenverwaltung und Cockpit) und über die Befehlszeile. Beide Programme gehören nicht zu diesem Repository und sind nur im privaten Netz erreichbar.

```
Hostinger-Server
┌──────────────────────────────────────────────────────────────────────────────┐
│ Kundenverwaltung ─┐  Audit starten, Prüfergebnisse, Unterlagen anfordern      │
│ Cockpit ──────────┼─► Supabase, selbst betrieben (Gateway supabase-envoy:8000, │
│                   │   Docker-Netz supabase_default)                            │
│                   │   Datenbank · Dateiablage · Warteschlange jobs             │
│                   │          ▲                         │                       │
│                   │          │ Ergebnisse, Ereignisse  │ Echtzeit-Signal,      │
│                   │          │                         ▼ Abfrage alle 15 s     │
│ Befehlszeile ─────┴──► Worker-Container radarauditor-worker-1                  │
│ (docker compose exec       Python-Programm radarauditor, Serverbrowser,        │
│  worker radarauditor …)    Claude Code mit dem Console-Schlüssel               │
└──────────────────────────────────────────────┬───────────────────────────────┘
                                               ▼
   Website des Betriebs · PageSpeed · Places · DataForSEO · Apify · OpenAI · Anthropic · ntfy (optional)
```

| Teil | Ordner | Läuft wo | Was es macht |
|---|---|---|---|
| Worker | `src/radarauditor/jobs/` | Container `radarauditor-worker-1` (Compose-Projekt `radarauditor`, Dienst `worker`) | holt Aufträge aus der Warteschlange: `collect`, `score`, `analyse`, `report`, `serp_retry`, `repair`, `optimize`, `apply`; schreibt ein Lebenszeichen; erledigt im Leerlauf Kundensuche, Dokumente und das Ausliefern von Ereignissen |
| Sammler | `src/radarauditor/collectors/` | Worker-Container | erkennt Betrieb, Anschrift, Telefon, Branche und Suchbegriffe aus der Website (`identify.py`); liest die Website (bis 60 Seiten); PageSpeed Insights; Google-Profil (Places-Schnittstelle, dann DataForSEO, dann Google Maps im Browser); Kartensuche und Kartenraster über DataForSEO; Google-Suche (DataForSEO, Apify, Browser); Bing im Browser; Bildersuche über Apify; Apple Karten und Bing Karten über Apify; Gelbe Seiten über die Google-Suche, Das Örtliche direkt; soziale Netzwerke; Verweise und Suchdaten über DataForSEO; Anzeigen bei Google und Meta; KI-Assistenten (siehe unten); mit Kundenzugang die Google-Konten des Kunden |
| KI-Assistenten | `src/radarauditor/collectors/assistants.py` | Worker-Container | ChatGPT über DataForSEO, dann ChatGPT im Browser, dann die OpenAI-Schnittstelle; Gemini, Google KI-Modus und Copilot über DataForSEO; Claude über Claude Code |
| Bewertung | `src/radarauditor/scoring/`, `config/pruefkatalog.yaml` | Worker-Container | 72 Prüfungen in 7 Bereichen (Google 32, Bing und Copilot 22, Apple 1, ChatGPT 5, Claude 4, Gelbe Seiten und Das Örtliche 2, Bezahlte Sichtbarkeit 6); je Prüfung bestanden, teilweise, nicht bestanden oder nicht messbar; Punkte je Bereich und gesamt |
| Qualität | `src/radarauditor/quality/`, `config/qualitaetskatalog.yaml`, `config/axe/` | Worker-Container | Qualitäts-Audit einer Website: 35 Prüfungen in 4 Bereichen (Barrierefreiheit 22, Pflichtangaben 5, Aufbau der Startseite 5, Vertrauen 3) |
| Kontrolle | `src/radarauditor/jobs/control_agent.py`, `control_run.py` | Worker-Container | Kontroll-Agent: drei Urteile je gemessener Prüfung, bevor die Auswertung beginnt |
| Audit-Manager | `src/radarauditor/jobs/audit_manager.py`, `.claude/commands/audit-begleiten.md` | Worker-Container | führt jedes Audit vom Sammeln bis zum Bericht und schreibt ein Urteil |
| Reparatur | `src/radarauditor/jobs/repair.py`, `repair_agent.py`, `SKILL.md` | Worker-Container | Auftrag `repair`: übernimmt gescheiterte Messschritte |
| Berichte | `src/radarauditor/reporting/`, `templates/report/` | Worker-Container | Verkaufsbericht und Handlungsempfehlung, Vorher-Nachher-Bericht, Qualitätsbericht als PDF |
| Dokumente | `src/radarauditor/documents/` | Worker-Container | Prüfbericht mit Angebot, Angebot, Leistungsbeschreibung, Vertrag, Leistungsnachweis, Bewertungskarte, Verzeichniseinträge, Antwortentwürfe auf Bewertungen als PDF; Rechnungen schreibt die Kundenverwaltung |
| Kundensuche | `src/radarauditor/prospects/` | Worker-Container | Liste möglicher Kunden für Gewerk und Stadt |
| Optimierung | `src/radarauditor/optimization/` | Worker-Container | Optimierungsentwürfe und Monatsservice (`optimize`); freigegebene Änderungen an WordPress-Website oder Google-Profil übertragen (`apply`) |
| Ereignisse | `src/radarauditor/feedback/`, `src/radarauditor/integrations/events.py` | Worker-Container | Ereignisse je Audit in `audit_events`; Meldungen über ntfy, wenn `NTFY_TOPIC` gesetzt ist; Ereignisse wie „Bericht fertig“ an die Kundenverwaltung, wenn `EVENT_ENDPOINT` gesetzt ist |
| Auswertung | `.claude/commands/`, `skills/radar-auswerter/`, `skills/radar-optimierer/` | Claude Code im Worker-Container | Befunde, Lösungen, Berichtstexte, Optimierungsentwürfe, Antwortentwürfe, Urteil im Qualitäts-Audit |
| Anmeldung im Serverbrowser | Dienst `login` (Profil `login`), `scripts/browser_login.sh` | eigener Container, nur auf `127.0.0.1:6080` über einen SSH-Tunnel | Bildschirm im Browser (noVNC), um sich einmal im Serverbrowser anzumelden |
| Datenbank | `supabase/migrations/` (001 bis 034) | selbst betriebenes Supabase auf dem Server | Tabellen, Zugriffsregeln, private Ablagen (`raw`, `reports`, `documents`); eigene Rolle `radar_worker` mit nur den nötigen Rechten (Migration 031); Art des Audits und Tabelle `quality_answers` (Migration 033); Kundenliste und Übernahme aus der Kundenverwaltung (Migration 034) |

### Betrieb im Container

| Punkt | Wert |
|---|---|
| Start | im Ordner `/opt/radarauditor`: `docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build` |
| Netz | `docker-compose.server.yml` hängt `worker` und `login` an das Docker-Netz `supabase_default`; der Worker erreicht Supabase unter `SUPABASE_URL=http://supabase-envoy:8000` |
| Anmeldung an Supabase | `SUPABASE_SERVICE_KEY` (Anon-Schlüssel) und `SUPABASE_ROLE_TOKEN` für die Rolle `radar_worker` |
| Ablagen | Volume `radarauditor_browser-profile` → `/data/browser-profile`, Volume `radarauditor_work` → `/data/work`; Berichte unter `REPORT_DIR=/data/work/berichte` |
| Projektordner | `/opt/radarauditor` → `/project` (`ANALYSIS_PROJECT_DIR`); dort liegen `.claude/commands`, `skills/` und `SKILL.md` |
| Gesundheit | `radarauditor worker alive` alle 60 Sekunden; `restart: always` |
| Inhalt des Image | Python 3.12, uv, Node 24, Claude Code, Playwright-Chromium, Xvfb und noVNC; Benutzer `radar` (UID 1000); `CLAUDE_CONFIG_DIR=/home/radar/.claude` |

### Bedienung

| Weg | Was man dort tut |
|---|---|
| Kundenverwaltung, Bereich Audits | Audit starten (`public.start_field_audit`), Übersicht, Aufträge, Prüfergebnisse, Antworten im Qualitäts-Audit, Monatslimit der Messdienste (Eintrag `sources` in `settings`), Unterlagen anfordern (Zeile in `documents`) |
| Cockpit, Radar-Überblick | Lebenszeichen des Workers, Kosten, Kostenvoranschläge, Ereignisse, Kundenliste (`public.radar_kundenliste`), Kunde aus der Kundenverwaltung übernehmen (`public.radar_kunde_aus_crm`), Audit starten (`public.queue_field_audit`) |
| Befehlszeile | `docker compose exec worker radarauditor <Befehl>`: `health`, `worker run`, `worker alive`, `audit run <Kunde> [--with-access]`, `audit run-jobs <Audit> [--retry-failed]`, `audit status`, `audit events [--problems]`, `audit inspect`, `audit note`, `audit conclude`, `audit step`, `audit raw`, `audit rerun-step`, `jobs pull`, `jobs push`, `report sales`, `report monthly`, `document build <Art> <Kunde> <daten.json>`, `google auth [--manual]`, `social check`, `bing compare`, `keywords import` |

## Ablauf eines Audits
**Context:** Vom Start bis zum Bericht, Art `visibility` (Sichtbarkeit). | **Input:** Website-Adresse und Auswahl der Prüfungen. | **Output:** Prüfergebnisse, Auswertung, Bericht und Handlungsempfehlung als PDF.

| Schritt | Wer | Ergebnis |
|---|---|---|
| 1 | Kundenverwaltung ruft `public.start_field_audit` mit Website, abgeschalteten Prüfungen und Art des Audits auf; das Cockpit ruft `public.queue_field_audit` für einen bekannten Kunden auf; `radarauditor audit run <Kunde> [--with-access]` startet von der Befehlszeile; `public.queue_monthly_audit` legt die Monatsprüfung eines Abos an (Zweck `monthly`) | Kunde über den Host der Website gefunden oder neu angelegt; `link_crm_customer` verknüpft ihn mit der Kundenverwaltung; Audit `requested` mit `audits.disabled_checks`, Auftrag `collect` |
| 2 | Audit-Manager | ein Echtzeit-Signal auf neue Aufträge in `jobs` weckt ihn; er arbeitet die Aufträge des Audits mit `radarauditor audit run-jobs` ab |
| 3 | Worker, Auftrag `collect` | fehlt eine Datenbank-Änderung, hält das Audit mit deutscher Meldung an; `identify.py` ergänzt fehlende Angaben (erste Quelle gewinnt: JSON-LD der Startseite, Impressum, Kontaktdaten im Fußbereich, Places-Textsuche); ohne gefundenen Ort scheitert das Audit sofort; Kostenvoranschlag in `audit_estimates`, nicht gedeckt heißt kein Start; je bezahltem Messweg ein Probeabruf; alle Messungen; jede Rohantwort in Ablage `raw`; `raw.json` mit den Quellen der Angaben, Platzierungen in `rankings`; Audit `collected`, Auftrag `score`; ist ein Messschritt gescheitert, kommt zuerst Auftrag `repair` |
| 4 | Worker, Auftrag `score` | `check_results` je Prüfung mit Punktepotenzial; abgeschaltete Prüfungen als `skipped` ohne Gewicht; Audit `controlling` |
| 5 | Kontroll-Agent | drei Urteile je gemessener Prüfung; danach Audit `awaiting_analysis`, Auftrag `analyse` |
| 6 | Worker mit Claude Code `/auswerten <Ordner>` | Befunde in `findings`, Texte und `auswertung.json` in Ablage `raw`, Audit `analysed`, Auftrag `report` |
| 7 | Worker, Auftrag `report` | Verkaufsbericht und Handlungsempfehlung (`Auswertung_<Webseite>.pdf`, `Empfehlung_<Webseite>.pdf`), bei einer Monatsprüfung mit vorherigem Audit der Vorher-Nachher-Bericht; Ablage `reports` und `REPORT_DIR`; Audit `reported`, Ereignis `audit.reported` |
| 8 | Audit-Manager | prüft das Ergebnis mit `radarauditor audit inspect` und schreibt sein Urteil (`ok`, `incomplete` oder `failed`) mit `radarauditor audit conclude`; ntfy-Meldung, wenn eingerichtet |
| 9 | Kundenverwaltung und Cockpit | zeigen Prüfergebnisse, Ereignisse, Kosten und Bericht |

Ein Auftrag, der scheitert, wird bis zu dreimal wiederholt; danach stehen Auftrag und Audit auf `failed` mit Fehlertext. Ausnahmen: `repair` und `analyse` kommen später wieder dran, `serp_retry` hat eigene Wartezeiten.

## Qualitäts-Audit
**Context:** Prüft die Qualität einer Website, Art `quality` (Migration 033). | **Input:** Website-Adresse. | **Output:** Qualitätsbericht als PDF.

| Schritt | Wer | Ergebnis |
|---|---|---|
| Start | wie beim Sichtbarkeits-Audit, mit `p_audit_type` = `quality` | Audit mit `audit_type` `quality`, Auftrag `collect` |
| Sammeln | Worker (`quality/collect.py`) | Seiten im Browser öffnen, je Seitenvorlage eine Vertreterseite; axe-core aus `config/axe/` prüft die Barrierefreiheit; Aufnahmen der Seiten am Computer und am Handy; alles in Ablage `raw` (`qualitaet.json`) |
| Urteil | Claude Code `/qualitaet-auswerten <Ordner>` | Urteile für die Prüfungen, die ein Mensch beurteilen müsste (q17, q18, q19, q20, s5, t3), in `qualitaet_urteile.json` |
| Antworten von Hand | Kundenverwaltung | Antworten `ja`, `nein` oder `nicht_pruefbar` in `quality_answers` |
| Bewerten | Worker | `check_results` je Prüfung |
| Bericht | Worker | Vorlage `templates/report/quality.html`, PDF in Ablage `reports`, Audit `reported` |

## Audit-Manager, Kontrolle und Reparatur
**Context:** Wer ein Audit führt, prüft und repariert. | **Input:** Laufendes Audit. | **Output:** Urteil, kontrollierte Prüfungen, reparierte Messschritte.

| Teil | Wie es läuft |
|---|---|
| Audit-Manager | eingeschaltet mit `AUDIT_MANAGER_ENABLED` (Vorgabe: an). Ein Echtzeit-Abo auf neue Aufträge in `jobs` weckt ihn. Je Audit startet er Claude Code mit `/audit-begleiten <audit_id>`. Claude Code darf dabei nur `radarauditor audit run-jobs`, `status`, `events`, `inspect`, `note` und `conclude` ausführen. Am Ende steht ein Urteil als Ereignis „Audit-Manager: Ergebnis“. Ist der Audit-Manager aus, arbeitet der Worker die Aufträge selbst ab |
| Kontroll-Agent | läuft im Worker für jedes Audit im Stand `controlling`. Er fragt Claude Code ohne Werkzeuge (Modell `CONTROL_MODEL`) und gibt je gemessener Prüfung drei Urteile mit Beleg: Daten korrekt eingeholt, Daten korrekt, Bewertung korrekt. Geplant nicht messbare Prüfungen (m1, m2, m3, p5, p6, b12, j9) werden nicht kontrolliert. Scheitert die Kontrolle, wartet sie 10, 30, 60 und danach je 300 Sekunden |
| Reparatur | scheitert beim Sammeln ein Messschritt (außer `ads_google` und `ads_meta`), legt der Worker den Auftrag `repair` an. Der Reparatur-Agent liest `SKILL.md`, bekommt Schritt und Fehlermeldung und darf nur `radarauditor audit status`, `events`, `inspect`, `note`, `step`, `raw` und `rerun-step` nutzen. Bezahlte Neuversuche sind auf 3 je Schritt begrenzt. Nach je 5 Versuchen desselben Schritts steht eine Warnung in `audit_events`. Fehlt Guthaben, wartet der Schritt eine Stunde |

## Arbeitsteilung und Dokumente
**Context:** Was neben den Audits läuft. Der RadarAuditor prüft, wertet aus und erstellt Dokumente. Kundenstand, Rechnungen, Zahlungen, die Termine der Monatsprüfung und jede ausgehende Mail gehören der Kundenverwaltung. | **Input:** Anforderungen aus Kundenverwaltung, Cockpit und Befehlszeile. | **Output:** PDF-Dateien, Ereignisse.

| Vorgang | Auslöser | Wer erledigt es | Ergebnis |
|---|---|---|---|
| Dokument | die Kundenverwaltung legt eine Zeile in `documents` an (zum Beispiel `audit_quote`, `review_replies`, `review_card`, `directory_entries`) mit `file_path` leer; andere Arten kommen aus `radarauditor document build` | der Worker erstellt angeforderte Dokumente im Leerlauf, wenn kein Auftrag wartet | PDF in Ablage `documents` |
| Monatsprüfung | Aufruf von `public.queue_monthly_audit` für einen Kunden der Kundenverwaltung | Worker | Audit mit Zweck `monthly`; sein Bericht ist der Vorher-Nachher-Bericht |
| Auftrag fertig | die letzte Änderung eines Auftrags ist nicht mehr `draft`, `approved` oder `manual`, und kein Auftrag `optimize` oder `apply` ist offen | Datenbank-Auslöser (Migration 013) | Ereignis `optimization.finished`; die Kundenverwaltung schließt den Auftrag ab |
| Prüfungen und Quellen | die Auswahl der Prüfungen steht mit jedem Audit in `audits.disabled_checks` (leer heißt alle Prüfungen); der Eintrag `sources` in `settings` regelt je Quelle `enabled`, `daily_cap` und wahlweise `monthly_cost_cap_eur` (Aufbau und Vorgaben in `src/radarauditor/db/app_settings.py`) | der Worker liest die Auswahl beim Bewerten und `sources` zu Beginn jedes Auftrags | abgeschaltete Prüfungen als `skipped` ohne Gewicht; jede Anfrage nach außen wird über `consume_source_quota` in `source_usage` gezählt; ist ein Limit erreicht, sind die betroffenen Prüfungen `not_measurable` mit Grund „Tageslimit erreicht“ oder „Monatslimit erreicht“ |
| Lebenszeichen | jede Abfrage der Warteschlange | Worker | Eintrag `worker_heartbeat` in `settings`: Zeit, Version, Fähigkeiten (Chromium, Claude Code und dessen Anmeldung, Browserprofil, `analysis_available` mit deutschem Grund `analysis_reason`, wenn falsch). `analysis_available` ist wahr, wenn Claude Code eine kurze Frage ohne Werkzeuge beantwortet (`Antworte nur mit OK.`, Modell `haiku`), geprüft alle 10 Minuten. Solange es falsch ist, nimmt der Worker keine neuen `collect`-Aufträge an; alle anderen laufen weiter. Das Cockpit zeigt das Lebenszeichen |

## Kundensuche, Antwortentwürfe und Monatsservice
**Context:** Neukunden finden, Antwortentwürfe auf Bewertungen zeigen, im Abo jeden Monat Antworten und Profilpflege vorbereiten (Migration 016). | **Input:** Gewerk und Stadt, ein ausgewertetes Audit, eine fertige Monatsprüfung. | **Output:** Rangliste mit Gründen und Kontaktwegen, PDF mit Antwortentwürfen, Entwürfe zur Freigabe.

| Vorgang | Auslöser | Wer erledigt es | Ergebnis |
|---|---|---|---|
| Kundensuche | `public.request_prospect_search(Gewerk, Stadt)`; eine Suche gleicher Angaben, die jünger als `public.prospect_cache_hours()` (24 Stunden) ist oder noch läuft, wird wiederverwendet | Worker vor jeder Abholung eines Auftrags (`prospects/search.py`): `claim_prospect_search` (löscht zuerst die Places-Felder von Listen älter als 24 Stunden; Kennung, Verknüpfung mit der Kundenverwaltung und Widerspruchsmarke bleiben; dasselbe macht stündlich der pg_cron-Zeitplan `radar-prospect-purge` in der Datenbank, auch wenn der Worker steht), bis zu drei Seiten Textsuche der Places-Schnittstelle (`collectors/places.py`, `search_prospects`, je Seite eine Abfrage der Quelle `prospect_search` mit eigenem Tages- und Monatslimit), Rangliste nach `config/kundensuche.yaml` (`prospects/assessment.py`), `finish_prospect_search` oder `fail_prospect_search` mit deutschem Grund | Zeilen in `prospect_results` mit Gründen, Merkmalen und Kontaktwegen; Widersprüche aus `public.advertising_objections` als Marke `objected`; `public.add_prospect_to_crm` legt einen Interessenten in der Kundenverwaltung an (abgelehnt bei Widerspruch über Name und Ort, Telefonnummer oder `place_id`) |
| Antwortentwürfe als PDF | Zeile der Art `review_replies` in `documents` mit `data.audit_id` | Worker im Leerlauf (`documents/review_replies.py`): höchstens fünf Bewertungen ohne Antwort aus `raw.json`, `claude -p "/antworten <Ordner>"` darf nur `antworten.json` schreiben, genau eine Antwort je Bewertung, Vorlage `templates/report/review_replies.html` | PDF in Ablage `documents`, Entwürfe in `data.replies`, Ereignis `document.issued`; nichts geht an Google |
| Monatsservice | Bericht einer Monatsprüfung (`purpose` `monthly`) | Worker: `public.queue_monthly_service` legt einen Auftrag `optimize` auf dem Auftrag des Abos an, erst wenn dessen Erstoptimierung fertig ist (Ereignis `optimization.finished`); ein Lauf ersetzt nur die offenen Entwürfe derselben Prüfung; `optimization/prepare.py` schreibt zusätzlich `monatsservice.json` (neue Bewertungen ohne Antwort seit der letzten Prüfung, Profilfakten); `/optimieren` entwirft nur Antworten, Profiländerungen und Arbeit von Hand, nie eine Website-Änderung | Entwürfe in `optimization_changes`, Ereignis `optimization.drafted` mit `purpose`; jede Änderung wird einzeln mit `decide_change` entschieden; ein zweites `optimization.finished` entsteht nicht |

Rechtslage der Kontaktwege mit Quellen: [KONTAKTWEGE.de.md](KONTAKTWEGE.de.md).

## Übergabe an Claude Code
**Context:** Der Worker schreibt nichts in Alltagssprache; das macht Claude Code im Container, angemeldet über das Claude-Abo (`CLAUDE_CODE_OAUTH_TOKEN`). Der von Claude Code gemeldete Gegenwert wird mit `ANTHROPIC_EUR_PER_USD` in Euro umgerechnet und je Audit in `audit_costs` gebucht; bezahlt wird er durch das Abo. | **Input:** Ordner `work/analyse/<Auftragsnummer>/`. | **Output:** Befunde, Texte und Urteile in Supabase.

Hier ruft das Programm Claude Code auf:

| Aufruf | Wofür |
|---|---|
| `/auswerten <Ordner>` (Auftrag `analyse`, `skills/radar-auswerter`) | Befunde, Lösungen, Berichtstexte |
| `/optimieren <Ordner>` (Auftrag `optimize`, `skills/radar-optimierer`) | Optimierungsentwürfe, Monatsservice |
| `/antworten <Ordner>` | Antwortentwürfe auf Bewertungen (Dokument `review_replies`) |
| `/qualitaet-auswerten <Ordner>` | Urteil im Qualitäts-Audit |
| `/audit-begleiten <audit_id>` | Audit-Manager |
| Kontroll-Agent (`CONTROL_MODEL`) | drei Urteile je gemessener Prüfung |
| Reparatur-Agent (liest `SKILL.md`) | gescheiterte Messschritte (Auftrag `repair`) |
| Claude als befragter KI-Assistent (`CLAUDE_MODEL`) | je Frage ein `claude -p` mit WebSearch und WebFetch |
| Lebenszeichen | `Antworte nur mit OK.` alle 10 Minuten |

Dateien im Ordner der Auswertung:

| Datei | Richtung | Inhalt |
|---|---|---|
| `audit.json` | Worker → Claude Code | Audit, Kunde, Standorte, Wettbewerber, Suchbegriffe |
| `raw.json` | Worker → Claude Code | alle Rohdaten des Audits |
| `check_results.json` | Worker → Claude Code | Ergebnis und Messwerte je Prüfung |
| `katalog.json` | Worker → Claude Code | Prüfkatalog mit Kundenfrage und Kundennutzen |
| `rankings.json` | Worker → Claude Code | Platzierungen dieses und des vorherigen Audits |
| `vorheriges_audit.json` | Worker → Claude Code | nur bei Folge-Audits: das letzte Audit |
| `findings.json` | Claude Code → Worker | ein Befund je nicht oder teilweise bestandener Prüfung mit Dringlichkeit 1 bis 3, Erklärung, Kundennutzen, Lösung und kopierbarem Ergebnis (`fix_payload`) |
| `texte.json` | Claude Code → Worker | Einleitung, Zusammenfassung, Begründung der Betreuung, Angebotstext, Gesprächstext (`talk_text`: etwa fünf Sätze, die der Betreiber dem Kunden wörtlich sagt), bei Folge-Audits Vorher-Nachher-Text, dazu Beitragsvorschläge und Bewertungsantworten |
| `urteile.json` | Claude Code → Worker | nur wenn Prüfungen auf ein Urteil warten (Grund `agent_judgement`): Urteil mit Beleg je Prüfung |

`jobs push` prüft `findings.json` gegen das Datenmodell und die Prüfungen des Audits (keine unbekannten oder doppelten Prüfungen, Dringlichkeit 1 bis 3), `texte.json` gegen das Textmodell und `urteile.json` gegen die wartenden Prüfungen. Eine neue Auswertung ohne `talk_text` lehnt es ab. Ungültige Ordner bleiben unter `work/analyse/` liegen; gültige wandern nach `work/erledigt/`.

Der Worker erledigt diese Schritte bei jedem Auftrag `analyse` selbst:

| Schritt | Was passiert |
|---|---|
| Vorbereiten | derselbe Ordner wie bei `jobs pull` |
| Claude Code | `claude -p "/auswerten <Ordner>" --output-format json --permission-mode dontAsk --no-session-persistence --setting-sources project --strict-mcp-config --tools Read,Glob,Grep,Write --allowedTools Read Glob Grep "Edit(<Ordner>/findings.json)" "Edit(<Ordner>/texte.json)" "Edit(<Ordner>/urteile.json)" --add-dir <Ordner>` im Ordner `ANALYSIS_PROJECT_DIR` (im Container `/project`) mit `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`; mit `ANALYSIS_MODEL` zusätzlich `--model`; abgebrochen nach `ANALYSIS_TIMEOUT_SECONDS` Sekunden. Alles außer Lesen und dem Schreiben dieser Dateien wird ohne Rückfrage abgelehnt. Es bleiben die Befehle und Skills des Projekts; Plugins, Anschlüsse und `CLAUDE.md` werden nicht geladen |
| Claude als Assistent | je Frage ein eigener Aufruf `claude -p "<Frage>" --output-format json --permission-mode dontAsk --no-session-persistence --setting-sources "" --strict-mcp-config --disable-slash-commands --tools WebSearch,WebFetch --model <CLAUDE_MODEL>` in einem leeren Ordner: frischer Kontext, ohne Plugins, Anschlüsse und Skill-Liste; bis zu `CLAUDE_PARALLEL_QUESTIONS` Fragen gleichzeitig |
| ChatGPT im Browser | zweiter Weg für ChatGPT, wenn DataForSEO nicht antwortet: ein eigener Browser mit eigenem Profil unter `BROWSER_PROFILE_DIR/assistants/<Name>` (`BROWSER_CHANNEL`, nie angemeldet); je Frage ein neuer Chat; die Dauer je Assistent und je Phase steht in `raw.json` unter `timings` |
| Keine Antwort | Claude Code schreibt die Auswertung allein, es gibt keinen Ersatz. Fehlt es, ist es nicht angemeldet, ist das Guthaben aufgebraucht, braucht es zu lange oder schreibt es ungültige Dateien, kommt der Auftrag über `jobs.run_after` nach 10 Minuten, 30 Minuten, 2 Stunden und danach alle 6 Stunden wieder dran. Das Audit bleibt `awaiting_analysis`. Der Fehler am Auftrag nennt den Grund („Claude Code ist nicht installiert“, „Claude Code ist nicht mit dem Server-Schlüssel angemeldet“, „Das Console-Guthaben von Anthropic ist aufgebraucht“, „Claude Code hat nicht rechtzeitig geantwortet“, „Claude Code hat mit einem Fehler geantwortet“, „Claude Code hat ungültige Dateien geschrieben“) |
| Hochladen | dieselbe Prüfung und Ablage wie bei `jobs push`; `auswertung.json` (`path`: `claude_code` vom Worker oder `manual` von `jobs push`) liegt in Ablage `raw` unter `<audit_id>/auswertung.json` |

Potenzial je Prüfung (beim Bewerten in `check_results` gespeichert):

| Spalte | Berechnung |
|---|---|
| `potential_points` | Gesamtpunkte, wenn diese Prüfung bestanden wäre, minus die heutigen Gesamtpunkte, mit derselben Bereichsgewichtung wie die Bewertung; 0 bei bestandenen, abgeschalteten und nicht messbaren Prüfungen und im Bereich m |
| `uplift_low`, `uplift_high` | werden mit 0 gespeichert; es gibt keine Prognose |

## Grenzen
**Context:** Was das System heute nicht kann. | **Input:** Stand 14.12.2026. | **Output:** Ehrliche Liste für Vertrieb und Betrieb.

| Grenze | Folge | Ausweg |
|---|---|---|
| Google-Suchen können auf allen Wegen scheitern, etwa an einer Sperrseite (Captcha) oder einem Tageslimit | Platzierungen kommen später; das Audit wird zuerst ohne sie bewertet | die offenen Suchen laufen automatisch nach 15 Minuten, 1 Stunde, 4 Stunden und 12 Stunden noch einmal (Auftrag `serp_retry`), danach wird das Audit neu bewertet |
| Beschreibung, Leistungen und Merkmale des Google-Profils (f4, f5, f13) liefert nicht jeder Weg | liefert kein Weg das Feld, steht die Prüfung auf „nicht messbar“ und zählt nicht in die Punkte | du siehst sie dir im Profil selbst an |
| DataForSEO-Prüfungen (i1, j5, c12), wenn DataForSEO abgeschaltet ist oder sein Limit erreicht hat | „nicht messbar“ mit „Tageslimit erreicht“ oder „Monatslimit erreicht“ | Limit im Eintrag `sources` erhöhen (Kundenverwaltung); DataForSEO-Zugang in der Umgebung |
| Die Unternehmensprofil-Schnittstellen brauchen eine Freigabe des Cloud-Projekts durch Google; im Status Testing endet die Erlaubnis nach sieben Tagen | bis zur Freigabe stehen Profilzahlen (m1) mit Warnung auf „nicht messbar“ | einmal beantragen und den Zustimmungsbildschirm veröffentlichen, [SETUP.de.md](SETUP.de.md), Abschnitt „Google-Zugriff für Audits mit Kundenzugang“ |
| Ohne Kundenzugang sind m1, m2, m3, p5 und p6 geplant nicht messbar | sie zählen nicht in die Punkte | Audit mit Kundenzugang (`radarauditor audit run <Kunde> --with-access`) |

## Entscheidungen
**Context:** Geltende Festlegungen. | **Input:** Stand 14.12.2026. | **Output:** Vorgaben.

| Entscheidung | Begründung |
|---|---|
| Claude Code im Container, angemeldet mit dem Anthropic-Console-Schlüssel des Servers | läuft ohne Anmeldung von Hand; Kosten kommen aus dem Console-Guthaben und stehen je Audit in `audit_costs` |
| DataForSEO als erster Weg für Google-Suche, Kartensuche und ChatGPT; Apify, Browser und die Places-Schnittstelle als weitere Wege | vollständige Audits; Ausgaben durch Kostenvoranschlag, Probeabruf und Monatslimit begrenzt |
| Supabase selbst betrieben auf dem Hostinger-Server | Datenbank und Dateien liegen auf dem eigenen Server; der Worker erreicht sie im Docker-Netz `supabase_default` |
| Worker als Container auf dem Hostinger-Server | läuft mit festem Inhalt; startet nach einem Ausfall selbst neu (`restart: always`) und meldet seine Gesundheit |
| Eigene Datenbankrolle `radar_worker` (Migration 031) | der Worker hat nur die Rechte, die er braucht |
| Bedienung über Kundenverwaltung, Cockpit und Befehlszeile | keine eigene Oberfläche im RadarAuditor |
| Abrechnung, Kundenstand, Termine der Monatsprüfung und ausgehende Mails nur in der Kundenverwaltung | ein Nummernkreis und ein Ort fürs Geld; der RadarAuditor bleibt das Werkzeug für Prüfungen und Dokumente |
| Keine Prognosen | Berichte nennen Messwerte und wie viele wertbare Prüfungen hinter jedem Wert stehen |
