# RepoCity RadarAuditor

Englische Fassung: [README.md](README.md)

RadarAuditor prüft, wie gut ein örtlicher Betrieb im Netz gefunden wird. Er schaut bei Google, auf Google Maps, bei Bing und Copilot, bei Apple, bei Gelbe Seiten und Das Örtliche und in KI-Assistenten wie ChatGPT und Claude nach. Er bewertet das Ergebnis nach einem festen Prüfkatalog, beschreibt die Befunde in Alltagssprache und erstellt daraus Verkaufsbericht, Angebot und den monatlichen Vorher-Nachher-Bericht.

Es gibt zwei Arten von Audit:

| Audit | Prüfkatalog | Umfang |
|---|---|---|
| Sichtbarkeit (`visibility`) | `config/pruefkatalog.yaml` | 72 Prüfungen in 7 Bereichen: Google 32, Bing und Copilot 22, Apple 1, ChatGPT 5, Claude 4, Gelbe Seiten und Das Örtliche 2, bezahlte Sichtbarkeit 6. 40 davon gehören zum Kurz-Check. |
| Qualität einer Website (`quality`) | `config/qualitaetskatalog.yaml` | 35 Prüfungen in 4 Bereichen: Barrierefreiheit 22, Pflichtangaben 5, Aufbau der Startseite 5, Vertrauen 3. |

## Arbeitsteilung

| Teil | Zuständig für |
|---|---|
| RadarAuditor | Prüfungen, Auswertung, Berichte, Angebote und weitere Unterlagen, Optimierung von Website und Google-Profil, Kundensuche |
| Kundenverwaltung | Kunden und ihr Stand, Versand von Mails, Aufträge, Abos, Rechnungen und Zahlungen, Termine der Monatsprüfung |

Die Monatsprüfung eines Abos stößt die Kundenverwaltung an (`public.queue_monthly_audit`). Der RadarAuditor schreibt dann den Vorher-Nachher-Bericht. Ist die letzte Änderung eines Auftrags erledigt, schreibt die Datenbank das Ereignis `optimization.finished`. Die Kundenverwaltung schließt den Auftrag dann ab.

## Betrieb auf dem Server

Alles läuft auf einem gemieteten Ubuntu-Server bei Hostinger.

| Teil | Läuft wo | Zweck |
|---|---|---|
| `src/radarauditor/` | Docker-Container `radarauditor-worker-1` (Dienst `worker`) | holt Daten, bewertet Prüfungen, erstellt Berichte und Unterlagen. Meldet sich an der Datenbank als Rolle `radar_worker` an, die nur die nötigen Rechte hat. |
| Dienst `login` | gleiches Image, nur bei Bedarf gestartet | Browser zum einmaligen Anmelden im Serverbrowser, über SSH-Tunnel auf `127.0.0.1:6080` |
| `.claude/` und `skills/` | Claude Code im Worker-Container | Auswertung, Optimierung, Antwortentwürfe, Urteil im Qualitäts-Audit (siehe unten) |
| `supabase/migrations/` | Supabase, selbst betrieben auf demselben Server | Datenbank, Dateiablage, Auftragswarteschlange. Der Worker erreicht Supabase im Docker-Netz `supabase_default` unter `http://supabase-envoy:8000`. |

Start im Ordner `/opt/radarauditor`:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
```

Der Container startet nach einem Absturz von selbst neu. Jede Minute prüft er mit `radarauditor worker alive`, ob der Worker noch arbeitet.

## Bedienung

Der RadarAuditor hat keine eigene Oberfläche. Man bedient ihn über zwei Programme der Firma auf demselben Server. Beide sind nur im privaten Netz erreichbar und gehören nicht zu diesem Repository.

| Programm | Was man dort tut |
|---|---|
| Kundenverwaltung, Bereich Audits | Audit starten (`public.start_field_audit`), Übersicht, Aufträge, Prüfergebnisse, Antworten im Qualitäts-Audit eintragen, Monatslimit der Messdienste einstellen, Unterlagen anfordern |
| Cockpit, Radar-Überblick | Lebenszeichen des Workers, Kosten, Schätzungen, Ereignisse, Kundenliste, Kunde aus der Kundenverwaltung übernehmen, Audit starten (`public.queue_field_audit`) |
| Befehlszeile im Container | `docker compose exec worker radarauditor …` (siehe Befehle) |

Auf Wunsch schickt der Worker kurze Meldungen per ntfy aufs Handy: Audit gestartet, fertig mit Urteil und Punkten, fehlgeschlagen mit Grund. Die Meldungen enthalten nur Text.

## Wo Claude Code arbeitet

Claude Code läuft im Worker-Container. Es meldet sich mit dem Anthropic-Console-Schlüssel des Servers an (`ANTHROPIC_API_KEY`). Die Kosten gehen vom Console-Guthaben ab.

| Aufruf | Wofür |
|---|---|
| `/auswerten <Ordner>` | Befunde, Lösungen und Berichtstexte eines Audits (Auftrag `analyse`) |
| `/optimieren <Ordner>` | Optimierungsentwürfe und Monatsservice (Auftrag `optimize`) |
| `/antworten <Ordner>` | Antwortentwürfe auf Bewertungen |
| `/qualitaet-auswerten <Ordner>` | Urteil im Qualitäts-Audit |
| `/audit-begleiten <Audit>` | Audit-Manager: begleitet ein Audit vom Sammeln bis zum Bericht |
| Kontroll-Agent | prüft jede gemessene Prüfung dreifach: gesammelt, Daten, Bewertung |
| Reparatur-Agent | übernimmt gescheiterte Teile eines Audits (Auftrag `repair`) |
| Fragen an Claude | im Bereich Claude wird Claude selbst befragt, je Frage ein eigener Lauf |
| Lebenszeichen | kurze Probe alle 10 Minuten. Ohne Antwort nimmt der Worker keine neuen Sammel-Aufträge an. |

## Dokumentation

| Dokument | Inhalt |
|---|---|
| [Betriebsanleitung](Dokumentation/BETRIEBSANLEITUNG.de.md) | ein Audit Schritt für Schritt, Angebot, Optimierung und Vorher-Nachher-Bericht |
| [Einrichtung](Dokumentation/SETUP.de.md) | Dienste, Schlüssel, `.env`, Firmendaten |
| [Server](Dokumentation/SERVER.de.md) | Betrieb auf dem Hostinger-Server: Docker, `.env`, Datenbank-Änderungen, einmalige Anmeldungen, Aktualisieren, Sicherungen |
| [Architektur](Dokumentation/ARCHITEKTUR.de.md) | Teile, Datenflüsse, Kundensuche und Monatsservice, Übergabe an Claude Code, Grenzen |
| [Kontaktwege](Dokumentation/KONTAKTWEGE.de.md) | welche Erstansprache bei der Kundensuche erlaubt ist, mit Quellen |
| [Ablauf eines Audits](Dokumentation/audit_ablauf.md) | die Schritte eines Audits im Überblick |
| [Datenschutz](Dokumentation/datenschutz/) | Verzeichnis der Verarbeitungen, Ergänzung der Datenschutzerklärung, Entwurf eines Vertrags zur Auftragsverarbeitung |

## Befehle

Auf dem Server im Ordner `/opt/radarauditor`:

```
docker compose exec worker radarauditor --help
```

| Befehl | Tut |
|---|---|
| `docker compose exec worker radarauditor health` | prüft die Einstellungen und die Verbindung zu Supabase |
| `docker compose exec worker radarauditor worker run` | arbeitet die Warteschlange ab (das tut der Container von selbst) |
| `docker compose exec worker radarauditor worker alive` | prüft, ob der Worker in den letzten drei Minuten ein Lebenszeichen gegeben hat |
| `docker compose exec worker radarauditor audit run <Kunde> [--with-access]` | legt ein Audit für einen Kunden an und reiht das Sammeln ein |
| `docker compose exec worker radarauditor audit run-jobs <Audit> [--retry-failed]` | arbeitet die fälligen Aufträge eines Audits nacheinander ab |
| `docker compose exec worker radarauditor audit status <Audit>` | zeigt den Stand eines Audits und seiner Aufträge |
| `docker compose exec worker radarauditor audit events <Audit> [--problems]` | zeigt die Ereignisse eines Audits, mit `--problems` nur die Probleme |
| `docker compose exec worker radarauditor audit inspect <Audit>` | zeigt, was Auswertung und Bericht enthalten, um Lücken zu finden |
| `docker compose exec worker radarauditor audit note <Audit> <Text> [--problem]` | schreibt eine Notiz des Audit-Managers in die Ereignisse |
| `docker compose exec worker radarauditor audit conclude <Audit> <Text> --verdict ok\|incomplete\|failed` | schreibt das Schlussurteil des Audit-Managers |
| `docker compose exec worker radarauditor audit step <Audit> <Schritt>` | zeigt den gespeicherten Stand eines Messschritts |
| `docker compose exec worker radarauditor audit raw <Audit> [<Name>]` | listet die gespeicherten Rohantworten oder zeigt eine davon |
| `docker compose exec worker radarauditor audit rerun-step <Audit> <Schritt> [--change <Text>]` | wiederholt einen gescheiterten Messschritt |
| `docker compose exec worker radarauditor jobs pull` | legt wartende Auswertungen für Claude Code im Arbeitsordner ab |
| `docker compose exec worker radarauditor jobs push` | lädt fertige Auswertungen aus dem Arbeitsordner hoch |
| `docker compose exec worker radarauditor report sales <Audit>` | erstellt den Verkaufsbericht als PDF |
| `docker compose exec worker radarauditor report monthly <Audit>` | erstellt den Vorher-Nachher-Bericht als PDF |
| `docker compose exec worker radarauditor document build <Art> <Kunde> <daten.json>` | erstellt eine Unterlage, zum Beispiel Angebot, Leistungsbeschreibung, Vertrag oder Leistungsnachweis |
| `docker compose exec worker radarauditor google auth [--manual]` | erteilt einmal die Google-Erlaubnis für Audits mit Kundenzugang |
| `docker compose exec worker radarauditor social check <Website> [--name <Name>]` | sucht die Social-Media-Konten einer Website und liest ihre Zahlen |
| `docker compose exec worker radarauditor bing compare <Suchbegriff> …` | vergleicht die Bing-Treffer aus Serverbrowser und DataForSEO |
| `docker compose exec worker radarauditor keywords import <Kunde> <Datei.csv> [--nationwide]` | übernimmt Suchbegriffe aus einem Export des Google-Ads-Keyword-Planers |
| `docker compose --profile login up login` | startet den Browser zum einmaligen Anmelden |

Für Arbeit am Code auf dem eigenen Rechner: `uv sync --all-extras`, dann `uv run radarauditor …`.

## Ein Audit im Ablauf

Ausführlich: [Betriebsanleitung](Dokumentation/BETRIEBSANLEITUNG.de.md).

1. Ein Audit wird in der Kundenverwaltung oder im Cockpit gestartet. Die Datenbank legt dafür einen Sammel-Auftrag an.
2. Der Worker holt den Auftrag ab. Ist der Audit-Manager an, begleitet Claude Code mit `/audit-begleiten` das Audit bis zum Ende.
3. Vor dem ersten bezahlten Abruf schätzt der Worker die Kosten und vergleicht sie mit dem Guthaben und dem Monatslimit.
4. Der Worker sammelt die Daten: Website, Google, Maps, Bing, Apple Karten, Gelbe Seiten, Das Örtliche und die Antworten der KI-Assistenten.
5. Er bewertet jede Prüfung nach dem Prüfkatalog. Der Kontroll-Agent prüft jede gemessene Prüfung nach.
6. Claude Code schreibt mit `/auswerten` Befunde, Lösungen und Berichtstexte.
7. Der Worker erstellt den Bericht als PDF und legt ihn in der Dateiablage ab.
8. Ergebnisse, Bericht und Ereignisse stehen danach in der Kundenverwaltung und im Cockpit.

## Kontakt

RepoCity · Daniel Hütte · Münster · kontakt@repocity.io
