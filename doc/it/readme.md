# AccessCription

AccessCription è un componente aggiuntivo di NVDA che usa l'IA per descrivere
schermate e immagini, dettare a voce, tradurre, riscrivere testi e rispondere
a domande sui contenuti. È pensato innanzitutto per gli utenti ciechi e ipovedenti: ogni
azione restituisce un risultato accessibile, che può essere letto ad alta voce
man mano che la risposta arriva.

La versione 1.0.0 è la prima versione stabile. Mantiene la **priorità al
locale**: AccessCription scarica i modelli una volta e, dopo, Descrivi, Detta,
Traduci, Riscrivi e Chiedi funzionano senza internet, usando llama.cpp e
whisper.cpp gestiti dal componente aggiuntivo. Non ci sono telemetria né
WebView.

Modelli online opzionali, disattivati per impostazione predefinita.
Attivando **Consenti modelli online** nelle impostazioni (gruppo Modelli
online), ogni funzione può funzionare su questo computer o online: dettatura
e pulizia della dettatura e riscrittura tramite Groq (stessa chiave), traduzione
tramite Microsoft Translator (senza chiave) e descrizione e domande tramite Gemini. Traduzione, dettatura e pulizia e riscrittura online
funzionano già dall'inizio alla fine; descrizione e domande
tramite Gemini funzionano già dall'inizio alla fine, con i campi chiave
crittografati e il pulsante per testare la chiave nelle impostazioni. Il
modello Gemini e quello Groq per pulizia e riscrittura sono fissi,
scelti da AccessCription. La pulizia della dettatura corregge soltanto; lo stile vive nella
riscrittura, che apre una finestra di modi (correggi, formale, casual,
riassunta, dettagliata, tecnica, rilassata o istruzione libera). Solo il contenuto
della funzione scelta lascia il computer, e solo quando usi il comando;
senza internet o in caso di errore online, AccessCription torna da solo al
modello locale e avvisa. Se il fornitore è sovraccarico o la connessione cade, la chiamata online viene ripetuta prima: il campo **Tentativi online in caso di errore temporaneo** (gruppo Modelli online, da 0 a 5, predefinito 2) sceglie quante volte, aspettando 5 secondi tra un tentativo e l'altro.

## Requisiti

- NVDA 2026.1 o successivo (Windows 10/11, 64 bit).
- **Runtime locale:** circa 3,4 GB per la configurazione consigliata (visione,
  voce ed entrambi i server) o circa 2,4 GB per quella solo testo. Serve una
  connessione a internet per scaricare i componenti; dopo, non viene usato
  internet.
- Non servono pacchetti Python aggiuntivi all'interno di NVDA.

## Installazione

1. Scarica `AccessCription-1.6.0.nvda-addon` dalla pagina delle versioni.
2. Premi Invio sul file, oppure usa il menu NVDA → Strumenti → Negozio dei
   componenti aggiuntivi → Installa da file.
3. Riavvia NVDA quando richiesto.

## Primi passi

1. Apri il menu NVDA → Strumenti → AccessCription → **Modelli e runtime
   locali…**, oppure Impostazioni → AccessCription → *Scarica e gestisci i
   modelli…*. L'interfaccia è disponibile in portoghese (Brasile e Portogallo),
   inglese, spagnolo, francese, tedesco e italiano, e segue la lingua di NVDA.
2. Premi **Scarica i modelli consigliati** e attendi. I download possono essere
   annullati e ripresi; ogni file viene verificato con SHA-256.
3. Chiudi la finestra di dialogo. Il runtime si avvia automaticamente alla
   prima azione e può essere avviato o interrotto manualmente nella stessa
   finestra.
4. Premi **NVDA+Alt+Space** per aprire la palette dei comandi.

Dettare in silenzio annuncia "Nessun audio rilevato." e non inserisce nulla. Descrivere lo schermo, una finestra o il focus funziona con la tenda dello schermo di NVDA attiva: viene sollevata solo per la cattura e ripristinata subito dopo, esattamente com'era.

La configurazione consigliata include il modello di visione Qwen2.5-VL 3B, il
suo proiettore, Whisper Base e i server llama.cpp/whisper.cpp. Per i computer
con meno spazio su disco è disponibile una configurazione solo testo (Qwen2.5
3B Instruct e Whisper Base).

A ogni aggiornamento, una finestra delle novità mostra cosa è cambiato, con
la storia amichevole delle versioni recenti (dalla 0.4.3 in poi), dalla più
recente alla più vecchia. Si può rileggere quando si vuole dalla palette,
dal menu Strumenti o dal pulsante **Leggi le novità** nelle impostazioni
(gruppo Sistema), dove **Mostra le novità all'aggiornamento** disattiva
anche la finestra; la finestra stessa ha la casella «Non mostrare le novità
nei prossimi aggiornamenti». Si apre senza bloccare, pochi secondi dopo
l'avvio di NVDA, una volta per versione.

## Funzionalità

### Descrivi

La palette offre un'azione intelligente più ambiti espliciti:

- controllo con il focus;
- finestra corrente;
- intero monitor;
- immagine o testo negli appunti;
- oggetto di navigazione di NVDA.

AccessCription cattura un PNG dell'area dello schermo, aggiunge un contesto di
accessibilità limitato, informazioni sul focus e sulla selezione, e chiede al
modello di descrivere il risultato. La risposta viene letta frase per frase e
mostrata in un pannello non modale con i pulsanti **Copia**, **Inserisci**,
**Ripeti**, **Cambia modello**, **Interrompi** e **Copia diagnostica**. `Esc`
chiude il pannello.

### Traduci

Traduzione locale con lo stesso modello della descrizione, senza internet,
oppure online tramite Microsoft Translator, senza chiave, se attivi i modelli
online e scegli la traduzione online nelle impostazioni. Senza internet o in
caso di errore online, torna da sola al modello locale e te lo segnala.
**Detta e traduci** trascrive la voce (lingua di origine automatica) e
consegna il testo già tradotto e punteggiato nella lingua di destinazione
delle impostazioni, seguendo la modalità di dettatura. **Traduci selezione**
e **Traduci appunti** usano le lingue di origine (con Automatica) e di
destinazione delle impostazioni; il risultato viene letto ad alta voce e
mostrato nel pannello, con Copia e Inserisci. I comandi si trovano nella
palette e nel menu Strumenti e possono ricevere scorciatoie in Gesti e tasti
di immissione.

**Traduci l'ultimo testo pronunciato** traduce l'ultima cosa detta da
NVDA, tra le stesse lingue di origine e destinazione. Solo l'ultimo
testo utile viene conservato, solo in memoria e mai su disco; la voce
di AccessCription e la navigazione nella palette non entrano mai in
questa cattura.

### Detta

Lo stesso comando avvia e interrompe la registrazione (Windows MCI,
dispositivo di ingresso predefinito). Dopo la trascrizione, il testo può
essere:

- revisionato prima dell'inserimento (predefinito);
- inserito direttamente nel controllo che aveva il focus;
- copiato negli appunti.

I comandi vocali di punteggiatura opzionali («virgola», «punto», «nuova riga»,
ecc.) vengono applicati localmente. La pulizia opzionale tramite LLM può
correggere solo la punteggiatura oppure fare una leggera pulizia completa
senza cambiare il significato; con la pulizia disattivata, la dettatura non
carica il modello di testo. La dettatura usa il modello Whisper locale.

### Riscrivi

Riscrivi usa la selezione corrente; se non c'è nessuna selezione, usa gli
appunti. Le preimpostazioni includono Migliora, Riassumi, Formale, Informale,
Elenco puntato, Rispondi e Traduci. Per impostazione predefinita, il testo
riscritto viene mostrato per la revisione prima di sostituire la selezione
originale o di copiarlo.

### Chiedi

Chiedi apre una finestra di conversazione. Puoi allegare la selezione
corrente, il testo degli appunti, il contesto dello schermo/accessibilità
e/o un'immagine dello schermo, e poi fare domande di approfondimento. Le
risposte possono essere lette ad alta voce man mano che arrivano.

**Chiedi sull'ultima immagine** fa domande di approfondimento sull'ultima immagine descritta (per esempio, il colore di un capo di abbigliamento) senza descriverla di nuovo. La domanda si può scrivere o dettare; l'immagine e la sua descrizione restano solo in memoria, fermare i modelli non le cancella e chiudere NVDA sì. La finestra resta aperta dopo ogni risposta, con domande e risposte conservate dentro per rileggerle; Invio fa la successiva, Esc o Chiudi la chiude. Invio non apre nessuna finestra extra: NVDA dice solo «Domanda in corso…» e la risposta entra nella cronologia della stessa finestra. La cronologia è un elenco: la descrizione iniziale è la sua prima voce, e ogni domanda e ogni risposta è una voce con il testo completo, da leggere con le frecce, e Copia conversazione copia tutto, descrizione inclusa. Il vocabolario della dettatura contiene già un breve elenco iniziale di nomi propri; modificalo nelle impostazioni, gruppo Dettatura, separato da virgole.

### Cronologia

Quando la cronologia è attivata, le riscritture, le dettature (opzionali) e le
conversazioni di Chiedi vengono salvate localmente e crittografate con Windows
DPAPI (legata all'account utente di Windows). La finestra Cronologia può
copiare, inserire, rinominare, fissare, esportare o eliminare gli elementi.
Può essere disattivata nelle impostazioni.

## Runtime locale

- **Componenti:** llama.cpp `b13171` (CPU, x64) per testo e visione, e
  whisper.cpp `b5907` (CPU, x64) per la voce, entrambi fissati e verificati.
- **Modelli:** Qwen2.5-VL 3B Instruct Q4_K_M con un proiettore di visione f16,
  Qwen2.5 3B Instruct Q4_K_M (solo testo), Whisper Tiny/Base/Small.
- **Archiviazione:** i file binari vengono estratti in `runtime/` e i modelli
  in `models/`, nella cartella dati del componente aggiuntivo. I download
  vanno in `downloads/`.
- **Ciclo di vita:** i server si avviano in modo pigro su `127.0.0.1` con una
  porta libera, usano un modello alla volta per server e si spengono dopo 10
  minuti di inattività (valore predefinito incorporato).
- **Impostazioni:** un'unica categoria AccessCription, in gruppi: modelli di
  dettatura e descrizione, prompt di descrizione modificabile (il livello di
  dettaglio viene chiesto lì), lingua, modalità e pulizia della dettatura,
  vocabolario, lettura dei risultati e livello di log. La regolazione tecnica
  (thread CPU automatici, contesto, timeout di inattività, timeout delle
  richieste) è incorporata nel codice.
- **Offline per impostazione predefinita:** dopo il download, nulla usa la
  rete, a meno che tu attivi i modelli online e scelga una funzione online.
  Il client locale comunica solo con `127.0.0.1`/`localhost`.

## Scorciatoie

Solo un gesto è assegnato dal componente aggiuntivo: **NVDA+Alt+Space** apre
la palette. Tutti gli altri comandi sono disponibili nel menu NVDA →
Preferenze → Gesti e tasti di immissione → **AccessCription**, così puoi
assegnare un gesto che non confligga con la tua configurazione. Il componente
aggiuntivo non assegna mai gesti aggiuntivi automaticamente.

I comandi disponibili includono Descrivi (focus/finestra/schermo/appunti/
navigatore), Detta, Riscrivi, Chiedi, Cronologia, Apri impostazioni e
Interrompi i modelli e libera la memoria (interrompe i modelli locali e
libera la memoria, annullando qualsiasi attività o registrazione in corso; si
riavviano da soli al prossimo utilizzo).

Mentre un'attività è in corso, un breve segnale acustico ogni 2 secondi mostra
che non si è bloccata (il primo segnale solo dopo 2 secondi, così le attività
rapide non emettono mai segnali; la registrazione della dettatura non emette
mai segnali). Può essere disattivato in Impostazioni, gruppo Risultati,
«Segnale acustico durante il lavoro».

## Privacy

- Con i modelli online disattivati, nulla lascia questo computer: testo,
  immagini e audio vengono elaborati dai server locali. Attivandoli, solo il
  contenuto della funzione scelta come online viene inviato al suo provider, e
  solo quando usi il comando.
- Le chiavi di Gemini e Groq si trovano in `secrets.dat`, crittografate con
  DPAPI e legate al tuo account Windows; mai in chiaro, mai nel log.
- I download dei modelli contattano GitHub e Hugging Face solo quando premi un
  pulsante di download; il componente aggiuntivo non controlla mai gli
  aggiornamenti in silenzio.
- Prompt, risposte, immagini e audio non vengono mai scritti nel log. Le
  diagnostiche vengono ripulite prima di arrivare agli appunti o al file.
- La cronologia locale è crittografata con DPAPI (legata al tuo account
  Windows) e può essere disattivata o cancellata.
- Non ci sono telemetria, analisi, segnalazioni di arresti anomali né logging
  remoto.

## Cartella dati

Tutto si trova in `%APPDATA%\nvda\accesscription` (o nella cartella equivalente
per una copia portatile di NVDA):

```
accesscription/
  prompts/           le tue sostituzioni dei prompt
  history/           cronologia locale crittografata
  logs/              log ripulito, a rotazione
  models/            modelli locali scaricati
  runtime/           server llama.cpp e whisper.cpp estratti
  downloads/         download parziali e verificati
  secrets.dat        chiavi online crittografate (DPAPI)
```

Se provieni da una versione precedente, `providers.json` non viene più usato
e può essere eliminato. `secrets.dat` conserva le chiavi online crittografate
dalla 1.0.0 in poi.

La disinstallazione chiede se eliminare questa cartella. Rifiutando, conservi
le impostazioni e i modelli per una futura reinstallazione. L'aggiornamento
del componente aggiuntivo non la elimina mai.

## Limitazioni attuali

- L'elaborazione dei modelli si sceglie nelle impostazioni: Automatica (CPU,
  la più veloce nei test con grafica integrata), Solo CPU o Scheda grafica.
  Scheda grafica usa il runtime Vulkan (un download opzionale nel gestore dei
  modelli, pensato per le schede dedicate) e ripiega automaticamente sulla
  CPU se la scheda non risponde. whisper.cpp resta solo CPU. Senza una GPU
  dedicata, descrivere un'immagine può richiedere decine di secondi; le foto
  e le immagini degli appunti vengono ridotte a 1024px per velocità, le
  catture di schermo/finestra mantengono 1568px.
- I download dei modelli richiedono internet una volta; non c'è nessun
  controllo degli aggiornamenti in background.
- I modelli online sono opzionali e disattivati per impostazione predefinita.
  Traduzione (Microsoft Translator), dettatura, pulizia e riscrittura
  (Groq) e descrizione e domande (Gemini) online funzionano, con ritorno
  automatico al modello locale e avviso in caso di errore, quota o senza
  internet. Non c'è supporto per server
  esterni come Ollama o LM Studio.
- Viene pacchettizzato solo x64. Le build ARM64 non sono incluse in questa
  versione.
- L'interfaccia è disponibile in portoghese (Brasile e Portogallo), inglese,
  spagnolo, francese, tedesco e italiano, seguendo la lingua di NVDA, e i
  file dei prompt incorporati sono disponibili in questi sei idiomi.
- Il percorso di build ufficiale SCons è supportato dal template, ma questa
  macchina potrebbe non avere SCons/gettext/markdown installati;
  `tools/build_addon.py` crea il pacchetto installabile con la libreria
  standard.

## Sviluppo

Il componente aggiuntivo segue l'Add-on Template ufficiale di NV Access e
memorizza le stringhe per la traduzione con gettext.

```text
addon/
  globalPlugins/accesscription/
    core/        configurazione, errori, attività, router, cronologia, crittografia, testo
    providers/   client HTTP llama-server e client whisper.cpp (solo localhost)
    runtime/     catalogo, download verificati e gestione dei processi
    tasks/       prompt, descrivi, detta, riscrivi, chiedi, contesto
    audio/       registratore MCI e helper WAV
    imaging/     cattura dello schermo e degli appunti
    ui/          palette, pannello dei risultati, finestre di dialogo, voce, impostazioni
    prompts/     file dei prompt incorporati (pt, en, es, fr, de, it)
  locale/        manifest tradotti (pt, en, es, fr, de, it)
tests/           test unitari che girano fuori da NVDA
tools/           helper di pacchettizzazione
```

Esegui i test con:

```powershell
py -3.13 -m unittest discover -s tests -t .
```

Compila con SCons (percorso ufficiale):

```powershell
scons
```

Oppure, senza SCons installato, crea il pacchetto installabile con l'helper:

```powershell
py -3.13 tools/build_addon.py
```

Il pacchetto viene scritto in `dist/`.

## Licenza

AccessCription è software libero sotto la GNU General Public License, versione
2. Vedi `COPYING.txt`.
