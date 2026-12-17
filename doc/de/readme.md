# AccessCription

AccessCription ist ein NVDA-Add-on, das mithilfe von KI Bildschirme und Bilder
beschreibt, Sprache diktiert, Text umschreibt und Fragen zu Inhalten
beantwortet. Es wurde vorrangig für blinde und sehbehinderte Nutzerinnen und
Nutzer entwickelt: Jede Aktion liefert ein barrierefreies Ergebnis und kann
vorgelesen werden, während die Antwort eintrifft.

Version 1.0.0 ist die erste stabile Version. Sie bleibt **lokal zuerst**:
AccessCription lädt die Modelle einmal herunter; danach funktionieren
Beschreiben, Diktieren, Übersetzen, Umschreiben und Fragen ohne Internet,
mithilfe von llama.cpp und whisper.cpp, die vom Add-on verwaltet werden.
Es gibt keine Telemetrie und keine WebView.

Optionale Online-Modelle, standardmäßig ausgeschaltet. Wenn Sie
**Online-Modelle erlauben** in den Einstellungen (Gruppe Online-Modelle)
einschalten, kann jede Funktion auf diesem Computer oder online laufen:
Diktat und Bereinigung des Diktats und Umschreiben über Groq (derselbe Schlüssel),
Übersetzung über Microsoft Translator (ohne Schlüssel) sowie Beschreibung und
Fragen über Gemini. Online-Übersetzung, Online-Diktat und
Online-Bereinigung und Umschreiben funktionieren bereits vollständig; Beschreibung und
Fragen über Gemini funktionieren bereits vollständig, mit den
verschlüsselten Schlüsselfeldern und der Schaltfläche zum Testen des
Schlüssels in den Einstellungen. Das Gemini-Modell und das Groq-Modell
für Bereinigung und Umschreiben sind fest und werden von AccessCription
gewählt. Die Diktatbereinigung korrigiert nur; der Stil lebt im Umschreiben, das
ein Modusfenster öffnet (korrigieren, formell, locker, zusammengefasst,
ausführlich, technisch, entspannt oder freie Anweisung). Nur der Inhalt der gewählten Funktion verlässt den
Computer, und nur, wenn Sie den Befehl ausführen; ohne Internet oder bei
einem Online-Fehler kehrt AccessCription von selbst zum lokalen Modell
zurück und warnt. Ist der Anbieter überlastet oder bricht die Verbindung ab, wird der Online-Aufruf vorher wiederholt: Das Feld **Online-Versuche bei vorübergehendem Fehler** (Gruppe Online-Modelle, 0 bis 5, Standard 2) wählt, wie oft, mit 5 Sekunden Wartezeit dazwischen.

## Anforderungen

- NVDA 2026.1 oder neuer (Windows 10/11, 64-Bit).
- **Lokale Runtime:** etwa 3,4 GB für das empfohlene Paket (Vision, Sprache
  und beide Server) oder etwa 2,4 GB für das reine Textpaket. Zum
  Herunterladen der Komponenten ist einmalig eine Internetverbindung nötig;
  danach wird kein Internet verwendet.
- Es werden keine zusätzlichen Python-Pakete innerhalb von NVDA benötigt.

## Installation

1. Laden Sie `AccessCription-1.6.3.nvda-addon` von der Releases-Seite
   herunter.
2. Drücken Sie auf der Datei die Eingabetaste, oder verwenden Sie
   NVDA-Menü → Werkzeuge → Add-on-Store → Aus Datei installieren.
3. Starten Sie NVDA neu, wenn Sie dazu aufgefordert werden.

## Erste Schritte

1. Öffnen Sie NVDA-Menü → Werkzeuge → AccessCription → **Lokale Modelle und
   Runtime…** oder Einstellungen → AccessCription → *Modelle herunterladen
   und verwalten…*. Die Oberfläche ist auf Portugiesisch (Brasilien und
   Portugal), Englisch, Spanisch, Französisch, Deutsch und Italienisch
   verfügbar und folgt der Sprache von NVDA; die eingebauten Prompts liegen
   in diesen sechs Sprachen vor.
2. Drücken Sie **Empfohlene herunterladen** und warten Sie. Downloads können
   abgebrochen und fortgesetzt werden; jede Datei wird mit SHA-256 geprüft.
3. Schließen Sie den Dialog. Die Runtime startet bei der ersten Aktion
   automatisch und kann im selben Dialog manuell gestartet oder gestoppt
   werden.
4. Drücken Sie **NVDA+Alt+Leertaste**, um die Befehlspalette zu öffnen.

Diktieren in Stille meldet „Kein Audio erkannt.“ und fügt nichts ein. Bildschirm, Fenster oder Fokus zu beschreiben funktioniert mit eingeschaltetem NVDA-Bildschirmvorhang: Er wird nur für die Aufnahme gehoben und sofort danach genau wie vorher wiederhergestellt.

Das empfohlene Paket enthält das Vision-Modell Qwen2.5-VL 3B, dessen
Projektor, Whisper Base und die Server llama.cpp/whisper.cpp. Für Computer
mit weniger Speicherplatz steht ein reines Textpaket (Qwen2.5 3B Instruct
und Whisper Base) zur Verfügung.

Bei jedem Update zeigt ein Neuigkeiten-Fenster, was sich geändert hat, mit
der freundlichen Geschichte der letzten Versionen (ab 0.4.3), neueste
zuerst. Jederzeit erneut lesbar über die Palette, das Menü Werkzeuge oder
die Schaltfläche **Neuigkeiten lesen** in den Einstellungen (Gruppe System),
wo **Neuigkeiten bei Updates anzeigen** das Fenster auch abschaltet; das
Fenster selbst hat das Kontrollkästchen „Neuigkeiten bei künftigen Updates
nicht anzeigen“. Es öffnet sich nicht blockierend, ein paar Sekunden nach
dem NVDA-Start, einmal pro Version.

## Funktionen

### Beschreiben

Die Palette bietet eine intelligente Aktion sowie ausdrückliche Bereiche:

- fokussiertes Steuerelement;
- aktuelles Fenster;
- gesamter Monitor;
- Bild oder Text aus der Zwischenablage;
- NVDA-Navigatorobjekt.

AccessCription erstellt ein PNG des Bildschirmbereichs, fügt begrenzten
Barrierefreiheitskontext sowie Fokus- und Auswahlinformationen hinzu und
bittet das Modell, das Ergebnis zu beschreiben. Die Antwort wird Satz für
Satz vorgelesen und in einem nicht modalen Bereich mit den Schaltflächen
**Kopieren**, **Einfügen**, **Wiederholen**, **Modell wechseln**,
**Stopp** und **Diagnose kopieren** angezeigt. `Esc` schließt den Bereich.

### Übersetzen

Lokale Übersetzung mit demselben Modell wie beim Beschreiben, ohne Internet,
oder online über Microsoft Translator, ohne Schlüssel, wenn Sie die
Online-Modelle einschalten und in den Einstellungen die Online-Übersetzung
wählen. Ohne Internet oder bei einem Online-Fehler kehrt sie von selbst zum
lokalen Modell zurück und weist darauf hin.
**Diktieren und übersetzen** transkribiert Sprache (Quellsprache automatisch)
und liefert den Text bereits übersetzt und mit Satzzeichen versehen in der
Zielsprache aus den Einstellungen, entsprechend dem Diktatmodus. **Auswahl
übersetzen** und **Zwischenablage übersetzen** verwenden die Quellsprache
(mit Automatisch) und die Zielsprache aus den Einstellungen; das Ergebnis
wird vorgelesen und im Bereich angezeigt, mit Kopieren und Einfügen. Die
Befehle befinden sich in der Palette und im Menü „Werkzeuge“ und können in
den Tastenbefehlen mit Tastenkombinationen versehen werden.

**Letzten gesprochenen Text übersetzen** übersetzt das Letzte, was
NVDA gesagt hat, zwischen denselben Quell- und Zielsprachen. Nur der
letzte nützliche Text wird behalten, nur im Arbeitsspeicher und nie
auf der Festplatte; die eigene Sprache von AccessCription und die
Navigation in der Palette gelangen nie in diese Erfassung.

### Diktieren

Derselbe Befehl startet und stoppt die Aufnahme (Windows MCI,
Standard-Eingabegerät). Nach der Transkription kann der Text:

- vor dem Einfügen überprüft werden (Standard);
- direkt in das zuvor fokussierte Steuerelement eingefügt werden;
- in die Zwischenablage kopiert werden.

Optionale gesprochene Satzzeichenbefehle („Komma“, „Punkt“, „neue Zeile“
usw.) werden lokal angewendet. Eine optionale LLM-Bereinigung kann nur die
Satzzeichen korrigieren oder eine leichte vollständige Bereinigung vornehmen,
ohne die Bedeutung zu verändern; ist die Bereinigung ausgeschaltet, lädt das
Diktat das Textmodell nicht. Das Diktat verwendet das lokale Whisper-Modell.

### Umschreiben

Umschreiben verwendet die aktuelle Auswahl; gibt es keine Auswahl, wird die
Zwischenablage verwendet. Zu den Voreinstellungen gehören Verbessern,
Zusammenfassen, Formell, Informell, Aufzählung, Antworten und Übersetzen.
Standardmäßig wird der umgeschriebene Text zur Überprüfung angezeigt, bevor
er die ursprüngliche Auswahl ersetzt oder kopiert wird.

### Fragen

Fragen öffnet einen Konversationsdialog. Sie können die aktuelle Auswahl,
Text aus der Zwischenablage, Bildschirm-/Barrierefreiheitskontext und/oder
ein Bildschirmbild anhängen und dann Folgefragen stellen. Antworten können
vorgelesen werden, während sie eintreffen.

**Frage zum letzten Bild stellen** stellt Folgefragen zum zuletzt beschriebenen Bild (zum Beispiel zur Farbe eines Kleidungsstücks), ohne es erneut zu beschreiben. Die Frage kann getippt oder diktiert werden; Bild und Beschreibung bleiben nur im Arbeitsspeicher, das Stoppen der Modelle löscht sie nicht, das Schließen von NVDA schon. Das Fenster bleibt nach jeder Antwort geöffnet, mit den Fragen und Antworten darin zum Nachlesen; Eingabe stellt die nächste, Esc oder Schließen schließt es. Eingabe öffnet kein zusätzliches Fenster: NVDA sagt nur „Frage wird gestellt…“ und die Antwort landet im Verlauf desselben Fensters. Der Verlauf ist eine Liste: Die erste Beschreibung ist ihr erster Eintrag, und jede Frage und jede Antwort ist ein Eintrag mit dem vollständigen Text, mit den Pfeiltasten lesbar, und „Unterhaltung kopieren“ kopiert alles, Beschreibung eingeschlossen. Das Diktat-Vokabular enthält bereits eine kurze Anfangsliste von Eigennamen; bearbeiten in den Einstellungen, Gruppe Diktat, durch Kommas getrennt.

### Verlauf

Ist der Verlauf aktiviert, werden Umschreibungen, Diktate (optional) und
Fragen-Konversationen lokal gespeichert und mit Windows DPAPI verschlüsselt
(gebunden an das Windows-Benutzerkonto). Im Verlaufdialog können Einträge
kopiert, eingefügt, umbenannt, angeheftet, exportiert oder gelöscht werden.
Er kann in den Einstellungen ausgeschaltet werden.

## Lokale Runtime

- **Komponenten:** llama.cpp `b13171` (CPU, x64) für Text und Vision sowie
  whisper.cpp `b5907` (CPU, x64) für Sprache, beide festgehalten und geprüft.
- **Modelle:** Qwen2.5-VL 3B Instruct Q4_K_M mit einem
  f16-Vision-Projektor, Qwen2.5 3B Instruct Q4_K_M (nur Text),
  Whisper Tiny/Base/Small.
- **Speicherort:** Die Binärdateien werden in `runtime/` und die Modelle in
  `models/` im Datenordner des Add-ons entpackt. Downloads gehen nach
  `downloads/`.
- **Lebenszyklus:** Server starten bei Bedarf auf `127.0.0.1` mit einem
  freien Port, verwenden jeweils ein Modell pro Server und werden nach
  10 Minuten Inaktivität beendet (eingebauter Standardwert).
- **Einstellungen:** eine einzige AccessCription-Kategorie, in Gruppen:
  Diktat- und Beschreibungsmodelle, bearbeitbarer Beschreibungsprompt (dort
  wird der Detailgrad abgefragt), Diktatsprache, -modus und -bereinigung,
  Vokabular, Vorlesen der Ergebnisse und Protokollebene. Technische
  Feineinstellungen (automatische CPU-Threads, Kontext, Leerlauf-Timeout,
  Anfrage-Timeouts) sind im Code eingebaut.
- **Offline standardmäßig:** Nach dem Download verwendet nichts das
  Netzwerk, es sei denn, Sie schalten die Online-Modelle ein und wählen
  eine Online-Funktion. Der lokale Client spricht nur mit
  `127.0.0.1`/`localhost`.

## Tastenkombinationen

Nur eine Tastenkombination ist vom Add-on belegt: **NVDA+Alt+Leertaste**
öffnet die Palette. Alle anderen Befehle stehen unter NVDA-Menü →
Einstellungen → Tastenbefehle → **AccessCription** zur Verfügung, sodass Sie
eine Kombination zuweisen können, die nicht mit Ihrer Konfiguration
kollidiert. Das Add-on belegt niemals automatisch zusätzliche
Tastenkombinationen.

Zu den verfügbaren Befehlen gehören Beschreiben
(Fokus/Fenster/Bildschirm/Zwischenablage/Navigator), Diktieren, Umschreiben,
Fragen, Verlauf, Einstellungen öffnen und Modelle stoppen und Speicher
freigeben (stoppt die lokalen Modelle und gibt Speicher frei, wobei jede
laufende Aufgabe oder Aufnahme abgebrochen wird; sie starten bei der nächsten
Verwendung von selbst neu).

Während eine Aufgabe läuft, zeigt ein kurzer Signalton alle 2 Sekunden, dass
sie nicht eingefroren ist (erster Signalton erst nach 2 Sekunden, sodass
schnelle Aufgaben nie piepen; Diktataufnahmen piepen nie). Er kann in den
Einstellungen, Gruppe „Ergebnisse“, unter „Signalton während der Arbeit“
ausgeschaltet werden.

## Datenschutz

- Sind die Online-Modelle ausgeschaltet, verlässt nichts diesen Computer:
  Text, Bilder und Audio werden von den lokalen Servern verarbeitet. Sind
  sie eingeschaltet, wird nur der Inhalt der als online gewählten Funktion
  an deren Anbieter gesendet, und nur, wenn Sie den Befehl ausführen.
- Die Schlüssel für Gemini und Groq liegen in `secrets.dat`, mit DPAPI
  verschlüsselt und an Ihr Windows-Konto gebunden; niemals im Klartext,
  niemals im Protokoll.
- Modelldownloads kontaktieren GitHub und Hugging Face nur, wenn Sie eine
  Download-Schaltfläche drücken; das Add-on prüft niemals heimlich auf
  Updates.
- Prompts, Antworten, Bilder und Audio werden niemals in das Protokoll
  geschrieben. Diagnosedaten werden bereinigt, bevor sie in die
  Zwischenablage oder die Datei gelangen.
- Der lokale Verlauf ist mit DPAPI verschlüsselt (gebunden an Ihr
  Windows-Konto) und kann deaktiviert oder geleert werden.
- Es gibt keine Telemetrie, Analytik, Absturzberichte oder
  Fernprotokollierung.

## Datenordner

Alles befindet sich in `%APPDATA%\nvda\accesscription` (oder dem
entsprechenden Ordner für eine portable NVDA-Kopie):

```
accesscription/
  prompts/           Ihre Prompt-Überschreibungen
  history/           verschlüsselter lokaler Verlauf
  logs/              bereinigtes Protokoll, rotierend
  models/            heruntergeladene lokale Modelle
  runtime/           entpackte llama.cpp- und whisper.cpp-Server
  downloads/         teilweise und geprüfte Downloads
  secrets.dat        verschlüsselte Online-Schlüssel (DPAPI)
```

Wenn Sie von einer früheren Version kommen, wird `providers.json` nicht
mehr verwendet und kann gelöscht werden. `secrets.dat` enthält ab 1.0.0
die verschlüsselten Online-Schlüssel.

Bei der Deinstallation wird gefragt, ob dieser Ordner gelöscht werden soll.
Lehnen Sie ab, bleiben Ihre Einstellungen und Modelle für eine zukünftige
Neuinstallation erhalten. Eine Aktualisierung des Add-ons löscht ihn niemals.

## Aktuelle Einschränkungen

- Die Modellverarbeitung wird in den Einstellungen gewählt: Automatisch
  (CPU, in Tests auf integrierter Grafik am schnellsten), Nur CPU oder
  Grafikkarte. Grafikkarte verwendet die Vulkan-Runtime (ein optionaler
  Download im Modellmanager, gedacht für dedizierte Karten) und fällt
  automatisch auf die CPU zurück, wenn die Karte nicht antwortet.
  whisper.cpp bleibt reine CPU. Ohne dedizierte GPU kann die Beschreibung
  eines Bildes Dutzende von Sekunden dauern; Fotos und Bilder aus der
  Zwischenablage werden zur Beschleunigung auf 1024px reduziert,
  Bildschirm-/Fensteraufnahmen behalten 1568px.
- Modelldownloads benötigen einmalig Internet; es gibt keine
  Hintergrundprüfung auf Updates.
- Online-Modelle sind optional und standardmäßig ausgeschaltet.
  Online-Übersetzung (Microsoft Translator), Diktat, Bereinigung und
  Umschreiben (Groq) sowie Beschreibung und Fragen (Gemini) funktionieren,
  mit automatischer Rückkehr zum lokalen Modell und Warnung bei Fehler,
  Kontingent oder ohne Internet. Externe Server wie
  Ollama oder LM Studio werden nicht unterstützt.
- Nur x64 ist paketiert. ARM64-Builds sind in dieser Version nicht enthalten.
- Oberfläche, Hilfe und Prompt-Dateien werden auf Portugiesisch (Brasilien
  und Portugal), Englisch, Spanisch, Französisch, Deutsch und Italienisch
  mitgeliefert und folgen der Sprache von NVDA.
- Der offizielle SCons-Buildweg wird von der Vorlage unterstützt, aber auf
  diesem Rechner sind SCons/gettext/markdown möglicherweise nicht
  installiert; `tools/build_addon.py` erstellt das installierbare Paket mit
  der Standardbibliothek.

## Entwicklung

Das Add-on folgt der offiziellen NV Access Add-on Template und speichert
Zeichenketten für die Übersetzung mit gettext.

```text
addon/
  globalPlugins/accesscription/
    core/        Konfiguration, Fehler, Jobs, Router, Verlauf, Verschlüsselung, Text
    providers/   llama-server-HTTP-Client und whisper.cpp-Client (nur localhost)
    runtime/     Katalog, geprüfte Downloads und Prozessverwaltung
    tasks/       Prompts, Beschreiben, Diktieren, Umschreiben, Fragen, Kontext
    audio/       MCI-Aufnahmegerät und WAV-Hilfsfunktionen
    imaging/     Bildschirm- und Zwischenablage-Erfassung
    ui/          Palette, Ergebnisbereich, Dialoge, Sprache, Einstellungen
    prompts/     eingebaute Prompt-Dateien (pt, en, es, fr, de, it)
  locale/        übersetzte Manifeste und Oberflächentexte (pt, en, es, fr, de, it)
  doc/           Benutzerdokumentation
tests/           Unit-Tests, die außerhalb von NVDA laufen
tools/           Paketierungs-Hilfsprogramme
```

Führen Sie die Tests aus mit:

```powershell
py -3.13 -m unittest discover -s tests -t .
```

Erstellen Sie mit SCons (offizieller Weg):

```powershell
scons
```

Oder erstellen Sie, ohne installiertes SCons, das installierbare Paket mit
dem Hilfsprogramm:

```powershell
py -3.13 tools/build_addon.py
```

Das Paket wird nach `dist/` geschrieben.

## Lizenz

AccessCription ist freie Software unter der GNU General Public License,
Version 2. Siehe `COPYING.txt`.
