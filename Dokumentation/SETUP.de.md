# Einrichtung der Dienste

Englische Fassung: [SETUP.md](SETUP.md)

Diese Anleitung richtest du einmal ein, in dieser Reihenfolge. Den Betrieb des Workers auf dem Server beschreibt [SERVER.de.md](SERVER.de.md), die tägliche Arbeit die [Betriebsanleitung](BETRIEBSANLEITUNG.de.md). Die Klickwege entsprechen den Oberflächen der Dienste Ende 2026; heißt ein Knopf inzwischen leicht anders, such nach dem nächstliegenden Wort.

Was du am Ende hast:

| Dienst | Wofür | Was in die `.env` kommt |
|---|---|---|
| Supabase, selbst betrieben auf demselben Server | Datenbank, Dateiablage, Auftragswarteschlange | `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ROLE_TOKEN` |
| Google Cloud | Ladezeit-Messung (PageSpeed Insights), Google-Profil-Daten (Places), Zugriff bei Audits mit Kundenzugang | `GOOGLE_API_KEY`, `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` |
| DataForSEO | Suchergebnisse, Maps, Fragen an ChatGPT und Gemini, Google KI-Modus, Anzeigen | `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` |
| Apify | Google-Suche, Profile in sozialen Netzwerken | `APIFY_TOKEN` |
| OpenAI | freiwillig: Ersatzweg für ChatGPT | `OPENAI_API_KEY` |
| Anthropic Console | Claude Code im Container | `ANTHROPIC_API_KEY` |
| ntfy | freiwillig: Benachrichtigung aufs Handy | `NTFY_SERVER`, `NTFY_TOPIC`, `NTFY_TOKEN` |

Alle Schlüssel kommen nur in die `.env` auf dem Server ([SERVER.de.md](SERVER.de.md) Abschnitt 2), nie ins Repository und nie in eine Nachricht.

## 1. Supabase auf dem eigenen Server

Supabase läuft als Gruppe von Containern auf demselben Hostinger-Server (`supabase-db`, `supabase-rest`, `supabase-auth`, `supabase-storage`, `supabase-studio` und weitere). Von außen geht alles über das Gateway `supabase-envoy`. Der Worker hängt im Docker-Netz `supabase_default` und erreicht Supabase unter `http://supabase-envoy:8000`.

1. **Spiel die Datenbank-Änderungen ein.** Zuerst die Tabellen der Kundenverwaltung (Bereich `crm`); sie gehören zum Programm der Kundenverwaltung, nicht zu diesem Repository. Dann die Dateien aus `supabase/migrations/` der Reihe nach, von `001_schema.sql` bis `034_kunden_aus_kundenverwaltung.sql`. Manche Nummern gibt es nicht (008, 026 bis 029). Wie das geht, steht in [SERVER.de.md](SERVER.de.md) Abschnitt 8.
2. **Prüf die Ablagen.** In Supabase Studio links **Storage**. Dort stehen `raw`, `reports`, `documents` und `exports`, alle als privat markiert. Fehlt eine, ist `003_security.sql` nicht durchgelaufen.
3. **Trag dich als Administrator ein.** Viele Funktionen (zum Beispiel ein Audit starten) dürfen nur Administratoren aufrufen. Dein Benutzerkonto in Supabase (**Authentication** → **Users**) trägst du so ein, E-Mail anpassen:

   ```sql
   insert into public.app_admins (user_id)
   select id from auth.users where lower(email) = 'du@example.de'
   on conflict do nothing;
   ```
4. **Die Rolle `radar_worker`.** `031_worker_role.sql` legt die Datenbank-Rolle `radar_worker` an. Sie darf nur die Tabellen und Funktionen nutzen, die der Worker braucht. Der Worker meldet sich mit dem öffentlichen Schlüssel (anon) und einem signierten Token dieser Rolle an:
   - `SUPABASE_SERVICE_KEY` ist der öffentliche Schlüssel (`ANON_KEY`) aus der Einstellungsdatei des selbst betriebenen Supabase.
   - `SUPABASE_ROLE_TOKEN` ist ein Token (JWT, JSON Web Token) mit `"role": "radar_worker"`, signiert mit dem `JWT_SECRET` derselben Einstellungsdatei.

   Auf dem RepoCity-Server erzeugt `/opt/betrieb/radar_zugang.py` beides und schreibt es in die `.env` ([SERVER.de.md](SERVER.de.md) Abschnitt 2). Ist `SUPABASE_ROLE_TOKEN` leer, entscheidet allein der Schlüssel über die Rechte; das ist nicht vorgesehen.
5. **Die Adresse.** `SUPABASE_URL=http://supabase-envoy:8000`. Sie gilt nur im Docker-Netz `supabase_default`, also im Worker-Container.

## 2. Google Cloud: PageSpeed und Places

1. **Leg ein Projekt an.** Öffne https://console.cloud.google.com, oben die Projektauswahl → **New project**, Name `radarauditor`, **Create**. Danach oben dieses Projekt auswählen.
2. **Hinterleg ein Rechnungskonto.** Die Places-Schnittstelle verlangt eines, auch wenn du im monatlichen Freikontingent bleibst. Links **Billing** → **Link a billing account** und den Schritten folgen.
3. **Schalt die zwei Schnittstellen ein.** **APIs & Services** → **Library**. Nach `PageSpeed Insights API` suchen, öffnen, **Enable**. Zurück, nach `Places API (New)` suchen, öffnen, **Enable**. Achtung: nicht die alte „Places API“ ohne „(New)“.
4. **Leg den Schlüssel an und beschränk ihn.** **APIs & Services** → **Credentials** → **Create credentials** → **API key**. Den Schlüssel kopieren, dann auf ihn klicken (**Edit API key**), unter **API restrictions** **Restrict key** wählen, **PageSpeed Insights API** und **Places API (New)** anhaken, **Save**. Er kommt als `GOOGLE_API_KEY` in die `.env`. Ohne ihn startet der Worker nicht.

## 3. Google-Zugriff für Audits mit Kundenzugang

Ein Audit mit Zugang liest Anrufe, Routenanfragen und Website-Klicks aus dem Unternehmensprofil, Suchanfragen mit Klicks aus der Search Console, Besuche und Anfragen aus Google Analytics und die Antworten des Inhabers auf Bewertungen. Es liest sie mit **deinem** Google-Konto, das jeder Kunde als Manager des Profils und als Nutzer der Search Console und von Analytics einträgt (Anleitung für den Kunden am Ende der [Betriebsanleitung](BETRIEBSANLEITUNG.de.md#anhang-anleitung-für-den-kunden)). Du gibst RadarAuditor die Erlaubnis einmal; danach erneuert der Worker den Zugriff selbst.

1. **Schalt die sechs Schnittstellen ein.** Im Google-Cloud-Projekt aus Abschnitt 2: **APIs & Services** → **Library**, nacheinander suchen und **Enable**: `Google Search Console API`, `Google Analytics Data API`, `Business Profile Performance API`, `My Business Account Management API`, `My Business Business Information API`, `Google My Business API`.
2. **Beantrag den Zugang zu den Unternehmensprofil-Schnittstellen.** Google gibt sie erst nach einem kurzen Antrag frei: https://developers.google.com/my-business/content/prereqs öffnen, **Request access to the API** folgen und die Projektnummer eintragen (Übersicht des Projekts, **Project info**). Die Freigabe dauert einige Tage. Bis dahin stehen die Profilzahlen und die Antworten des Inhabers auf „nicht messbar“, und das Audit trägt eine Warnung; Search Console und Analytics laufen schon.
3. **Richte den Zustimmungsbildschirm ein.** **APIs & Services** → **OAuth consent screen** (neuere Oberfläche: **Google Auth Platform**). **Get started**: App-Name `RadarAuditor`, deine E-Mail als Support-Adresse, bei **Audience** **External**, Kontakt-E-Mail, zustimmen, **Create**. Unter **Audience** deine eigene Google-Adresse als **Test user** eintragen. Unter **Data access** → **Add or remove scopes** die Zeilen `.../auth/business.manage`, `.../auth/webmasters.readonly` und `.../auth/analytics.readonly` anhaken, **Update**, **Save**.
4. **Leg den Desktop-Client an.** **APIs & Services** → **Credentials** → **Create credentials** → **OAuth client ID**, **Application type** **Desktop app**, Name `RadarAuditor`, **Create**. **Client ID** und **Client secret** als `GOOGLE_OAUTH_CLIENT_ID` und `GOOGLE_OAUTH_CLIENT_SECRET` in die `.env` eintragen und den Worker neu starten.
5. **Erteil die Erlaubnis einmal.** Auf dem Server in `/opt/radarauditor`:

   ```
   docker compose -f docker-compose.yml -f docker-compose.server.yml exec -it worker radarauditor google auth --manual
   ```

   Der Befehl zeigt eine lange Adresse. Öffne sie in deinem Browser, meld dich mit dem Google-Konto an, das die Kunden eintragen, bestätige die Warnung „Google hat diese App nicht überprüft“ mit **Weiter** und erlaube alle drei Zugriffe. Danach zeigt der Browser eine Fehlerseite; deren ganze Adresse kopierst du ins Terminal. Das Terminal meldet `stored Google authorisation for 3 scopes`. Der Erneuerungsschlüssel liegt in der Datenbank (Tabelle `settings`, Schlüssel `google_oauth`).
6. **Halt den Zugriff am Leben.** Solange der Zustimmungsbildschirm im Status **Testing** steht, beendet Google die Erlaubnis nach sieben Tagen. Unter **Audience** auf **Publish app** klicken (Status **In production**); für dein eigenes Konto prüft Google nichts, die Warnung aus Schritt 5 bleibt. Meldet ein Audit „Google authorisation was revoked or expired“, Schritt 5 wiederholen.

## 4. DataForSEO

DataForSEO liefert Suchergebnisse, Google Maps, die Antworten von ChatGPT und Gemini, den Google KI-Modus und Anzeigendaten. Jede Abfrage kostet Geld.

1. Konto anlegen auf https://app.dataforseo.com und Guthaben aufladen.
2. Unter **API Access** stehen Anmeldename und das Passwort für die Schnittstelle (nicht das Konto-Passwort). Sie kommen als `DATAFORSEO_LOGIN` und `DATAFORSEO_PASSWORD` in die `.env`.
3. `DATAFORSEO_EUR_PER_USD=1` so lassen; das zählt jeden Dollar als Euro gegen die Monatsgrenze und rechnet damit vorsichtig.

Eingeschaltet und begrenzt werden die Messdienste in der Kundenverwaltung (Monatslimit der Messdienste, Eintrag `sources` in der Tabelle `settings`).

## 5. Apify

Apify übernimmt Google-Suchen der Audits und liest die Profile eines Kunden in sozialen Netzwerken (Instagram, Facebook, LinkedIn, X).

1. Konto anlegen auf https://console.apify.com.
2. Unter **Settings** → **API & Integrations** den persönlichen API-Token kopieren. Er kommt als `APIFY_TOKEN` in die `.env`.
3. `APIFY_EUR_PER_USD=1` so lassen. Leer gelassenes `APIFY_TOKEN` heißt: kein Apify-Weg.

## 6. OpenAI (Ersatzweg)

ChatGPT wird zuerst über DataForSEO gefragt, dann auf chatgpt.com im Serverbrowser. Geben beide keine Antwort, fragt der Worker über die OpenAI-Schnittstelle. Dieser Ersatzweg ist freiwillig und kostet je Abfrage Geld.

1. Auf https://platform.openai.com/api-keys **Create new secret key** klicken und den Schlüssel kopieren.
2. Er kommt als `OPENAI_API_KEY` in die `.env`. `OPENAI_MODEL` auf der Vorgabe lassen. Leer heißt: kein Ersatzweg.

## 7. Anthropic Console (Claude Code)

Claude Code läuft im Worker-Container und meldet sich mit einem Schlüssel aus der Anthropic Console an. Die Kosten gehen vom Guthaben der Console ab.

1. Auf https://console.anthropic.com anmelden, unter **Billing** Guthaben aufladen.
2. Unter **API Keys** → **Create Key** einen Schlüssel für den Server anlegen und kopieren.
3. Der Schlüssel kommt als `ANTHROPIC_API_KEY` in die `.env`. Auf dem RepoCity-Server liegt er im Tresor von Supabase unter dem Namen `anthropic_api_key`, und `/opt/betrieb/radar_zugang.py` schreibt ihn von dort in die `.env`. Eintragen in den Tresor, im SQL Editor von Supabase Studio:

   ```sql
   select vault.create_secret('<Schlüssel>', 'anthropic_api_key');
   ```
4. `ANTHROPIC_EUR_PER_USD=1` so lassen. Prüfen, ob Claude Code angemeldet ist: [SERVER.de.md](SERVER.de.md) Abschnitt 6.

## 8. ntfy (freiwillig)

Der Worker kann eine Meldung aufs Handy schicken, wenn ein Audit startet, fertig ist (mit Urteil und Punkten) oder fehlschlägt (mit Grund). Die Meldung enthält nur Text.

1. Die App ntfy aufs Handy laden.
2. In der `.env` `NTFY_TOPIC` auf einen langen, zufälligen Kanalnamen setzen und denselben Kanal in der App abonnieren. `NTFY_SERVER` bleibt `https://ntfy.sh`, oder die Adresse eines eigenen ntfy-Servers; für einen eigenen Server mit Zugangsschutz kommt dessen Token in `NTFY_TOKEN`.
3. Leeres `NTFY_TOPIC` schaltet die Meldungen ab.

## 9. Deine Firmendaten für Angebote und Verträge

Im Briefkopf von Angeboten, Leistungsbeschreibungen, Verträgen und Leistungsnachweisen stehen deine Firmendaten. Sie liegen in der Tabelle `settings` unter dem Schlüssel `supplier`. Im SQL Editor von Supabase Studio Folgendes einfügen, die Platzhalter ersetzen und **Run** klicken:

```sql
insert into settings (key, value) values ('supplier', '{
  "name": "Dein Firmenname",
  "owner": "Vorname Nachname",
  "street": "Straße 1",
  "postal_code": "48143",
  "city": "Münster",
  "email": "info@deine-domain.de",
  "phone": "0251 000000",
  "tax_number": "336/0000/0000",
  "vat_id": null,
  "iban": "DE00 0000 0000 0000 0000 00",
  "bic": "XXXXDEXXXXX",
  "bank_name": "Name deiner Bank",
  "small_business": false,
  "payment_terms_days": 14
}'::jsonb)
on conflict (key) do update set value = excluded.value;
```

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `name`, `street`, `postal_code`, `city`, `email` | ja | so, wie es oben auf jedem Dokument steht |
| `iban`, `bic`, `bank_name` | ja | deine Bankverbindung |
| `tax_number` oder `vat_id` | eins von beiden | Steuernummer vom Finanzamt oder Umsatzsteuer-Identifikationsnummer |
| `owner`, `phone` | nein | Inhaber und Telefon |
| `small_business` | nein, Vorgabe `false` | `true`, wenn du Kleinunternehmer bist (Paragraf 19 Umsatzsteuergesetz); dann ohne Umsatzsteuer |
| `payment_terms_days` | nein, Vorgabe 14 | Zahlungsziel, das im Vertrag steht, in Tagen |

Fragen: kontakt@repocity.io
