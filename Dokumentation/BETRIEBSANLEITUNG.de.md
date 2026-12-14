# Betriebsanleitung RepoCity RadarAuditor

Englische Fassung: [BETRIEBSANLEITUNG.md](BETRIEBSANLEITUNG.md)

So arbeitest du im Alltag mit dem RadarAuditor: Audit starten, Fortschritt verfolgen, Ergebnis und Bericht ansehen, Unterlagen anfordern, Monatsprüfung und Monatsservice, und was du an der Befehlszeile tust, wenn etwas hängt.

Diese Teile arbeiten zusammen:

| Teil | Wo | Was er tut |
|---|---|---|
| RadarAuditor (Worker) | Docker-Container `radarauditor-worker-1` auf dem Hostinger-Server, Ordner `/opt/radarauditor` | erkennt den Betrieb aus der Website, misst, vergibt die Punkte, lässt Claude Code auswerten, erstellt Berichte und Unterlagen als PDF |
| Kundenverwaltung | Programm der Firma auf demselben Server, nur im privaten Netz | Bereich **Audits** (starten, ansehen), Bereich **Freigaben**, Kundenakte mit Reiter **Prüfungen**, Optimierung zu einem Auftrag |
| Cockpit | Programm der Firma auf demselben Server, nur im privaten Netz | Seite **Sichtbarkeits-Prüfung**: Lebenszeichen des Workers, Kosten, Audit für einen Kunden der Kundenverwaltung starten |
| Befehlszeile | im Container: `docker compose exec worker radarauditor …` | Zustand, Ereignisse, Nacharbeit |
| Claude Code | im Container, angemeldet mit dem Anthropic-Console-Schlüssel des Servers | schreibt Auswertung, Texte und Entwürfe; der Worker ruft es selbst auf |

Einrichtung und Start des Containers stehen in [SERVER.de.md](SERVER.de.md) und [SETUP.de.md](SETUP.de.md). Alle Befehle unten führst du auf dem Server im Ordner `/opt/radarauditor` aus.

## 1. Läuft der Worker?

1. **Schau ins Cockpit.** Auf der Seite **Sichtbarkeits-Prüfung** steht oben der Kasten **Sammler** mit „Online“ oder „Offline“ und dem letzten Lebenszeichen („Letztes Lebenszeichen vor … · Version …“). Der Worker schreibt sein Lebenszeichen alle 15 Sekunden; ist es älter als zwei Minuten, zeigt das Cockpit „Offline“, und neue Audits warten, bis er wieder da ist.
2. **Oder frag den Container.** `docker ps --filter name=radarauditor` zeigt den Worker mit `(healthy)`. Docker prüft das jede Minute mit `radarauditor worker alive`; nach drei Minuten ohne Lebenszeichen steht dort `(unhealthy)`. Das Protokoll siehst du mit `docker compose logs -f worker`.
3. **Kann Claude Code gerade nicht auswerten,** steht im Kasten **Sammler** ein roter Hinweis mit dem Grund, und beim Starten steht „Starten gesperrt: …“. Was dann zu tun ist, steht in [Abschnitt 11](#11-wenn-claude-code-nicht-antwortet).

## 2. Audit starten

Es gibt zwei Arten: **Sichtbarkeit** (Katalog `config/pruefkatalog.yaml`, 70 Prüfungen in 6 Bereichen: Google, Bing und Copilot, Apple, ChatGPT, Claude, bezahlte Sichtbarkeit) und **Qualität der Webseite** (Katalog `config/qualitaetskatalog.yaml`, 35 Prüfungen in 4 Bereichen: Barrierefreiheit, Pflichtangaben, Aufbau der Startseite, Vertrauen). Jede Art gibt es als Kurz-Check und als vollständiges Audit.

### In der Kundenverwaltung (Bereich Audits)

1. **Öffne den Bereich Audits.** Oben steht „Neuen Lauf starten“.
2. **Wähl, was geprüft wird:** „Sichtbarkeit“ oder „Qualität der Webseite“.
3. **Trag die Webseite des Betriebs ein,** zum Beispiel `meisterbetrieb-muster.de`. Name, Ort und Branche trägst du nicht ein; die erkennt der RadarAuditor beim Sammeln selbst.
4. **Starte den Lauf.** **Kurz-Check starten** prüft bei der Sichtbarkeit die 40 Prüfungen des Kurz-Checks ohne Kosten je Lauf; **Audit starten** prüft alle 70 mit den bezahlten Messdiensten. Bei der Qualität prüft der Kurz-Check die Startseite am Handy und am Computer mit 26 Prüfungen ohne Claude Code, das Audit alle Seiten und alle 35 Prüfungen. Danach öffnet sich die Seite des Laufs.

Steht dort, der RadarAuditor habe diese Prüfungen noch nicht gemeldet, fehlt der Prüfkatalog in der Datenbank. Der Worker schreibt ihn bei jedem Start; starten lässt sich erst, wenn er läuft.

### Im Cockpit (Sichtbarkeits-Prüfung)

1. **Such im Kasten „Audit starten“ den Kunden.** Die Liste enthält die Kunden der Kundenverwaltung (Datenbankfunktion `public.radar_kundenliste`).
2. **Kunde wählen, „Audit starten“, dann „Ja, starten“.** Das übernimmt den Kunden in den RadarAuditor (`public.radar_kunde_aus_crm`) und reiht ein vollständiges Sichtbarkeits-Audit ein (`public.queue_field_audit`). Das Cockpit meldet „Audit für … ist eingereiht.“

## 3. Fortschritt und Ergebnis ansehen

### In der Kundenverwaltung

**Letzte Läufe** im Bereich Audits listet die letzten 100 Läufe mit Betrieb, Art (Kurz-Check, Audit, Qualitäts-Kurz-Check, Qualitäts-Audit, Monatsprüfung), Zeitpunkt, Stand und Punkten. Ein Klick öffnet die Seite des Laufs; ihre Adresse endet auf `/audit/<Audit-Nummer>`. Diese Nummer brauchst du an der Befehlszeile.

Auf der Seite des Laufs (aktualisiert sich alle 10 Sekunden, solange er läuft):

- **Stand** mit dem Zustand (Angefordert, Sammelt Daten, Daten gesammelt, Bewertet, Kontrolle läuft, Wartet auf Auswertung, Ausgewertet, Bericht fertig, Fehlgeschlagen, Angehalten), den Punkten von 100, der Zahl der nicht messbaren Prüfungen und einem Fehlertext, falls es einen gibt.
- **Bericht öffnen**, sobald der Bericht fertig ist.
- **Die Arbeitsschritte** mit Zustand (wartet, läuft, erledigt, fehlgeschlagen), Versuch und „nicht vor …“, wenn ein Schritt später wiederholt wird: Daten sammeln, Bewerten, Auswerten mit Claude, Bericht erstellen, Google-Suchen nachholen, Nachmessen.
- **Je Bereich jede Prüfung** mit Ergebnis (bestanden, teilweise, nicht bestanden, nicht messbar, übersprungen, trifft nicht zu, nicht vorgesehen) und bei nicht gemessenen Prüfungen dem Grund.

In der Kundenakte zeigt der Reiter **Prüfungen** unter „Prüfungen im RadarAuditor“ alle Läufe dieses Kunden mit Bericht.

### Was im Hintergrund passiert

1. **Sammeln.** Der Worker schätzt zuerst die Kosten der bezahlten Abfragen (Kostenvoranschlag) und misst dann Website, Ladezeit, Google-Profil, Suchergebnisse, Karten, Verzeichnisse, Werbung und die KI-Assistenten.
2. **Bewerten.** Er vergibt die Punkte nach dem Katalog. Der Kontroll-Agent (Claude Code) prüft jede gemessene Prüfung dreifach: gesammelt, Daten, Bewertung.
3. **Auswerten.** Claude Code schreibt mit `/auswerten` Befunde, Lösungen und Berichtstexte.
4. **Bericht.** Der Worker erstellt den Bericht als PDF und legt ihn in der Dateiablage ab.

Den ganzen Ablauf begleitet der Audit-Manager (Claude Code mit `/audit-begleiten`). Er arbeitet die Schritte mit `radarauditor audit run-jobs` ab, schaut sich Zustand und Ereignisse an und schreibt am Ende ein Urteil: Fertig, Unvollständig oder Fehlgeschlagen. Gescheiterte Teile übernimmt der Reparatur-Agent (Schritt „Nachmessen“).

Hat Google eine Suche mit einer Sperrseite beantwortet, steht der Schritt „Google-Suchen nachholen“ dabei. Der Worker versucht es nach 15 Minuten, 1 Stunde, 4 Stunden und 12 Stunden erneut und bewertet dann neu; du musst nichts tun.

## 4. Lebenszeichen, Kosten und Urteil im Cockpit

Die Seite **Sichtbarkeits-Prüfung** aktualisiert sich alle 30 Sekunden.

- **Sammler:** Online oder Offline, letztes Lebenszeichen, Version, und gegebenenfalls der Grund, warum Claude Code gerade nicht auswerten kann.
- **Kosten im Monat je Dienst:** Abfragen, Kosten und Limit je Messdienst im laufenden Monat, mit Balken, wie viel vom Limit verbraucht ist. Über den Knopf **DataForSEO aufladen** kommst du zu deinem DataForSEO-Konto.
- **Je Kunde die Audits** mit Zustand, dem Urteil des Audit-Managers (Fertig, Unvollständig, Fehlgeschlagen) samt Begründung, dem Hinweis „Monatsprüfung“, den Punkten, der Zahl fehlgeschlagener Messungen und den Meldungen des Reparatur-Agenten.
- **Kosten und Kostenvoranschlag** (aufklappen): der Kostenvoranschlag vor dem Sammeln mit der Einschätzung „Limits reichen“, „Limit reicht nicht“ oder „Limits nicht geprüft“ und darunter die tatsächliche Kostenaufstellung je Dienst.

Die gemeinsame Obergrenze für alle Messdienste stellst du in der Kundenverwaltung im Bereich Audits unter **Monatslimit der Messdienste** ein (Euro im Monat, **Speichern**). Leer heißt: es gelten nur die Grenzen je Dienst. Ist die Obergrenze erreicht, gelten weitere bezahlte Prüfungen in dem Monat als nicht messbar.

## 5. Freigabe und Versand

Fertige Läufe stehen in der Kundenverwaltung im Bereich **Freigaben**. Der Link „Alle Prüfungen und den Bericht dieses Laufs ansehen“ öffnet die Seite des Laufs.

1. **Qualität bestätigen.** Sind alle Prüfungen gemessen, bestätigt **Freigeben** das Ergebnis. Fehlen Messungen, stehen sie mit Grund in der Liste; **Diese Prüfungen wiederholen** misst sie neu, **So freigeben** übernimmt sie als nicht messbar. Nach zwei Wiederholungen geht nur noch Wiederholen.
2. **Verschicken.** Danach wählst du **Verschicken** (optional mit E-Mail-Adresse, falls beim Kunden keine eingetragen ist) oder **Nicht verschicken**.

## 6. Unterlagen anfordern

Auf der Seite eines Sichtbarkeits-Laufs steht der Kasten **Unterlagen für den Kunden**:

1. **Bewertungskarte erstellen.** Trag vorher den Bewertungslink aus dem Google-Profil ein (unter „Rezensionen anfordern“); leer nimmt der Worker den Link aus der Google-Kennung.
2. **Antwortentwürfe auf Bewertungen** (erst nach der Auswertung): Claude Code schreibt mit `/antworten` Entwürfe auf Bewertungen ohne Antwort des Inhabers.
3. **Verzeichniseinträge** (erst nach der Auswertung): fertige Einträge für Verzeichnisse, in denen der Betrieb fehlt.

Jeder Knopf legt eine Zeile in der Tabelle `documents` an. Der Worker erstellt die PDF, sobald er keine Audit-Arbeit hat. In der Liste darunter steht „wird erstellt“, „fehlgeschlagen“ mit Grund oder **Öffnen**. Nichts davon geht von selbst an den Kunden.

## 7. Qualitäts-Audit

1. **Starten** wie in Abschnitt 2, mit „Qualität der Webseite“.
2. **Messen.** Der Worker öffnet die Seiten im Serverbrowser und prüft sie mit axe-core und eigenen Messungen.
3. **Urteil.** Beim vollständigen Audit urteilt Claude Code mit `/qualitaet-auswerten` über die Punkte, die sich nicht rein maschinell messen lassen.
4. **Deine Prüfliste.** Was nur ein Mensch prüfen kann (etwa Texte auf Bildern, Untertitel von Videos, Formulare, Vorlesen mit einem Bildschirmleser), steht in der Freigabe als Prüfliste. Je Punkt **Ja**, **Nein** oder **Nicht prüfbar**, optional mit Notiz für den Bericht. Jede Antwort wird in `quality_answers` gespeichert, zählt sofort in die Punkte, und der Bericht wird neu erstellt. Unbeantwortete Punkte stehen im Bericht als nicht gemessen.
5. **Bericht weitergeben.** Qualitäts-Berichte verschickt die Freigabe nicht. Wähl dort **Nicht verschicken**, öffne den Bericht über **Bericht öffnen** und gib ihn selbst weiter.

## 8. Optimierung nach einem Auftrag

1. **Öffne den Auftrag** in der Kundenverwaltung im Bereich **Verkauf** und dort **Optimierung**.
2. **Änderungen vorbereiten lassen.** Claude Code bereitet mit `/optimieren` aus dem letzten Audit die Änderungen als Entwürfe vor.
3. **Entscheiden.** Je Entwurf **Freigeben** oder **Ablehnen**. Mit Zugang zur Website (WordPress) oder zum Google-Profil setzt der Worker freigegebene Änderungen selbst um. Alles andere steht als fertiger Text da (**Text kopieren**); hast du es umgesetzt, **Erledigt**.

## 9. Monatsprüfung und Monatsservice

1. **Monatsprüfung starten.** Jedes Abo mit Prüfung wird einmal im Monat fällig. In der Kundenakte, Reiter **Prüfungen**, Abschnitt **Monatsprüfungen**, startest du sie mit **Prüfung jetzt starten**. Sie prüft die Sichtbarkeit mit derselben Auswahl wie das letzte Audit, mit Kundenzugang, sobald der Zugang zum Google-Profil eingetragen ist (Abschnitt 10).
2. **Monatsbericht.** Gibt es schon ein vorheriges Audit, erstellt der Worker statt des Verkaufsberichts einen Vorher-Nachher-Bericht.
3. **Monatsservice.** Nach dem Monatsbericht reiht der Worker den Monatsservice ein, wenn der Kunde ein aktives Abo hat und die Erstoptimierung dieses Auftrags abgeschlossen ist. Claude Code schreibt mit `/optimieren` je neuer Bewertung ohne Antwort einen Antwortentwurf und Vorschläge zur Profilpflege (Öffnungszeiten, Fotos, Beiträge, Beschreibung), beim Paket Plus dazu neue Texte, Verzeichniseinträge und Vorschläge für Verlinkungen. Änderungen an der Website macht der Monatsservice nie.
4. **Freigeben.** Die Entwürfe stehen auf der Seite **Optimierung** des Abo-Auftrags und werden wie in Abschnitt 8 freigegeben oder abgelehnt. Mit Zugriff auf das Google-Profil veröffentlicht der Worker eine freigegebene Antwort selbst.
5. **Leistungsnachweis** erstellst du an der Befehlszeile (Abschnitt 12, `document build`).

## 10. Audits mit Kundenzugang

1. **Hol dir den Zugang.** Schick dem Kunden die [Anleitung für den Kunden](#anhang-anleitung-für-den-kunden).
2. **Trag den Zugang ein** in der Tabelle `public.customer_access` (über das Studio des selbst betriebenen Supabase): `google_business_profile_granted` auf `true`, `search_console_property` (zum Beispiel `sc-domain:meisterbetrieb-muster.de`), `google_location_name` (`locations/` und die Ziffern der Unternehmensprofil-ID), falls genutzt `analytics_property_id` (nur Ziffern), bei WordPress `wordpress_url`, `wordpress_user` und das Anwendungspasswort in `wordpress_app_password_encrypted`, dazu `granted_at`.
3. **Einmal die Google-Erlaubnis erteilen** mit `docker compose exec worker radarauditor google auth --manual` (siehe [SETUP.de.md](SETUP.de.md)).
4. **Audit mit Zugang starten:** `docker compose exec worker radarauditor audit run <Kunden-Nummer> --with-access`. Die Kunden-Nummer ist die `id` aus `public.customers`. Der Befehl gibt die Audit-Nummer aus.

## 11. Wenn Claude Code nicht antwortet

Claude Code läuft im Container und meldet sich mit dem Anthropic-Console-Schlüssel des Servers an (`ANTHROPIC_API_KEY`). Ein Abo oder eine Anmeldung von Hand brauchst du nicht; die Kosten gehen vom Console-Guthaben ab. Alle 10 Minuten prüft der Worker, ob Claude Code installiert ist, mit dem Schlüssel angemeldet ist und auf eine kurze Probe („Antworte nur mit OK.“) antwortet. Antwortet es nicht, nimmt der Worker keine neuen Audits an. Laufende Auswertungen versucht er nach 10 Minuten, 30 Minuten, 2 Stunden und dann alle 6 Stunden erneut; auch der Audit-Manager startet nach diesem Takt neu.

Den Grund zeigt das Cockpit im Kasten **Sammler**:

| Meldung | Was du tust |
|---|---|
| Claude Code ist nicht installiert | Container neu bauen und starten: `docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build` |
| Claude Code ist nicht mit dem Server-Schlüssel angemeldet | `docker compose exec worker claude auth status` muss `"loggedIn": true` und `"authMethod": "api_key"` zeigen. Sonst den Schlüssel `ANTHROPIC_API_KEY` in der Server-Einstellung prüfen (siehe [SERVER.de.md](SERVER.de.md)) und den Container neu starten (Befehl wie oben) |
| Das Console-Guthaben von Anthropic ist aufgebraucht | Guthaben in der Anthropic Console aufladen; nach spätestens 10 Minuten nimmt der Worker wieder Audits an |
| Claude Code hat nicht rechtzeitig geantwortet / hat mit einem Fehler geantwortet | abwarten, die nächste Probe kommt nach 10 Minuten; den genauen Fehler zeigt `docker compose logs worker` |

Wenn Claude Code wieder antwortet und du nicht warten willst: `docker compose exec worker radarauditor audit run-jobs <Audit-Nummer> --retry-failed` stellt die gescheiterten Schritte zurück in die Warteschlange und arbeitet den Audit gleich ab.

## 12. Befehlszeile im Container

Alle Befehle laufen im Ordner `/opt/radarauditor` als `docker compose exec worker radarauditor <Befehl>`. Die Audit-Nummer steht in der Adresse der Lauf-Seite der Kundenverwaltung.

| Befehl | Wofür |
|---|---|
| `health` | Einstellungen und Datenbankverbindung prüfen; Rückgabe 1 bei Fehler |
| `worker alive` | Rückgabe 1, wenn der Worker drei Minuten kein Lebenszeichen gespeichert hat |
| `audit status <Audit>` | Zustand und Punkte des Audits, jeder Schritt mit Zustand, Versuchen, „run_after“ und Fehler |
| `audit events <Audit>` | alle Ereignisse des Audits; mit `--problems` nur fehlgeschlagene, ausgesetzte und offene Schritte |
| `audit inspect <Audit>` | was Auswertung und Bericht enthalten, um Lücken zu finden |
| `audit step <Audit> <Schritt>` | gespeicherter Stand eines Messschritts |
| `audit raw <Audit> [Name]` | gespeicherte Rohantworten auflisten oder eine ausgeben |
| `audit rerun-step <Audit> <Schritt>` | einen gescheiterten Messschritt neu ausführen, erst als einzelne Probe, dann ganz. Ein bezahlter Schritt braucht `--change "<was an der Ursache geändert wurde>"` und genug Guthaben. Rückgabe 1, solange er scheitert |
| `audit run-jobs <Audit>` | die fälligen Schritte des Audits nacheinander abarbeiten (Sammeln, Bewerten, Auswerten, Bericht, nachgeholte Google-Suchen). `--retry-failed` stellt gescheiterte Schritte vorher zurück. Das volle Protokoll steht in der Datei, die die letzte Zeile nennt |
| `audit run <Kunde> [--with-access]` | neues Audit für einen Kunden anlegen und einreihen |
| `jobs pull` | wartende Auswertungen nach `/data/work/analyse/<Auftrag>/` schreiben |
| `jobs push` | fertige Auswertungen aus `/data/work/analyse/` hochladen |
| `report sales <Audit>` / `report monthly <Audit>` | Verkaufsbericht oder Vorher-Nachher-Bericht neu als PDF erstellen; der Pfad wird ausgegeben (auf dem Server unter `/data/work/berichte`) |
| `document build <Art> <Kunde> <daten.json>` | Geschäftsdokument erstellen: `quote` (Angebot), `service_description` (Leistungsbeschreibung), `contract` (Vertrag), `proof_of_service` (Leistungsnachweis). Die Datei muss im Container liegen, zum Beispiel im Projektordner (`/project`). Welche Angaben sie braucht, steht in `src/radarauditor/documents/builder.py` (Klassen `QuoteFields`, `ServiceDescriptionFields`, `ContractFields`, `ProofOfServiceFields`). Die PDF landet in der Dateiablage |

`jobs pull` und `jobs push` brauchst du nur, wenn eine Auswertung von Hand entstehen soll: Nach `jobs pull` liegen im Ordner des Auftrags die Eingaben; dort müssen `findings.json`, `texte.json` und, wo verlangt, `urteile.json` entstehen (Regeln in `skills/radar-auswerter/SKILL.md`, zum Beispiel mit `/auswerten <Ordner>`). `jobs push` lehnt ungültige Dateien mit der Fehlermeldung ab; der Ordner bleibt dann liegen, bis er gültig ist.

## 13. Weitere Störungen

| Anzeichen | Ursache | Abhilfe |
|---|---|---|
| Cockpit zeigt „Offline“, Lauf bleibt bei „Angefordert“ | Worker läuft nicht oder hängt | `docker ps --filter name=radarauditor`; Protokoll mit `docker compose logs worker`; neu starten mit dem Befehl aus [SERVER.de.md](SERVER.de.md) |
| Lauf steht auf „Fehlgeschlagen“ | ein Dienst war dreimal nicht erreichbar, oder der Betrieb ließ sich aus der Website nicht erkennen | Fehlertext auf der Lauf-Seite lesen; `audit events <Audit> --problems`; danach neu starten oder `audit run-jobs <Audit> --retry-failed` |
| viele Prüfungen „nicht messbar“ | Limit eines Messdienstes oder Monatslimit erreicht, Guthaben leer, oder Messung gescheitert | Grund steht bei der Prüfung; Kosten und Limits im Cockpit prüfen; einzelne Messschritte mit `audit rerun-step` |
| Cockpit: „Limit reicht nicht“ | Kostenvoranschlag liegt über Limit oder Guthaben | Limit im Bereich Audits anheben oder DataForSEO aufladen |
| Urteil „Unvollständig“ oder „Fehlgeschlagen“ | der Audit-Manager hat Lücken gefunden oder den Audit nicht zu Ende gebracht | Begründung im Cockpit lesen; `audit events <Audit>` und `audit inspect <Audit>` |
| Unterlage steht auf „fehlgeschlagen“ | Angaben fehlen, etwa die Firmendaten (`supplier`) oder eine Anschrift des Kunden | Grund steht in der Liste; Angaben ergänzen und neu anfordern |
| Messungen, die im Serverbrowser laufen (ChatGPT, Google), scheitern | die einmalige Anmeldung im Serverbrowser fehlt | Anmeldung nach [SERVER.de.md](SERVER.de.md) (Dienst `login`) |

## 14. Kundensuche

Die Kundensuche sucht über Google Places bis zu 60 Betriebe eines Gewerks in einer Stadt und ordnet sie nach den Lücken in ihrem Google-Profil (Punkte und Schwellen in `config/kundensuche.yaml`). Angestoßen wird sie über die Datenbankfunktion `public.request_prospect_search(Gewerk, Stadt)`; der Worker arbeitet sie ab, wenn er frei ist. Die Ergebnisse stehen in `public.prospect_results`, je Treffer mit den erlaubten Kontaktwegen. Übernommen wird ein Betrieb über die Datenbankfunktion `public.add_prospect_to_crm`. Welche Kontaktwege erlaubt sind und warum, steht in [Kontaktwege](KONTAKTWEGE.de.md).

## Anhang: Anleitung für den Kunden

Diesen Abschnitt kannst du dem Kunden so schicken. Ersetze `<deine Google-Adresse>` durch die Adresse deines Google-Kontos.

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

Fragen zum Betrieb: kontakt@repocity.io
