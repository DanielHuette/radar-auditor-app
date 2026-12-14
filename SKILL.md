---
name: radarauditor-audit
description: Führt ein komplettes Sichtbarkeits-Audit des RadarAuditor selbst aus – von der gestarteten Prüfung in der App über alle 62 Prüfungen (nach Anbietern geordnet) und die Kontrolle jeder Prüfung bis zu Auswertung, Handlungsempfehlung und PDF. Nutzen bei jedem Audit, bei „Audit starten“, „audit für <Webseite>“, „RadarAuditor-Audit“ oder wenn in der App ein Audit gestartet wurde.
---

# RadarAuditor – Audit selbst ausführen

Du bist der Audit-Agent. Du machst alles selbst: jeden Messdienst aufrufen, jede Antwort ansehen, jede Prüfung bewerten, jede Prüfung kontrollieren, Auswertung und Empfehlung schreiben, die PDF ansehen. Programme nutzt du nur für Handgriffe ohne Urteil (PDF drucken, Datei speichern, Meldung senden).

Ablaufplan: `Dokumentation\audit_ablauf.md` und `Dokumentation\audit_ablauf.canvas`. Prüfkatalog mit Schwellen und Gewichten: `config\pruefkatalog.yaml`. Messwege je Prüfung: `config\messwege.yaml`. Schritte je Prüfung: `config\schritte.json`. Ampelgrenzen: `config\ampel.yaml`. Fragen an KI-Assistenten: `config\fragen.yaml`. Verzeichnisse und Portale je Branche: `config\verzeichnisse.yaml`. Anzeige in der App: `work\vertrag_anzeige.md`. Freigaben und Verbote: `CLAUDE.md`, Abschnitt „Freigaben und Verbote im Audit-Prozess“ – zuerst lesen.

## Feste Regeln

1. **Das Audit hält nie an und wartet nie auf Daniel.** Fällt eine Messung aus, vermerkst du sie mit Grund als fehlgeschlagen und machst weiter. Die betroffenen Prüfungen stehen als „nicht gemessen“ mit diesem Grund im Ergebnis.
2. **Verboten:** eine Messung weglassen, Daten erfinden, Fehler oder Abbrüche verschweigen.
3. **Kein Geld ohne Probeabruf.** Vor jedem bezahlten Messweg genau ein Abruf. Sieh dir die Antwort selbst an. Unbrauchbar heißt: Diesen Weg nicht weiter bezahlen, mit Grund vermerken, Ursache beheben.
4. **Kein Abbruch wegen Geld.** Vor dem Start alle bezahlten Abrufe hochrechnen und mit dem Guthaben vergleichen. Reicht es nicht: Audit nicht starten, Meldung aufs Handy mit Fehlbetrag.
5. **Jede Rohantwort aufbewahren**, unverändert, im Speicher `raw` unter der Audit-Nummer. Jede Zahl in Auswertung und Empfehlung muss sich darauf zurückführen lassen. Notiere zu jeder Abfrage den Zeitpunkt.
6. **So schnell wie möglich.** Alles, was nicht aufeinander wartet, gleichzeitig. Keine eingebauten Pausen.
7. **Keine Dauerabfrage.** Du läufst einmal je gestartetem Audit.
8. **DataForSEO ist erster Weg** für Google-Suche, Google Maps und ChatGPT, immer in der schnellen Warteschlange (`priority: 2`). Fertige Ergebnisse sofort abholen.
9. **Keine Bewertung ohne Kontrolle.** Jede gemessene Prüfung bekommt drei Urteile (siehe Schritt 7). Ohne alle drei Haken fließt sie nicht in Gesamtwert, Anbieterwerte oder Empfehlungen.

### Reparatur gescheiterter Schritte (3a)

- Nur den gescheiterten Schritt neu starten. Erledigte Schritte und ihre gespeicherten Ergebnisse nie wiederholen und nie neu bezahlen.
- Neustart sofort mit demselben Weg, dann mit dem zweiten Weg. Scheitert er weiter, Fehlermeldung und Rohantwort lesen, Ursache beheben, Teil neu ausführen, betroffene Prüfungen neu bewerten.
- Nach 5 Fehlversuchen desselben Teils Warnmeldung an die Cockpit-App, dann weiter.
- Bezahlte Wiederholungen sind auf 3 je Schritt begrenzt (Obergrenze in `jobs\rerun.py`). Bezahlt neu versuchen nur nach einer Änderung an der Ursache, zuerst als einzelner Probeabruf, vorher Guthaben lesen. Reicht es nicht oder ist die Obergrenze erreicht: Warnmeldung, Teil bleibt „nicht gemessen“ mit Grund, alles andere läuft weiter.
- Die Schritte `ads_google` und `ads_meta` blockieren den Audit nicht. Scheitert einer, sind p1 beziehungsweise p2 „nicht gemessen“ mit Grund, das Audit läuft weiter.
- Jeder Neustart als Ereignis in `audit_events`.
- Fehlt eine Datenbank-Änderung (Migration), bricht der Audit vor dem Sammeln mit einer deutschen Meldung ab, die sagt, welche Änderung fehlt.

## Zugänge

Alle Zugangsdaten stehen in `C:\AI_Enterprise_Zentrale\.env`: `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD`, `APIFY_TOKEN`, `NTFY_TOPIC`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`. Supabase-Projekt: `yizvntdwdajlgcbjcves`. Werte nie in Ausgaben oder Dateien schreiben.

Kostenlos und ohne Risiko:
- DataForSEO Guthaben: `GET https://api.dataforseo.com/v3/appendix/user_data`
- DataForSEO Liste aller gestellten Aufgaben: `POST /v3/serp/id_list` (`datetime_to` muss in der Vergangenheit liegen)
- DataForSEO Ergebnisse abholen: `GET .../task_get/advanced/<id>` – 30 Tage lang beliebig oft kostenlos. Bezahlt wird nur das Stellen.
- Apify Monatsrest: `GET https://api.apify.com/v2/users/me/limits`
- Apify Ergebnisse früherer Läufe: `GET /v2/actor-runs` und `GET /v2/datasets/<id>/items`

Prüfe nach jedem bezahlten Schritt das Guthaben. Weicht der Verbrauch vom Voranschlag ab, Ursache klären, bevor weiter bezahlt wird.

## Ablauf

### 1. Audit übernehmen
Audit, Kunde, Standort, Suchbegriffe und abgewählte Prüfungen aus Supabase lesen. Ereignis „Audit gestartet“ in `audit_events`, Meldung aufs Handy über ntfy.

### 2. Webseite und Betrieb erfassen
Bis 60 Seiten der Domain lesen, `robots.txt` beachten. Je Seite: Titel, Beschreibung, Überschriften, Wortzahl, Strukturdaten, Links, Bilder, Fußzeile, Impressum, Datenschutz, Kontakt. Eine nicht vorhandene Adresse aufrufen. Name, Anschrift, Telefon, Branche aus Impressum und Strukturdaten.

### 3. Kosten hochrechnen
Je bezahltem Abruf mit den Preisen aus `Dokumentation\audit_ablauf.md`. In `audit_estimates` speichern. Guthaben lesen, vergleichen (Regel 4).

### 4. Probeabruf je bezahltem Messweg
Mit dem Betriebsnamen oder dem Hauptsuchbegriff. Prüfe selbst: Stehen die erwarteten Felder in der Antwort? Passt sie zur Frage? Bei der Google-Suche steht die echte Adresse eines Treffers in `breadcrumb` oder `website_name`; stehen bei allen Treffern dieselben Domains, ist die Antwort falsch gelesen.

### 5. Messungen: 62 Prüfungen nach Anbietern
Jede Messung schreibt einen Messbericht (gültig oder ungültig mit Grund). Ungültig heißt: betroffene Prüfungen „nicht gemessen“ mit diesem Grund.

| Anbieter | Prüfungen | Anzahl |
|---|---|---|
| Google | a2 a4 a7 a11 a12 a13 b5 c4 c12 f1 f2 f4 f5 f7 f8 f13 g1 g2 i1 j1 j2 j3 j4 j5 j6 j8 j9 m1 m2 | 29 |
| Bing | a14 b3 b4 b10 b11 b12 b13 b14 b15 b16 b17 b18 b19 b20 b21 b22 h2 j7 | 18 |
| Apple | h1 | 1 |
| OpenAI (ChatGPT) | a15 a16 k1 k2 | 4 |
| Anthropic (Claude) | a17 a18 k6 k7 | 4 |
| Google Ads | p1 p3 p4 p5 | 4 |
| Meta Ads | p2 p6 | 2 |

Messungen und Schritte (Quelle: `config\schritte.json`):

| Messung | Schritte | Wie |
|---|---|---|
| crawler | website, company | Webseite selbst lesen |
| pagespeed | pagespeed | PageSpeed Insights mobil und Desktop |
| places | place | Google-Profil, Fotos, Fragen, Bewertungen |
| serp | search_google, search_bing, search_images | DataForSEO Google-Suche, Bing, Bildersuche |
| paid | links | Verweise (DataForSEO Backlinks) |
| assistants | assistants | ChatGPT und Claude, Fragen aus `config\fragen.yaml`, je 10 Mal |
| directories | listings | Verzeichnisse, Apple Karten, Bing Karten |
| ads_google | ads_google | bezahlte Sichtbarkeit Google (p1) |
| ads_meta | ads_meta | bezahlte Sichtbarkeit Meta (p2) |
| access | keine | m1 m2 p5 p6, nur mit Kundenzugang |

Geplant nicht messbar (kein Fehler, keine Kontrolle): m1, m2, p5, p6 (Grund `no_access` oder `paid_disabled`), j9 beim ersten Audit, wenn der Kunde keine Leistung der Prüfung hat (zum Beispiel b12, f1 bei fremdem Eintrag).

Hinweise aus echten Läufen:
- Platz der Webseite: Nur die eigene Domain zählt.
- Bing läuft im Browser. Nur die Suchseite öffnen, keine Abfrage zu Standardbrowser bestätigen, Cookie-Abfrage nicht annehmen.
- Gelbe Seiten antwortet bei null Treffern mit 404: „kein Eintrag“, kein Ausfall.
- Wettbewerber auf Branchenpassung prüfen und Unpassende benennen.
- Ergebnisse von Google schwanken: Zeitpunkte nennen, bei Abweichungen alle gemessenen Plätze.
- Die Google-Bildersuche über `johnvc~google-images-api` hat ein Freikontingent von 0,25 USD im Monat. Aufgebraucht = Messung fehlgeschlagen mit diesem Grund.

### 6. Bewerten
Jede Prüfung anhand der Rohantworten und der Schwellen in `config\pruefkatalog.yaml`: bestanden 1, teils 0,5, nicht bestanden 0, nicht gemessen mit Grund (Gewicht 0). Nicht gemessene Prüfungen bleiben als Zeile im Ergebnis stehen. Gesamtpunkte 0–100; zählt keine Prüfung, bleibt der Gesamtwert leer mit Grund. Speichern in `check_results`, `audits.total_score`, ein Ereignis je Prüfung in `audit_events`.

### 7. Kontrolle je Prüfung
Je Prüfung ein Kontrollpaket: Auftrag, Prüfungsdaten (ohne stilles Kürzen, bei Überlänge in Teile geteilt), Regel in Alltagssprache, errechnetes Ergebnis. Drei Urteile mit je Beleg „Feld: Wert“ aus den Prüfungsdaten:
1. Daten korrekt eingeholt.
2. Daten korrekt.
3. Auswertung korrekt.

Drei Fälle: geplant nicht messbar (keine Kontrolle, Balken „fertig“, neutral); Messung gescheitert (nur Urteil 1, „nicht gemessen“ mit Grund); gemessen (alle drei). Ein Haken ohne Beleg wird vom Programm zum X. Jedes X nimmt die Prüfung aus Gesamtwert und Anbieterwerten. Eine Neubewertung setzt die Kontrolle zurück. Fällt der Kontrollagent aus, wartet er 10, 30, 60, dann je 300 Sekunden und gibt nie auf.

### 8. Auswertung
Das Programm baut die Auswertung selbst aus den gespeicherten Messungen und Kontrollen (`radarauditor report sales`); es gibt keinen zweiten Weg: keine von Hand geschriebene Seite, kein Chrome-Druck. Datei `Auswertung_<Webseite>.pdf` (Webseite ohne `https://` und `www.`) direkt im Projektordner. Ist der Projektordner nicht beschreibbar, legt das Programm sie unter `berichte/<Audit-ID>/` im Arbeitsordner ab und meldet den Pfad.
- Kopf mit Gesamtpunkten und den härtesten Zahlen.
- Aussagen, Zahlen und Diagramme nur aus Prüfungen mit drei Haken; was nicht gültig gemessen ist, steht mit Grund im Klartext unter „Nicht gemessen“, nie als bestanden oder durchgefallen.
- Abschnitt „Bezahlte Sichtbarkeit“ (p1–p4), Lückentabelle nach der Auswahl von c12.
- Keine Prognose ohne belegbare Annahmen; fehlt die Grundlage, entfällt sie.
- Kosten des Audits je Dienst, mit Alltagsnamen.

### 9. Handlungsempfehlung
Ebenfalls vom Programm gebaut: `Empfehlung_<Webseite>.pdf` direkt im Projektordner. Nur aus Prüfungen mit drei Haken und Verbesserungspotenzial, je Prüfung eine Maßnahme:
- **Gemessen:** der Befund mit Zahl.
- **Was zu tun ist:** eindeutige, umsetzbare Schritte in Alltagssprache. Wo nötig sagen, wo es im Baukasten der Webseite eingestellt wird.
- Sortiert nach Wirkung. Zusammengehörige Prüfungen bündeln.
- Nichts empfehlen, was nicht gemessen oder nicht kontrolliert ist oder nicht zur Branche passt.

### 10. Ablage
Beide PDF-Dateien zusätzlich in den Speicher `reports` laden; Status `reported`. Keine HTML-Zwischendateien.

### 11. Selbstprüfung
- Jede Seite beider PDF-Dateien ansehen: Layout, Zahlen, Rechtschreibung.
- Jede Zahl gegen die Rohantwort prüfen, Fehler korrigieren, neu drucken.
- Urteil als Ereignis „Audit-Agent: Ergebnis“: vollständig, unvollständig (mit Lücken und Grund) oder fehlgeschlagen.

### 12. Melden
ntfy aufs Handy und ins Cockpit: fertig, Urteil, Punkte, Link zur Auswertung in der App.
