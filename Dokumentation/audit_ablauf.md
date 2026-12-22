---
Art: Anleitung
Zweck: Ablauf eines Audits des RadarAuditor vom Start in Kundenverwaltung, Cockpit oder Befehlszeile bis zur Auswertung – geführt vom Audit-Agenten, mit jeder Messung (Quelle, Kosten, Prüfungen)
Stand: Eingang
Version: 4
Aufruf: 
---

# Ablauf eines Audits im RadarAuditor

Leinwand: [audit_ablauf.canvas](audit_ablauf.canvas). Stand 14.12.2026.

Farben der Leinwand: grün Station, blau Messung, violett Regel für das ganze Audit.

## Ablauf in einer Zeile

Kundenverwaltung, Cockpit oder Befehlszeile → Echtzeit-Signal weckt den Audit-Agenten → Vorbereitung → Kostenvoranschlag → Probeabruf je bezahltem Messweg → alle Messungen → Bewerten → Kontrolle je Prüfung → Auswertung und Handlungsempfehlung → Bericht als PDF → Selbstprüfung → Meldung über ntfy (wenn eingerichtet) → Anzeige in Kundenverwaltung und Cockpit.

## Grundsatz

Ein Audit führt der Audit-Agent vollständig: der Audit-Manager (Claude Code mit `/audit-begleiten`) im Worker-Container auf dem Hostinger-Server. Er lässt mit `radarauditor audit run-jobs` jeden Schritt laufen, liest Ergebnisse und Ereignisse, prüft das fertige Audit und schreibt sein Urteil. Das Programm ruft die Messdienste auf, speichert jede Rohantwort und bewertet nach den Schwellen im Prüfkatalog. Der Kontroll-Agent prüft jede gemessene Prüfung. Claude Code schreibt Auswertung und Handlungsempfehlung (`/auswerten`). Der Reparatur-Agent übernimmt gescheiterte Teile. Das Programm baut den Bericht als PDF und sendet die Meldungen.

## Regeln für das ganze Audit

- **Hält nie an, wartet nie auf Daniel.** Fällt ein Messweg aus, wird er mit Grund als fehlgeschlagen vermerkt, seine Prüfungen stehen als „nicht gemessen“ mit diesem Grund im Ergebnis, das Audit läuft weiter. Einen Fehler behebt der Agent an der Ursache.
- **Keine Messung weglassen, keine Daten erfinden, keinen Fehler verschweigen.**
- **Ausfallsicherung: nur der gescheiterte Schritt startet neu.** Jedes Teilergebnis wird gespeichert, sobald es fertig ist. Erledigte Schritte werden nie wiederholt und nie neu bezahlt, auch nicht nach einem Neustart des Rechners oder Servers.
- **Gescheiterte Teile werden neu gestartet.** Scheitert ein Teil (eine Messung, das Bewerten, der Bericht, eine Meldung), läuft das Audit mit allen anderen Teilen weiter. Der gescheiterte Teil startet sofort neu: erst derselbe Weg, dann der zweite Weg. Scheitert er weiter, übernimmt der Audit-Agent genau diesen Teil: Er bekommt Fehlermeldung und Rohantwort, sucht die Ursache, führt den Teil neu aus und lässt die betroffenen Prüfungen neu bewerten. Aufgegeben wird nicht: Der Agent arbeitet an dem Teil weiter, bis er funktioniert. Nach je 5 Fehlversuchen desselben Teils steht eine Warnung als Ereignis in `audit_events` (sichtbar im Cockpit), danach geht die Arbeit weiter. Bezahlte Neuversuche sind auf 3 je Schritt begrenzt. Die Schritte der bezahlten Sichtbarkeit (Google Ads, Meta Ads) blockieren das Audit nicht: Scheitern sie, sind p1 und p2 „nicht gemessen“ mit Grund. Fehlt vor dem Start eine Datenbank-Änderung, bricht das Audit vorher mit einer deutschen Meldung ab. Ein bezahlter Neuversuch erfolgt nur, nachdem der Agent etwas an der Ursache geändert hat, zuerst als einzelner Probeabruf, und erst nach dem Lesen des Guthabens. Reicht das Guthaben nicht, steht eine Warnung mit Fehlbetrag in `audit_events`, der Teil wartet auf Guthaben (neuer Versuch nach einer Stunde), alles andere läuft weiter. Auswertung, Bericht und Schlussmeldung entstehen, sobald der Teil erledigt ist. Jeder Neustart steht als Ereignis in `audit_events` und ist im Cockpit zu sehen.
- **Kein Geld ohne Probe.** Jeder bezahlte Messweg wird zuerst mit genau einem Abruf geprüft. Der Agent sieht die Antwort selbst an. Ist sie unbrauchbar, wird dieser Weg nicht weiter bezahlt und als fehlgeschlagen mit Grund vermerkt.
- **Kein Abbruch wegen Geld.** Die Kosten werden vor dem Start hochgerechnet und mit dem Guthaben verglichen. Reicht es nicht, startet das Audit nicht: Es scheitert mit dem Grund „Kostenvoranschlag nicht gedeckt“, samt Voranschlag und Guthaben. Die Schlussmeldung über ntfy nennt den Grund, wenn ntfy eingerichtet ist.
- **Jede Rohantwort wird aufbewahrt.** Alle Antworten der Messdienste liegen unverändert im Ordner des Audits (Speicher `raw`, Unterordner je Audit). Jede Zahl im Bericht lässt sich darauf zurückführen.
- **Keine Dauerabfrage.** Der Agent startet einmal, wenn ein Audit gestartet wird: Ein Echtzeit-Signal auf neue Aufträge weckt ihn.
- **DataForSEO ist erster Weg** für Google-Suche, Google Maps und ChatGPT, immer in der schnellen Warteschlange (Ergebnis in bis zu 5 Minuten). Jede Antwort ist dort 30 Tage lang kostenlos wieder abrufbar.
- **So schnell wie möglich.** Alle Messungen, die nicht aufeinander warten müssen, laufen gleichzeitig. Es gibt keine eingebauten Pausen. Gewartet wird nur, wo ein Dienst es erzwingt (Begrenzung der Abrufe je Minute) oder eine Antwort noch nicht fertig ist. Fertige Antworten holt der Agent sofort ab.
- **Zwei Abfragen derselben Suche können unterschiedlich ausfallen.** Der Agent nennt im Bericht den Zeitpunkt jeder Abfrage.

## Stationen

### 1 · Start in Kundenverwaltung, Cockpit oder Befehlszeile

- Kundenverwaltung, Bereich Audits: Webseite-Adresse eintragen, Prüfungen an- oder abwählen. Die Datenbankfunktion `start_field_audit` legt Kunde, Standort, Suchbegriffe, Wettbewerber und das Audit an.
- Cockpit: Audit für einen bekannten Kunden starten (`queue_field_audit`).
- Befehlszeile: `docker compose exec worker radarauditor audit run <Kunde> [--with-access]`.
- Fortschritt als Ereignisse in `audit_events`, zu sehen im Cockpit.

### 2 · Wecken

- Der neue Auftrag `collect` löst ein Echtzeit-Signal aus. Der Audit-Manager im Worker startet darauf den Agenten einmal mit der Audit-Nummer (`/audit-begleiten <Audit-Nummer>`).
- Der Agent läuft über Claude Code, angemeldet mit dem Server-Schlüssel der Anthropic Console.
- Reißt das Echtzeit-Signal ab, verbindet sich der Audit-Manager selbst neu. Meldungen wie „Sammler weg/wieder da“ gibt es nicht.

### 3 · Vorbereitung

- Webseite lesen: bis 60 Seiten, `robots.txt` beachten. Titel, Beschreibung, Überschriften, Strukturdaten, Links, Bilder, Impressum, Datenschutz, Kontakt, Sitemap, eine Fehlerseite.
- Betrieb erkennen: Name, Anschrift, Telefon, Branche aus Strukturdaten, Impressum und Fußzeile, sonst über die Places-Textsuche. Fehlende Koordinaten aus Straße, Postleitzahl und Ort über OpenStreetMap.
- Suchbegriffe: die Begriffe des Kunden, getrennt in örtlich (mit Ort) und bundesweit, dazu der Betriebsname.
- Eigene Konten in sozialen Netzwerken: zuerst die Links auf der Webseite und im Impressum.

### 4 · Kostenvoranschlag

- Der Agent rechnet jeden geplanten bezahlten Abruf mit den Preisen unten durch und speichert ihn in `audit_estimates`.
- Guthaben lesen (kostenlos): DataForSEO `appendix/user_data`, Apify Monatsrest.
- Reicht das Guthaben: weiter. Reicht es nicht: kein Start, das Audit scheitert mit Voranschlag und Guthaben im Grund. Der Kostenvoranschlag ist im Cockpit zu sehen.

### 5 · Probeabruf je bezahltem Messweg

- Je bezahltem Weg genau ein Abruf mit dem Betriebsnamen oder dem Hauptsuchbegriff.
- Der Agent prüft die Antwort selbst: Kommt die echte Webseite der Treffer vor, nicht nur Weiterleitungen? Sind die Felder gefüllt? Passt die Antwort zur Frage?
- Unbrauchbar: Weg nicht weiter bezahlen, fehlgeschlagen mit Grund. Die übrigen Wege laufen weiter.

### 6 · Messungen

Alle Messungen im Einzelnen stehen unten. Alle laufen gleichzeitig an; nur Verlinkungen und Mitbewerber-Lücke warten auf die Wettbewerber aus dem Google-Profil. Jede Rohantwort wird im Ordner des Audits gespeichert.

### 7 · Bewerten

- 72 Prüfungen in 7 Bereichen (Google 32, Bing und Copilot 22, Apple 1, ChatGPT 5, Claude 4, Gelbe Seiten und Das Örtliche 2, Bezahlte Sichtbarkeit 6 mit Google Ads 4 und Meta Ads 2) aus `config\pruefkatalog.yaml`. Das Programm bewertet jede Prüfung anhand der Rohantworten und der Schwellen im Katalog: bestanden, teils, nicht bestanden, nicht gemessen mit Grund.
- Punkte: bestanden 1, teils 0,5, nicht bestanden 0. Nicht gemessene Prüfungen stehen als Zeile mit Gewicht 0 im Ergebnis. Gesamtpunkte 0 bis 100; zählt keine Prüfung, bleibt der Gesamtwert leer mit Grund.
- Geplant nicht messbar (keine Kontrolle): m1, m2, m3, p5, p6 (kein Zugang oder bezahlte Messung ausgeschaltet), b12, j9 beim ersten Audit.
- Ergebnisse in `check_results`, ein Ereignis je Prüfung in `audit_events`.

### 7a · Kontrolle je Prüfung

- Je Prüfung ein Kontrollpaket: Auftrag, Prüfungsdaten (ohne stilles Kürzen, bei Überlänge in Teilen), Regel in Alltagssprache, errechnetes Ergebnis.
- Drei Urteile mit Beleg „Feld: Wert“ aus den Prüfungsdaten: Daten korrekt eingeholt, Daten korrekt, Auswertung korrekt. Ein Haken ohne Beleg wird zum X.
- Drei Fälle: geplant nicht messbar (keine Kontrolle, Balken „fertig“, neutral); Messung gescheitert (nur das erste Urteil, „nicht gemessen“ mit Grund); gemessen (alle drei).
- Ein X nimmt die Prüfung aus Gesamtwert und Anbieterwerten. Eine Neubewertung setzt die Kontrolle zurück.
- Der Kontroll-Agent fragt Claude Code ohne Werkzeuge (`CONTROL_MODEL`). Fällt er aus, wartet er 10, 30, 60, dann je 300 Sekunden. Die Kontrolle jedes Audits läuft unabhängig und endet nie von selbst.

### 8 · Auswertung und Handlungsempfehlung

- Claude Code schreibt mit `/auswerten` die Auswertung in klaren Worten: das Wichtigste in Kürze, was schon gut ist, den Abschnitt „Bezahlte Sichtbarkeit“, die Kontrolltabelle mit Ergebnis und amtlicher Quelle je Prüfung. Die Handlungsempfehlung entsteht nur aus Prüfungen mit drei Haken, je Prüfung eine Maßnahme, sortiert nach Wirkung (Priorität 1 bis 3).
- Er prüft jeden Vorschlag gegen die Branche des Kunden. Unpassende Ergebnisse (zum Beispiel ein Mitbewerber aus einer anderen Branche) nennt er als solche und baut keine Empfehlung darauf.
- Ein Abschnitt nennt alles, was nicht oder nur teilweise gemessen werden konnte, mit Grund.
- Kostenaufstellung aller Dienste des Audits.

### 9 · Bericht als PDF

- Das Programm baut beide PDF-Dateien selbst aus den gespeicherten, kontrollierten Messungen (`radarauditor report sales`); es gibt nur diesen Weg, keine von Hand geschriebene Seite und keinen Chrome-Druck.
- Aussagen, Zahlen und Diagramme stehen nur für Prüfungen mit drei Haken; es gibt keine Prognose.
- Neben dem Gesamtwert, dem Wert je Anbieter und dem Wert je Bereich steht, aus wie vielen der wertbaren Prüfungen er stammt ("aus 12 von 56 Prüfungen"). Eine Mindestmenge gibt es nicht; ob es eine geben soll, entscheidet Daniel.
- Die Kontrolle prüft je Messschritt einmal, ob die Daten korrekt eingeholt wurden, gegen die unveränderten Antworten aller Lieferanten des Schritts (in so vielen Teilen wie nötig); das Urteil gilt für alle Prüfungen des Schritts. Für "Daten korrekt" und "Auswertung korrekt" bekommt jede Prüfung je Suchbegriff den unveränderten Trefferteil der Antwort.
- Abschnitt „Ladezeit am Handy“ aus der PageSpeed-Messung (a2, auch im Kurz-Check): Zeit, bis der Hauptinhalt steht, als Ampel nach Googles Grenzwerten aus dem Prüfkatalog (gut bis 2,5 s, verbessern bis 4 s, darüber schlecht), Google-Leistungsbewertung fürs Handy, Werte echter Besucher, wenn Google sie hat, und der Beleg von Google zu Abbrüchen nach 3 Sekunden. Die große Zahl zeigt die echten Besucher, sonst die Messung.
- k1, k2, k6, k7 und j3 haben keinen Grenzwert, kein Urteil und keine Punkte; sie zeigen den Messwert und denselben Wert der Wettbewerber aus demselben Audit.
- Zwei Dateien im Ordner `REPORT_DIR` (auf dem Server `/data/work/berichte`, ohne `REPORT_DIR` der Projektordner): `Auswertung_<Webseite>.pdf` und `Empfehlung_<Webseite>.pdf`, zum Beispiel `Auswertung_katjakarsch.de.pdf`; ist der Ordner nicht beschreibbar, scheitert der Bericht mit Fehler. Die Empfehlung nennt je Maßnahme die Zeile „Gemessen“. Ungültige Messungen nennen den Grund im Klartext, Kosten tragen Alltagsnamen.
- Dazu Ablage im Speicher `reports`, Status `reported`.

### 10 · Selbstprüfung und Urteil

- Der Agent gleicht Stichproben jeder Messung mit den Rohantworten ab: stimmt jede Zahl im Bericht?
- Prüfung mit `radarauditor audit inspect`. Urteil mit `radarauditor audit conclude`: vollständig (`ok`), unvollständig (`incomplete`, mit Lücken und Grund) oder fehlgeschlagen (`failed`). Als Ereignis „Audit-Manager: Ergebnis“ in `audit_events`.

### 11 · Meldung aufs Handy

- Über ntfy (`NTFY_SERVER`, `NTFY_TOPIC`, `NTFY_TOKEN`), nur wenn `NTFY_TOPIC` gesetzt ist; auf dem Server derzeit nicht eingerichtet. Meldungen nur als Text: Audit gestartet; fertig mit Urteil und Punkten; unvollständig oder fehlgeschlagen mit Grund. Ohne Link.
- Alle Ereignisse stehen außerdem in `audit_events` und sind im Cockpit zu sehen.

### 12 · Anzeige in Kundenverwaltung und Cockpit

- Kundenverwaltung, Bereich Audits: Übersicht, Aufträge, Prüfergebnisse mit Messwerten, nicht gemessene Prüfungen mit Grund.
- Cockpit, Radar-Überblick: Lebenszeichen des Workers, Kosten, Kostenvoranschläge, Ereignisse mit dem Urteil des Agenten.
- Bericht und Handlungsempfehlung als PDF im Speicher `reports` und im Ordner `REPORT_DIR`.

## Messungen im Einzelnen

72 Prüfungen. Schritte und Zuordnung stehen in `config\schritte.json`, die Messwege in `config\messwege.yaml`, die Bereiche im Prüfkatalog.

| Messung | Quelle | Kosten je Abruf | Prüfungen |
|---|---|---|---|
| Webseite (crawler, Schritte website und company) | Webseite selbst, bis 60 Seiten | 0 | a4 a7 a11 a12 a13 a14 a15 a16 a17 a18 b3 b4 b5 b10 b11 b12 b13 b14 b15 b16 b17 b18 b19 b20 b21 b22 b23 b24 b25 c4 |
| PageSpeed | PageSpeed Insights mobil und Desktop | 0 | a2 |
| Google-Profil (places) | Profil: Places-Schnittstelle, dann DataForSEO `business_data/google/my_business_info`, dann Google Maps im Browser; Kartensuche: DataForSEO `serp/google/maps`, dann Browser; Fragen und Bewertungen über DataForSEO | Kartenseite 0,0012 USD; Profil 0,003 USD; Fragen 0,0015 USD je 20; Bewertungen 0,0015 USD je 10 | f1 f2 f4 f5 f7 f8 f13 g1 g2 j3 |
| Google-Suche (serp) | DataForSEO `serp/google/organic`, 3 Ergebnisseiten je Begriff; Apify `apify~google-search-scraper` als zweiter Weg, Browser als dritter | 0,0012 USD je Ergebnisseite | j1 j2 j4 j6 j9 p3 p4 |
| Bing-Suche (serp, search_bing) | Bing im Browser, Seite wird gespeichert | 0 | j7 |
| Bildersuche (serp, search_images) | Apify `johnvc~google-images-api`, 40 Bilder je Hauptbegriff | 0,004 USD je Begriff | j8 |
| Verweise (paid, links) | DataForSEO Backlinks und Labs | rund 0,02 bis 0,13 USD je Anfrage | i1 j5 c12 |
| KI-Assistenten (assistants) | ChatGPT über DataForSEO `ai_optimization/chat_gpt/llm_scraper` (zweiter Weg Browser, dritter Weg OpenAI-Schnittstelle), Gemini über DataForSEO `ai_optimization/gemini/llm_scraper`, Copilot über DataForSEO `serp/bing/organic`, Claude über Claude Code mit dem Server-Schlüssel; Fragen aus `config\fragen.yaml`, je 10 Mal | ChatGPT 0,0024 USD je Antwort; Gemini 0,0024 USD je Antwort; Claude nach Verbrauch aus dem Console-Guthaben | k1 k2 k6 k7 k8 k9 k10 k11 |
| Karten und Verzeichnisse (directories) | Apple Karten über Apify `zen-studio~apple-maps-scraper-pro`, Bing Karten über `karamelo~bing-maps-scraper`, Gelbe Seiten über `apify~google-search-scraper`, Das Örtliche direkt | 0,02 USD + 0,004 USD je Ort; 0,005 USD + 0,0005 USD je Ergebnis; 0,00005 USD + 0,0045 USD je Suche (höchstens zwei); kostenlos | h1 h2 h3 h4 |
| Google Ads (ads_google) | DataForSEO `serp/google/ads_search`, Ziel ist die Domain des Betriebs | 0,0006 USD je Aufgabe | p1 |
| Meta Ads (ads_meta) | Meta-Werbebibliothek über Apify `apify/facebook-ads-scraper` | Preis nicht hinterlegt; der Schritt läuft erst, wenn ein Preis eingetragen und bestätigt ist | p2 |
| Zugang (access) | nur mit Kundenzugang, geplant nicht messbar | 0 | m1 m2 m3 p5 p6 |
### Webseite und Technik

1. Seiten abrufen, beginnend bei der Startseite, bis 60 Seiten der eigenen Domain.
2. Jede Seite ansehen: Titel, Beschreibung, Überschriften, Strukturdaten, Links, Bilder, Skripte, Fußzeile, Impressum, Datenschutz, Fehlerseite.
3. PageSpeed mobil und Desktop.
4. Wayback Machine: erste Aufnahme der Domain.

### Google-Suche

1. Probeabruf mit dem Betriebsnamen.
2. Alle Suchbegriffe über DataForSEO, 3 Ergebnisseiten je Begriff, Standort des Kunden.
3. Die echte Adresse eines Treffers steht in der angezeigten Adresse (`breadcrumb`, `website_name`), nicht im Link, der eine Weiterleitung über google.de ist.
4. Platz der eigenen Webseite je Begriff. Konten in sozialen Netzwerken zählen nicht als eigene Webseite.
5. Aus derselben Antwort: Kartenpaket, KI-Übersicht, „Weitere Fragen“, Anzeigen.
6. Begriffe ohne Antwort über Apify.

### Bing-Suche

1. Bing im Browser: nur die Suchseite öffnen, keine Abfrage zu Standardbrowser oder Standardsuche bestätigen, Cookie-Abfrage nicht annehmen, Seite speichern.
2. Hauptsuchbegriffe und Betriebsname, Platz der eigenen Webseite lesen.

### Google-Unternehmensprofil und Bewertungen

1. Kartensuche je Suchbegriff über DataForSEO, sonst im Browser: Platz des Betriebs, die ersten Betriebe der Karte.
2. Raster: dieselbe Kartensuche an Punkten rund um den Standort (Koordinaten im Auftrag).
3. Profil über die Places-Schnittstelle, dann DataForSEO, dann Google Maps im Browser: Kategorien, Beschreibung, Leistungen, Öffnungszeiten, Fotos, Merkmale.
4. Bewertungen mit Antworten des Inhabers und Fragen im Profil über DataForSEO.
5. Bis zu 3 Wettbewerber aus derselben Branche, aus der Kartensuche.
6. Kein Profil ist ein Befund, kein Ausfall.
7. Reihenfolge der Wege steht in `config\messwege.yaml`.

### Verlinkungen, Mitbewerber, Verlauf

1. Für Kunde und bis zu 3 Wettbewerber: verweisende Domains, Zahl der Begriffe mit Platzierung.
2. Mitbewerber-Lücke: Begriffe, bei denen ein Wettbewerber gefunden wird und der Kunde nicht. Der Agent prüft, ob der Wettbewerber zur Branche passt.
3. Verlauf über 12 Monate.

### Karten und Verzeichnisse

1. Apple Karten und Bing Karten über Apify, bei jedem Audit.
2. Gelbe Seiten: Die Google-Suche (Apify) findet die Eintragsseiten auf gelbeseiten.de, das Programm liest sie. Null Treffer sind ein Befund, kein Ausfall.
3. Das Örtliche: direkte Suche nach Name und Ort, kostenlos. Status 410 heißt „kein Eintrag“.
4. Gefundene Einträge: Anschrift und Telefon mit den Angaben des Betriebs vergleichen.
5. Gelbe Seiten und Das Örtliche sind Feststellungen ohne Punkte (h3, h4).

### KI-Assistenten

1. Fragen aus `config\fragen.yaml`: 3 Empfehlungsfragen, 3 Problemfragen, je 10 Mal, örtlich und bundesweit.
2. ChatGPT, Gemini, Copilot und Google KI-Modus über DataForSEO, Claude über Claude Code. Weitere Wege für ChatGPT: Browser, dann OpenAI-Schnittstelle.
3. Je Antwort: Betrieb genannt, genannte Quellen, Auszug.

### Soziale Netzwerke

1. Konten aus den Links der Webseite und des Impressums, sonst Google-Suche je Plattform mit bis zu 3 Namensvarianten.
2. Bestätigt, wenn das Konto auf die Webseite verlinkt, die Telefonnummer passt oder Name und Ort zusammen stehen.
3. Je Konto: Follower, letzter Beitrag, Beiträge in 90 Tagen, Reaktionsquote.
4. Kein Konto nach echter Suche ist ein Befund.

### Wirkung (nur mit Kundenzugang)

1. Google-Profil-Kennzahlen, Search Console, Analytics, Bewertungen mit Antworten.
2. Ohne Zugang: m1 und m2 geplant nicht messbar („nur mit Zugang zu Ihren Google-Konten messbar“), ebenso m3 (Profil im ChatGPT Business Hub) und p5 und p6 ohne Kundenzugang zu den Werbekonten.
