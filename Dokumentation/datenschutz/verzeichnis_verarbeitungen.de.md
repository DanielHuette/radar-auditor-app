# Verzeichnis der Verarbeitungstätigkeiten: RadarAuditor

**Status: Entwurf zur Prüfung.** Stand 14. Dezember 2026. Verzeichnis nach Artikel 30 der Datenschutz-Grundverordnung. Es ist ein internes Dokument und wird nicht veröffentlicht. Angaben in eckigen Klammern `[...]` sind noch einzutragen.

## Angaben zum Verantwortlichen (Artikel 30 Absatz 1 Buchstabe a)

| Angabe | Inhalt | Beleg |
|---|---|---|
| Verantwortlicher | Daniel Hütte (RepoCity), Inselgarten 25, 48151 Münster | Datenschutzerklärung der Firmenwebseite |
| Kontakt | kontakt@repocity.io | ebenda |
| Datenschutzbeauftragter | nicht benannt | ebenda |
| Gemeinsam Verantwortliche | keine im Projekt belegt | |

Betrieb: RadarAuditor läuft als Container auf einem gemieteten Server bei Hostinger ([Standort laut Hostinger-Vertrag eintragen]). Datenbank und Dateiablage laufen in einem selbst betriebenen Supabase auf demselben Server; RadarAuditor erreicht sie nur über das interne Netz der Container. Bedient wird RadarAuditor über die Kundenverwaltung und das Cockpit der Firma (eigene Programme auf demselben Server, nur im privaten Netz erreichbar, nicht Teil dieses Verzeichnisses) und über die Befehlszeile im Container.

## Gemeinsame Maßnahmen (gelten für alle Tätigkeiten, Artikel 30 Absatz 1 Buchstabe g und Artikel 32)

Die Punkte stehen hier einmal; je Tätigkeit steht darunter nur, was zusätzlich gilt.

| Bereich | Maßnahme | Beleg |
|---|---|---|
| Zugang zur Datenbank | Zeilenschutz (Row Level Security) auf den Tabellen; Schreiben für Menschen nur mit Administratorrolle, sonst nur lesend; RadarAuditor selbst meldet sich mit einer eigenen Rolle `radar_worker` an, die nur die nötigen Rechte hat | `003_security.sql`, `005_roles.sql`, `031_worker_role.sql` |
| Dateiablagen | Ablagen `raw`, `reports` und `documents` sind nicht öffentlich | `003_security.sql` |
| Server | Firewall lässt von außen nur die verschlüsselte Fernverbindung (SSH) zu; Anmeldung per SSH-Schlüssel; eigener Arbeitsbenutzer statt Administrator; Anmelde-Ansicht des Serverbrowsers nur über SSH-Tunnel; Datei mit Schlüsseln nur für den Besitzer lesbar | `SERVER.de.md` Abschnitte 2, 4, 7 |
| RadarAuditor | läuft in einem Container unter einem Benutzer ohne Administratorrechte; Claude Code erhält je Aufruf nur die nötigen Werkzeuge (für die Auswertung Lesen und Schreiben im Auftragsordner, für Testfragen nur Websuche), ohne gespeicherten Verlauf und ohne fremde Erweiterungen | `src/radarauditor/jobs/claude_code.py` |
| Wiederherstellung | Sicherung der Datenbank: [Verfahren, Rhythmus und Ablageort eintragen]; Sicherungen des Browser-Profils werden nur für den Besitzer lesbar abgelegt | `SERVER.de.md` Abschnitt 10 |
| Löschen | Angaben aus der Kundensuche löscht die Datenbank selbst (Zeitplan `radar-prospect-purge` in der Datenbank, stündlich), auch wenn RadarAuditor nicht läuft | `016_kundensuche_monatsservice.sql` |

## Tätigkeit 1: Audit eines Betriebs

| Feld | Inhalt |
|---|---|
| Zweck | Messung der Sichtbarkeit eines Betriebs bei Google, Bing, Karten und künstlicher Intelligenz (Sichtbarkeits-Audit) oder Prüfung der Qualität seiner Webseite (Qualitäts-Audit); Prüfergebnisse, Bericht als PDF, Angebot und weitere Unterlagen |
| Betroffene | Inhaber und Ansprechpartner des Auftraggebers; Personen, deren Name im Impressum der Webseite steht; Bewertende im öffentlichen Google-Profil; Mitbewerber (bei Einzelunternehmern Personen) |
| Datenarten | Betriebsname, Anschrift, Telefonnummer, Webseite, Branche, Suchbegriffe; Kontaktdaten aus der Anfrage (Name, E-Mail, Telefon, Rolle); Bewertungstext, Sterne und Zeitangabe; öffentliche Profile in sozialen Netzwerken; Anzeigen des Betriebs; Mitbewerber (Name, Kennung des Ortes, Webseite, Bewertungszahl); Platzierungen; Antworten von künstlicher Intelligenz auf Testfragen; Rohantworten aller Messdienste; im Qualitäts-Audit von Hand eingetragene Antworten (`quality_answers`) |
| Rechtsgrundlage | Auftraggeber: Artikel 6 Absatz 1 Buchstabe b; öffentliche Angaben zu Dritten: Artikel 6 Absatz 1 Buchstabe f |
| Empfänger | Hostinger (Server, Datenbank, Dateiablage); Google (PageSpeed Insights, Places); DataForSEO; Apify; Anthropic (Claude Code: Auswertung, Urteil im Qualitäts-Audit, Kontrolle der Messungen, Begleitung des Audit-Ablaufs, Reparatur gescheiterter Schritte, Testfragen an Claude); OpenAI (Ersatzweg für ChatGPT-Fragen); öffentliche Seiten im Serverbrowser (Webseite des Betriebs, Google-Suche, Google Maps, Bing, ChatGPT, Verzeichnisse); OpenStreetMap-Adresssuche (Nominatim) für Koordinaten der Anschrift |
| Drittländer | Anthropic (USA); bei Hostinger, Google, DataForSEO, Apify und OpenAI: [Standort und Garantien nach Artikel 46 laut Vertrag des Anbieters eintragen] |
| Löschfrist | im Projekt nicht festgelegt; Kundendaten und Aufträge folgen der Kundenbeziehung; wird ein Kunde gelöscht, löscht die Datenbank seine Audits mit Prüfergebnissen, Ereignissen und Kosten mit; Rohantworten bleiben unverändert beim Audit, damit jede Zahl im Bericht belegbar ist (`audit_ablauf.md`) |
| Zusätzliche Maßnahmen | Webseiten werden höchstens 60 Seiten tief gelesen und `robots.txt` wird beachtet; Tages- und Monatsgrenzen je Dienst begrenzen die Abfragen; Dateien aus der Auswertung werden gegen das Datenmodell geprüft, bevor sie gespeichert werden |

## Tätigkeit 2: Kundensuche

| Feld | Inhalt |
|---|---|
| Zweck | Betriebe mit lückenhaftem Google-Profil finden und für Brief oder persönlichen Besuch ordnen |
| Betroffene | Inhaber örtlicher Betriebe (bei Einzelunternehmern Personen), die selbst nichts mit RepoCity zu tun haben |
| Datenarten | Name, Anschrift, Telefonnummer, Webseite, Bewertungszahl, Fotoanzahl, Öffnungszeiten ja/nein, Kennung des Ortes, Rangpunkte und Gründe; Sperrliste: vereinheitlichter Name, Ort und Telefonnummer, Kennungen des Ortes |
| Rechtsgrundlage | Artikel 6 Absatz 1 Buchstabe f (DSK-Orientierungshilfe Direktwerbung, Abschnitt 1.2); Information im ersten Brief nach Artikel 14; Widerspruch nach Artikel 21 |
| Empfänger | Google (Places API, Textsuche); Hostinger (Server, Datenbank) |
| Drittländer | Google, Hostinger: [Standort und Garantien laut Vertrag eintragen] |
| Löschfrist | 24 Stunden nach dem Abruf leert die Datenbank alle Angaben aus Google; Einträge ohne Verknüpfung zur Kundenverwaltung und ohne Widerspruch löscht sie ganz (Funktion `purge_prospect_searches`, stündlich durch den Zeitplan `radar-prospect-purge` und vor jeder neuen Suche); Koordinaten werden nicht gespeichert; Kennung des Ortes, Verknüpfung und Widerspruchsmarke bleiben; die Sperrliste bleibt auch nach Löschung des Kunden in der Kundenverwaltung |
| Zusätzliche Maßnahmen | Kontaktwege nach Rechtslage (`config/kundensuche.yaml`): Brief und Besuch erlaubt, Anruf nur mit konkretem Anlass, E-Mail nicht angeboten; vor dem Anlegen in der Kundenverwaltung wird gegen die Sperrliste geprüft, im Zweifel abgelehnt |

## Tätigkeit 3: SEO-Betreuung mit Zugang zum Google-Profil

| Feld | Inhalt |
|---|---|
| Zweck | monatliche Messung mit Vorher-Nachher-Bericht; Entwürfe für Antworten auf Bewertungen, für Änderungen am Profil und für Verzeichniseinträge |
| Betroffene | Inhaber und Ansprechpartner des Betriebs; Bewertende im Profil |
| Datenarten | wie Tätigkeit 1; zusätzlich Leistungszahlen aus Unternehmensprofil und Search Console, Bewertungen mit Antworten des Inhabers, Kennung des Profils (`locations/<Nummer>`), Kennung der Analyse-Eigenschaft, Freigabeschlüssel von Google (Aktualisierungsschlüssel), im Datenmodell Felder für WordPress-Benutzer und verschlüsseltes Anwendungspasswort; Entwürfe in `optimization_changes` (Vorher- und Nachher-Text) und in Dokumenten (Antwortentwürfe, Verzeichniseinträge) |
| Rechtsgrundlage | Artikel 6 Absatz 1 Buchstabe b |
| Empfänger | Google (Unternehmensprofil, Search Console, Google-Anmeldung); Anthropic (Claude Code: Optimierungsentwürfe, Antwortentwürfe); Hostinger |
| Drittländer | wie Tätigkeit 1 |
| Löschfrist | im Projekt nicht festgelegt; der Betrieb kann die Freigabe in seinem Google-Profil jederzeit zurücknehmen |
| Zusätzliche Maßnahmen | Der Betreiber entscheidet jeden Entwurf einzeln; Entwürfe für Bewertungsantworten gehen nicht an Google |

## Tätigkeit 4: Kostenbuchung

| Feld | Inhalt |
|---|---|
| Zweck | Tages- und Monatsgrenzen je Messdienst einhalten, Kosten je Audit zuordnen |
| Betroffene | keine unmittelbar; über die Audit-Nummer mit dem Betrieb verknüpft |
| Datenarten | Tag, Dienst, Zahl der Abfragen (`source_usage`); je Audit Dienst, Abfragen, Kosten, Textbausteine ein und aus (`audit_costs`); Schätzungen je Audit (`audit_estimates`) |
| Rechtsgrundlage | Artikel 6 Absatz 1 Buchstabe f (Kostenkontrolle) |
| Empfänger | Hostinger |
| Drittländer | [Standort laut Hostinger-Vertrag eintragen] |
| Löschfrist | `audit_costs`, `audit_estimates` und `audit_events` werden mit dem Audit gelöscht (Löschweitergabe an das Audit); `source_usage` ohne Personenbezug, keine Frist |

## Tätigkeit 5: Zugang der Bedienenden

| Feld | Inhalt |
|---|---|
| Zweck | Bedienung von RadarAuditor durch den Betreiber und weitere berechtigte Personen über Kundenverwaltung und Cockpit |
| Betroffene | Bedienende (Betreiber, weitere Nutzer) |
| Datenarten | Benutzerkennung und Zuordnung zur Administratorrolle (`app_admins`); Anmeldedaten verwaltet die Anmeldung des selbst betriebenen Supabase auf dem Server |
| Rechtsgrundlage | Artikel 6 Absatz 1 Buchstabe b beziehungsweise f |
| Empfänger | Hostinger |
| Drittländer | [Standort laut Hostinger-Vertrag eintragen] |
| Löschfrist | solange das Konto besteht; die Rollenzuordnung wird mit dem Konto gelöscht |
| Zusätzliche Maßnahmen | siehe gemeinsame Maßnahmen: Rollen, Zeilenschutz; Kundenverwaltung und Cockpit nur im privaten Netz |

## Tätigkeit 6: Benachrichtigung (optional)

| Feld | Inhalt |
|---|---|
| Zweck | kurze Meldung an den Betreiber, dass ein Audit gestartet, fertig (mit Urteil und Punkten) oder fehlgeschlagen ist (mit Grund) |
| Betroffene | geprüfte Betriebe (bei Einzelunternehmern Personen) |
| Datenarten | Name des Betriebs, Stand des Audits, Punkte, Fehlergrund; kein Link |
| Rechtsgrundlage | Artikel 6 Absatz 1 Buchstabe f (Betriebsüberwachung) |
| Empfänger | ntfy ([Anbieter oder eigener Server eintragen, sobald eingerichtet]) |
| Drittländer | [eintragen, sobald eingerichtet] |
| Löschfrist | [Aufbewahrung beim ntfy-Dienst eintragen, sobald eingerichtet] |
| Zusätzliche Maßnahmen | derzeit nicht eingerichtet; ohne eingetragenes Thema sendet RadarAuditor keine Meldung |

## Verzeichnis des Auftragsverarbeiters (Artikel 30 Absatz 2)

Setzt eine Agentur RadarAuditor für ihre eigenen Kunden ein, führt RepoCity ein zusätzliches Verzeichnis nach Artikel 30 Absatz 2 der Datenschutz-Grundverordnung. Je Agentur trägt es ein: Name und Kontaktdaten der Agentur, die Kategorien der Verarbeitung (Tätigkeiten 1, 3, 4 und 5 dieses Verzeichnisses), Drittlandübermittlungen (siehe Anlage "Unterauftragsverarbeiter" im Vertragsentwurf) und die Maßnahmen (Anlage "technische und organisatorische Maßnahmen"). Vorlage: `vertrag_auftragsverarbeitung_entwurf.de.md`.
