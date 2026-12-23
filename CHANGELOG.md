# Changelog

## 0.2.2, 23-12-2026 (pacchetto, componente e plugin): mail di notifica che non disturbano, storico dei link con gli esiti, testi corretti

Correzioni dopo la prova sul campo su un sito vero.

1. **Mail di notifica.** Partono con le intestazioni `Auto-Submitted: auto-generated`, `Precedence: bulk` e `X-Auto-Response-Suppress: All`, cosi' una risposta automatica (assenza, ferie) non rimbalza. Nelle opzioni ci sono due campi facoltativi, "Mittente delle mail di notifica (email)" e "Nome del mittente" (l'indirizzo e' validato); se sono vuoti si usa il mittente del sito. Con un indirizzo scelto anche il mittente di busta (Return-Path) lo segue, cosi' i rimbalzi non vanno alla casella del sito. Nelle mail non c'e' mai un Reply-To, nemmeno quello delle impostazioni Mail di Joomla. Chi non vuole che le mail partano dalla casella del cliente imposta un indirizzo suo (che il server deve poter usare per spedire: SPF e DKIM del suo dominio).
2. **Panoramica con l'esito e il motivo.** Ogni link mostra l'esito attuale con la data e il motivo dell'ultima risposta, quante risposte ci sono e, se il cliente ha prima chiesto modifiche e poi approvato, l'ultimo motivo di modifica (a scomparsa) e tutto lo storico delle risposte. Lo stesso blocco e' nella finestra "Genera link" dell'articolo.
3. **La panoramica e' uno storico.** Un link revocato, scaduto, di un articolo finito nel cestino o cancellato smette di funzionare subito (come prima), ma la riga e le risposte restano: il codice del link e la copia cifrata si distruggono, la riga resta con il titolo dell'articolo e chi l'aveva creata (nuove colonne `state`, `ended`, `article_title`, `creator_name`). La panoramica ha i filtri Tutti / Attivi / Approvati / Modifiche richieste / In attesa / Revocati o scaduti, la ricerca per titolo o nota, l'ordinamento e la paginazione di Joomla. Lo storico si tiene per un numero di mesi nelle opzioni (24 di default); lo cancella l'attivita' pianificata (che ora prima chiude i link scaduti e poi pulisce) e anche l'apertura della panoramica. Un link chiuso non riapre mai l'anteprima, nemmeno con il codice vecchio (provato). I link in uso (anche i sei di un sito vero) si aggiornano senza perdere una riga.
4. **Testo corretto** nella finestra del link appena creato: non diceva piu' il vero ("il link non si puo' rivedere"), perche' c'e' il pulsante "Copia link". Italiano e inglese.
5. **Titolo della pagina Opzioni.** Mostrava il nome grezzo `com_webganteprima_configuration`: mancava la chiave di lingua `COM_WEBGANTEPRIMA_CONFIGURATION`. Aggiunta in italiano e in inglese; `tools/lang_check.py` ora controlla anche le chiavi che Joomla legge da solo (nome e descrizione nei file `.sys.ini`, voci di menu, titolo delle Opzioni, titolo e descrizione delle attivita' pianificate) e avrebbe fermato la 0.2.1.
6. **Destinatari delle notifiche (decisione di Marco, 23-12-2026).** Le mail vanno agli amministratori del sito, non piu' a chi ha creato il link: gli utenti attivi del gruppo Super Users che hanno "Ricevi email di sistema" (se nessuno lo ha, tutti i Super Users attivi), calcolati a ogni invio, piu' gli indirizzi aggiunti nelle opzioni. Una mail per destinatario: gli indirizzi non si vedono fra loro.
7. **Robustezza (revisione di sicurezza).** Deadlock e attese di blocco del database si ripetono fino a 3 volte, creare un link non dipende dalla chiusura dei link scaduti, il contatore delle aperture scrive al massimo una volta al minuto e non da' mai errore al visitatore; l'indirizzo "Apri" della mail non usa piu' l'header Host (si usa `live_site`, altrimenti nessun indirizzo) e il 303 e' un percorso relativo; il mittente ha una regola stretta (campo e invio); tetto di mail per tutto il sito (30 all'ora, opzione); la ricerca non tratta `%` e `_` come jolly; il 303 rifiuta backslash e caratteri di controllo; il Message-ID usa il dominio del mittente tranne con SMTP. Se un solo Super User ha "Ricevi email di sistema" le notifiche vanno solo a lui.
8. **Risposte senza cookie di sessione.** Valutato: e' voluto, e non e' un rischio (motivi in `docs/SICUREZZA.md`).
Si aggiorna da "Trova aggiornamenti" (colonne nuove aggiunte da sole, nessun link cambiato o cancellato).

## 0.2.1, 22-12-2026 (pacchetto, componente e plugin): rifiniture della revisione di sicurezza della 0.2.0

1. **Limite di risposte atomico.** Il limite di risposte all'ora per link e la registrazione sono un unico passo in una transazione, con il link bloccato (`SELECT ... FOR UPDATE`): 50 risposte simultanee danno esattamente 5 righe e al massimo 5 mail (provato).
2. **Tetto allo storico.** Lo storico di un link tiene al massimo 100 risposte, le piu' vecchie si cancellano; alla scadenza vera del link va via con lui (provato).
3. **La mail non rallenta il cliente.** Il cliente riceve subito la risposta (303 a corpo vuoto, connessione chiusa), la mail parte dopo, con un timeout breve; un mail server lento o spento non lo trattiene.
4. **Aggiornamenti rieseguibili.** Gli script di aggiornamento del database (0.2.0 e 0.2.1) controllano prima se la colonna o l'indice ci sono gia': si possono rilanciare senza errori e senza cambiare un dato dei link (provato anche partendo dalle tabelle della 0.1.4).
Si aggiorna da "Trova aggiornamenti".

## 0.2.0, 22-12-2026 (pacchetto, componente e plugin): approvazione del cliente, icona nell'elenco articoli, nome WebG Client Preview

1. **Nome.** L'estensione si chiama "WebG Client Preview" (pacchetto, componente, plugin, menu; inglese completo e italiano). L'elemento resta `pkg_webganteprima`: chi ha la 0.1.x si aggiorna da "Trova aggiornamenti".
2. **Approvazione del cliente** (nelle opzioni del componente, spenta di default). Nella fascia dell'anteprima il cliente trova "Approvo" e "Chiedi modifiche" (con commento obbligatorio). L'ultima risposta resta sul link (in attesa / approvato / modifiche richieste, con data e commento), tutte le risposte vanno in uno storico, si vedono nella finestra "Genera link" e nella panoramica, e parte una mail a chi ha creato il link piu' gli indirizzi aggiunti nelle opzioni. Il modulo e' pubblico e protetto: vale solo con un link valido e attivo per quell'articolo, ha un valore anti-CSRF legato al link, accetta solo POST e non va in cache, il commento e' solo testo con lunghezza massima, nessun dato del cliente entra nelle intestazioni della mail, al massimo 5 risposte all'ora per link (si cambia nelle opzioni), e con un link non valido la risposta e' la stessa di sempre. I testi dei pulsanti si cambiano con le sostituzioni di lingua di Joomla.
3. **Icona nell'elenco articoli** (nelle opzioni, accesa di default). Accanto al titolo degli articoli non visibili al pubblico, per chi puo' modificarli, una piccola icona senza testo, con tooltip: apre la finestra "Genera link". Il colore dice lo stato: nessun link, link attivo, approvato, modifiche richieste. Due query per tutta la pagina, nessun file del core toccato.
4. **Testo corretto** sotto la lista dei link: i link creati con la 0.1.0 si possono ricopiare dopo averli recuperati con "Recupera un link gia' inviato".
Si aggiorna da "Trova aggiornamenti" (tabelle nuove e colonne nuove aggiunte da sole, nessun link cambiato o cancellato).

## 0.1.4, 22-12-2026 (pacchetto e componente): funziona anche su hosting senza estensione PHP sodium

Su un hosting senza l'estensione PHP sodium (Joomla usa allora la sua libreria sodium_compat) "Genera link", "Recupera un link gia' inviato" e "Copia link" davano errore: la cancellazione della chiave dalla memoria (`sodium_memzero`) non e' possibile in sodium_compat e lancia un'eccezione. Ora la cancellazione con `sodium_memzero` si usa solo con l'estensione nativa; altrimenti la variabile si sovrascrive e si libera. Le costanti dell'estensione non servono piu' (le misure della chiave e del nonce sono scritte nel codice), un errore dello strato di cifratura non lascia mai una riga a meta' (il link nasce senza copia o l'operazione non scrive niente) e provato con l'estensione sodium disattivata. Con l'estensione nativa non cambia niente. Si aggiorna da "Trova aggiornamenti".

## 0.1.3, 22-12-2026 (pacchetto e plugin di sistema): il token non resta nei metadati scritti da 4SEO

Su un sito con 4SEO il token restava nel blocco JSON-LD di 4SEO (`...html?wgp=...`, due volte), perche' 4SEO scrive i suoi metadati dopo il nostro plugin. Ora la pulizia di `og:url`, `twitter:url` e dei `url` del JSON-LD gira per ultima: all'ultima priorita' di fine pagina e di nuovo subito prima dell'invio, quando nessun altro plugin puo' piu' scrivere. Provata riproducendo l'ordine di 4SEO con un plugin di prova (`t_sim.py`, priorita' piu' bassa del minimo, indirizzo con barre escapate). Nient'altro cambia; si aggiorna da "Trova aggiornamenti".

## 0.1.2, 22-12-2026 (pacchetto, componente e plugin): rifiniture dopo la revisione di sicurezza

1. **Metadati**: nella pagina d'anteprima il token viene tolto da `og:url`, `twitter:url` e dai `url` del JSON-LD anche quando il separatore e' scritto `\u0026amp;` (un indirizzo con `&amp;` passato dal JSON). Provato con tutte e cinque le forme (`&`, `&amp;`, `%26`, `\u0026`, `\u0026amp;`).
2. **Chiave della ricopia**: viene pubblicata senza mai sovrascrivere un file gia' presente (due richieste che la creano insieme restano con la stessa chiave) e il file temporaneo nasce con permessi 0600 (umask 0077), anche nello script del pacchetto.
Nessun cambiamento ai dati: si aggiorna da "Trova aggiornamenti" dalla 0.1.0 o dalla 0.1.1.

## 0.1.1, 22-12-2026 (pacchetto e componente): Copia funziona anche nella finestra, Copia link dalla lista

**Correzione.** Il pulsante "Copia" del link non copiava nella finestra della barra dell'articolo: lo script non veniva caricato (asset con percorso sbagliato). Ora funziona anche nella finestra: copia dentro il clic con una copia sincrona e, solo se non riesce, con l'API Appunti del browser; dice "Copiato" solo se la copia e' riuscita, altrimenti seleziona il link e scrive "Premi Ctrl+C". Provato in un Chromium vero, aprendo la finestra dalla barra.

**Novita'.**
1. **Copia link nella lista dei link attivi**: si puo' ricopiare un link gia' generato. Il token e' conservato cifrato (libsodium, nonce per riga) con una chiave a parte, in un file del componente che non e' nel database ne' nel manifest e che aggiornamenti e reinstallazioni non toccano. La ricopia e' una richiesta protetta (POST, token CSRF, diritto sull'articolo): il link non e' mai scritto nell'HTML della lista.
2. **Recupera un link gia' inviato**: i link creati con la 0.1.0 non hanno la copia cifrata; incollando il link che era stato inviato (o solo il codice) diventano ricopiabili.
3. **Metadati**: nella pagina d'anteprima `og:url`, `twitter:url` e gli `url` del JSON-LD non portano piu' il token.
4. **Retrocompatibilita'**: i link della 0.1.0 continuano a funzionare con lo stesso URL fino alla scadenza; nessuna riga viene cancellata o modificata dall'aggiornamento. Si aggiorna da "Trova aggiornamenti".

## 0.1.0, 22-12-2026 (pacchetto, componente e plugin): prima versione

Anteprima per il cliente di un articolo non pubblicato, con link privato a scadenza, senza login. Joomla 6 e successivi.

1. **Pulsante "Link anteprima"** nella barra di modifica dell'articolo, dopo Controllo Accessibilita' e prima dell'aiuto. Compare solo per un articolo gia' salvato che non e' visibile al pubblico: stato diverso da Pubblicato, oppure data di inizio nel futuro, oppure data di fine passata.
2. **Finestra** con durata in giorni (predefinita 15, modificabile per ogni link, massimo configurabile), nota facoltativa, link da copiare, elenco dei link attivi con scadenza e ultima apertura, revoca.
3. **Sicurezza**: token casuale da 32 byte, nel database solo l'impronta SHA-256, legato all'id dell'articolo, scadenza controllata dal server, revoca immediata; creazione e revoca solo con diritto di modifica su quell'articolo e token CSRF; risposta identica a una pagina qualunque per un token sbagliato; nessuna sessione e nessun permesso altrove (il solo diritto concesso e' saltare il filtro "solo pubblicati" per quell'articolo, in quella richiesta).
4. **Pagina di anteprima**: layout vero del sito, noindex, nessuna cache (anche Page Cache), niente referrer verso l'esterno, nessun conteggio visite, banner discreto "Anteprima, non pubblicato".
5. **Pulizia** dei link scaduti: a ogni creazione, aprendo l'elenco e con un'attivita' pianificata facoltativa.
6. **Dopo la revisione di sicurezza** (stessa versione, non ancora uscita): la pagina d'anteprima non elenca piu' le altre bozze nella navigazione Precedente/Successivo; la panoramica di tutti i link si apre solo con il permesso di gestione del componente; un articolo nel cestino non si apre col link e al passaggio nel cestino i suoi link sono revocati; un articolo archiviato conta come visibile (niente pulsante, niente anteprima); la finestra mostra il messaggio giusto per cestino e per articolo gia' visibile. Il plugin Page Cache del pacchetto deve restare attivo (documentato).
7. Solo Joomla 6, provata con il plugin "Behaviour - Backward Compatibility" spento.
