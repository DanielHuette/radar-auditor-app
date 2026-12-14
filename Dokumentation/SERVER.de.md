# Server: RadarAuditor auf dem Hostinger-Server betreiben

Englische Fassung: [SERVER.md](SERVER.md)

Jede Prüfung, Auswertung, jeder Bericht und jede Optimierung läuft im Docker-Container des Workers auf dem gemieteten Hostinger-Server (Ubuntu). Auf demselben Server läuft das selbst betriebene Supabase mit Datenbank und Dateiablage. Gestartet und angesehen werden Audits in der Kundenverwaltung und im Cockpit der Firma; beide gehören nicht zu diesem Repository. Wie du die Dienste und Schlüssel einrichtest, steht in [SETUP.de.md](SETUP.de.md).

## 1. Was auf dem Server läuft

| Teil | Wo | Wozu |
|---|---|---|
| Ordner `/opt/radarauditor` | Server | Programmstand, `docker-compose.yml`, `docker-compose.server.yml`, `.env` |
| Container `radarauditor-worker-1` | Compose-Projekt `radarauditor`, Dienst `worker`, Abbild `radarauditor-worker:latest` | holt Aufträge aus der Datenbank und arbeitet sie ab |
| Dienst `login` | nur bei Bedarf (Profil `login`) | sichtbarer Browser für die einmalige Anmeldung |
| Docker-Netz `supabase_default` | Server | verbindet den Worker mit Supabase |
| Supabase | Container `supabase-db`, `supabase-rest`, `supabase-auth`, `supabase-storage`, `supabase-studio` und weitere, Zugang über `supabase-envoy` | Datenbank, Dateiablage, Auftragswarteschlange |

Im Abbild stecken Python 3.12, uv, Node 24, Claude Code, Playwright-Chromium und für die Anmeldung Xvfb mit noVNC. Im Container arbeitet der Benutzer `radar` (UID 1000).

## 2. Ordner und `.env`

Alles liegt in `/opt/radarauditor`. Die Datei `.env` dort entsteht aus `.env.example`:

```
cd /opt/radarauditor
cp .env.example .env
chmod 600 .env
```

Die `.env` enthält Schlüssel. Sie bleibt auf dem Server, wird nie ins Repository übernommen und nie in Nachrichten kopiert.

Die wichtigsten Zeilen:

| Variable | Was hineingehört |
|---|---|
| `SUPABASE_URL` | `http://supabase-envoy:8000`, die Adresse des Supabase-Zugangs im Docker-Netz |
| `SUPABASE_SERVICE_KEY` | der öffentliche Schlüssel (anon) des selbst betriebenen Supabase |
| `SUPABASE_ROLE_TOKEN` | das signierte Token der Rolle `radar_worker` ([SETUP.de.md](SETUP.de.md) Abschnitt 1) |
| `GOOGLE_API_KEY` | Schlüssel für PageSpeed Insights und Places API (New); Pflicht |
| `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` | Zugang zu DataForSEO |
| `APIFY_TOKEN` | Zugang zu Apify |
| `OPENAI_API_KEY` | freiwillig, Ersatzweg für ChatGPT |
| `ANTHROPIC_API_KEY` | Schlüssel aus der Anthropic Console für Claude Code im Container |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | nur für Audits mit Kundenzugang |
| `NTFY_SERVER`, `NTFY_TOPIC`, `NTFY_TOKEN` | freiwillig, Benachrichtigung aufs Handy; leeres `NTFY_TOPIC` schaltet sie ab |
| `EVENT_ENDPOINT` | Empfangsadresse der Kundenverwaltung für Ereignisse; leer schaltet die Zustellung ab |

Alle übrigen Zeilen erklärt `.env.example`; leer gelassen gilt die Vorgabe des Programms. Folgende Werte setzen die Compose-Dateien im Container selbst, egal was in der `.env` steht: `BROWSER_PROFILE_DIR=/data/browser-profile`, `RADAR_WORK_DIR=/data/work`, `ANALYSIS_PROJECT_DIR=/project`, `CLAUDE_CONFIG_DIR=/home/radar/.claude` und auf dem Server `REPORT_DIR=/data/work/berichte`.

**Kurzweg auf dem RepoCity-Server.** Das Programm `/opt/betrieb/radar_zugang.py` füllt die `.env` und startet den Worker:

```
sudo python3 /opt/betrieb/radar_zugang.py
```

Es setzt `SUPABASE_URL` auf `http://supabase-envoy:8000`, nimmt den öffentlichen Schlüssel aus der Supabase-Einstellung, erzeugt einmal das Token der Rolle `radar_worker`, holt den Anthropic-Schlüssel aus dem Tresor von Supabase (Eintrag `anthropic_api_key`) und fragt die Zugänge von Google, DataForSEO, Apify und OpenAI ab, ohne sie anzuzeigen. Nur Enter behält einen gespeicherten Wert. Danach startet es den Dienst `worker`.

## 3. Starten

Im Ordner `/opt/radarauditor`:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
```

`docker-compose.server.yml` hängt `worker` und `login` an das vorhandene Netz `supabase_default`; über dieses Netz erreicht der Worker `supabase-envoy`. Das Netz legt Supabase an; fehlt es, bricht der Start mit einer Meldung ab.

Der erste Bau dauert einige Minuten (Chromium, Claude Code, Python-Pakete). Der Container startet nach einem Neustart des Servers von selbst (`restart: always`).

Alle folgenden Befehle laufen in `/opt/radarauditor`.

## 4. Speicherbereiche und Projektordner

| Was | Im Container | Inhalt |
|---|---|---|
| Speicherbereich `radarauditor_browser-profile` | `/data/browser-profile` | Cookies und Anmeldungen des Serverbrowsers |
| Speicherbereich `radarauditor_work` | `/data/work` | Übergabeordner laufender Aufträge, fertige Berichte vor dem Hochladen (`/data/work/berichte`), Lebenszeichen-Datei |
| Projektordner `/opt/radarauditor` | `/project` | Arbeitsordner von Claude Code mit `.claude/commands`, `skills/` und `SKILL.md` |

Der Projektordner kommt über `PROJECT_DIR` hinein; ohne Angabe ist es der Ordner, in dem du den Compose-Befehl startest. Weil die Berichte auf dem Server in `/data/work/berichte` entstehen, muss der Containerbenutzer im Projektordner nicht schreiben dürfen.

## 5. Zustand und Protokoll

```
docker ps --filter name=radarauditor
docker compose -f docker-compose.yml -f docker-compose.server.yml logs -f worker
```

`docker ps` zeigt `radarauditor-worker-1` erst mit `(health: starting)`, dann mit `(healthy)`. Die Gesundheitsprüfung im Abbild ruft jede Minute `radarauditor worker alive` auf. Sie schlägt fehl, wenn der Worker drei Minuten lang kein Lebenszeichen gespeichert hat; dann zeigt Docker `(unhealthy)`, und das Protokoll nennt den Grund.

Im Protokoll steht nach dem Start `Worker started, polling every 15 seconds`. Mit Strg+C verlässt du das Protokoll; der Worker läuft weiter.

Die Rohwerte des Lebenszeichens stehen in der Datenbank:

```sql
select value from settings where key = 'worker_heartbeat';
```

Unter `capabilities` stehen `chromium`, `claude_cli`, `claude_logged_in`, `browser_profile` und `analysis_available`. Sind alle `true`, ist der Worker vollständig bereit. Die Kundenverwaltung und das Cockpit zeigen dasselbe Lebenszeichen an.

Befehle des Programms rufst du im laufenden Container auf, zum Beispiel:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml exec worker radarauditor health
docker compose -f docker-compose.yml -f docker-compose.server.yml exec worker radarauditor audit status <Audit>
```

## 6. Claude Code im Container

Claude Code ist im Abbild installiert und meldet sich mit dem Schlüssel aus der Anthropic Console an (`ANTHROPIC_API_KEY`). Die Kosten gehen vom Guthaben der Console ab; `ANTHROPIC_EUR_PER_USD` rechnet sie in Euro um. Das Programm ruft Claude Code für die Auswertung (`/auswerten`), die Optimierung (`/optimieren`), Antwortentwürfe auf Bewertungen (`/antworten`), das Urteil im Qualitäts-Audit (`/qualitaet-auswerten`), den Audit-Manager (`/audit-begleiten`), den Kontroll-Agenten, den Reparatur-Agenten und für die Fragen an Claude im Bereich Claude auf.

Prüfen:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml exec worker claude auth status
```

Die Antwort zeigt `"loggedIn": true` und `"authMethod": "api_key"`. Alle zehn Minuten schickt der Worker eine kurze Probe an Claude Code. Antwortet es nicht, nimmt der Worker keine neuen Audits an; im Protokoll steht dann `No new audits while Claude Code is unavailable: …`.

## 7. Einmalige Anmeldung im Serverbrowser

Der Worker liest manche Seiten (ChatGPT, Google) in einem dauerhaften Chromium-Profil. Du meldest dich einmal in einer sichtbaren Ausgabe genau dieses Browsers an. Das Bild kommt über noVNC auf `127.0.0.1:6080` und ist nur durch einen SSH-Tunnel erreichbar.

1. **Auf deinem PC** ein Terminal öffnen, den Tunnel starten und offen lassen:

   ```
   ssh -L 6080:127.0.0.1:6080 <benutzer>@<server>
   ```
2. **Auf dem Server** den Worker anhalten, weil beide dasselbe Profil nutzen, und den Anmelde-Browser starten:

   ```
   cd /opt/radarauditor
   docker compose -f docker-compose.yml -f docker-compose.server.yml stop worker
   docker compose -f docker-compose.yml -f docker-compose.server.yml --profile login run --rm --service-ports login
   ```

   Es erscheint `Browser ready: open http://localhost:6080/vnc.html through the SSH tunnel.`
3. **Auf deinem PC** http://localhost:6080/vnc.html öffnen und **Connect** klicken. Ein Chromium-Fenster mit zwei Reitern erscheint:
   - **chatgpt.com**: mit dem OpenAI-Konto anmelden.
   - **google.de**: mit dem Google-Konto anmelden. Google fragt vielleicht auf dem Handy nach, weil der Server ein neues Gerät ist; bestätige das.
4. **Schließ das Chromium-Fenster.** Im Server-Terminal steht `Browser closed, profile saved in /data/browser-profile.`, der Anmelde-Container beendet sich.
5. **Start den Worker wieder** und schließ den Tunnel:

   ```
   docker compose -f docker-compose.yml -f docker-compose.server.yml start worker
   ```

Die Anmeldung liegt im Speicherbereich `radarauditor_browser-profile` und übersteht Neustarts und Aktualisierungen. Wiederhole sie nur, wenn eine Prüfung meldet, dass eine Seite eine Anmeldung verlangt.

## 8. Datenbank-Änderungen einspielen

Die Datenbank-Änderungen liegen in `supabase/migrations/`, nummeriert von `001` bis `034`. Manche Nummern gibt es nicht (008, 026 bis 029). Sie laufen der Reihe nach gegen die Datenbank des selbst betriebenen Supabase. Ab `006` setzen sie die Tabellen der Kundenverwaltung (Bereich `crm`) in derselben Datenbank voraus; fehlen sie, bricht `006` mit einer verständlichen Meldung ab. Spiel jede Datei nur einmal ein.

1. **Halt den Worker an**, damit er nicht mit Tabellen arbeitet, die sich gerade ändern:

   ```
   docker compose -f docker-compose.yml -f docker-compose.server.yml stop worker
   ```
2. **Spiel die neue Datei ein**, über `psql` im Container `supabase-db`:

   ```
   docker exec -i supabase-db psql -U postgres -d postgres -v ON_ERROR_STOP=1 < supabase/migrations/034_kunden_aus_kundenverwaltung.sql
   ```

   Jede Datei schreibt Zeilen wie `ALTER TABLE`, `CREATE FUNCTION` oder `DO`. Ein `ERROR:` bricht ab und nennt den Grund. Mehrere Dateien spielst du nacheinander in Nummernfolge ein. Alternativ kopierst du den Inhalt in den **SQL Editor** von Supabase Studio und klickst **Run**.
3. **Bau den Worker neu und start ihn** mit dem Programmstand, der zur Datenbank passt (Abschnitt 3).

## 9. Aktualisieren

1. Den neuen Programmstand nach `/opt/radarauditor` holen. Die `.env` dort bleibt stehen und wird nicht überschrieben.
2. Bringt der neue Stand eine neue Datei in `supabase/migrations/`, sie wie in Abschnitt 8 einspielen.
3. Neu bauen und starten:

   ```
   cd /opt/radarauditor
   docker compose -f docker-compose.yml -f docker-compose.server.yml build --pull --no-cache
   docker compose -f docker-compose.yml -f docker-compose.server.yml up -d
   docker image prune -f
   ```

`--no-cache` holt auch das neueste Claude Code. Für eine feste Claude-Code-Version baust du mit `--build-arg CLAUDE_CODE_VERSION=<Version>`. Browser-Profil und Übergabeordner bleiben in ihren Speicherbereichen erhalten.

## 10. Sicherungen

| Speicherbereich | Inhalt | Sichern |
|---|---|---|
| `radarauditor_browser-profile` | Cookies und Anmeldungen von ChatGPT und Google | ja, erspart Abschnitt 7 |
| `radarauditor_work` | Übergabeordner laufender Aufträge, nur vorübergehend | nein |

Alle Geschäftsdaten (Kunden, Audits, Ergebnisse, Berichte) liegen in der Datenbank und Dateiablage des selbst betriebenen Supabase, nicht in den Speicherbereichen des Workers. Die `.env` sicherst du getrennt und so sicher wie ein Passwort.

Das Browser-Profil sicherst du bei angehaltenem Worker, damit es vollständig ist:

```
mkdir -p ~/backups
docker compose -f docker-compose.yml -f docker-compose.server.yml stop worker
docker run --rm -v radarauditor_browser-profile:/volume:ro -v ~/backups:/backup debian:bookworm-slim \
  tar czf /backup/browser-profile-$(date +%F).tar.gz -C /volume .
docker compose -f docker-compose.yml -f docker-compose.server.yml start worker
chmod 600 ~/backups/*.tar.gz
```

Das Archiv enthält Anmeldungen: bewahre es so sicher auf wie ein Passwort. Zurückspielen:

```
docker compose -f docker-compose.yml -f docker-compose.server.yml up --no-start
docker run --rm -v radarauditor_browser-profile:/volume -v ~/backups:/backup debian:bookworm-slim \
  sh -c "tar xzf /backup/browser-profile-<Datum>.tar.gz -C /volume && chown -R 1000:1000 /volume"
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d
```

## 11. Wenn etwas nicht geht

| Was du siehst | Grund und Abhilfe |
|---|---|
| `docker ps` zeigt `(unhealthy)` | drei Minuten kein Lebenszeichen; das Protokoll nennt den Grund (Supabase nicht erreichbar, falscher Schlüssel, falsches Token) |
| Protokoll: `missing environment variables: …` | die genannte Zeile in der `.env` ist leer; ausfüllen und mit `up -d` neu starten |
| Start bricht ab: Netz `supabase_default` fehlt | Supabase läuft nicht; erst Supabase starten |
| Protokoll: `No new audits while Claude Code is unavailable` | `ANTHROPIC_API_KEY` fehlt oder ist ungültig, oder das Guthaben der Anthropic Console ist aufgebraucht; `claude auth status` prüfen (Abschnitt 6) |
| Anmelde-Container: `error: no Playwright Chromium` | der Bau des Abbilds wurde unterbrochen; mit `build --no-cache` neu bauen |
| http://localhost:6080 lädt nicht | der SSH-Tunnel aus Abschnitt 7 ist nicht offen, oder der Anmelde-Container läuft nicht |

Fragen: kontakt@repocity.io
