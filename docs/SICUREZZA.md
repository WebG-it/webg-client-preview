# Sicurezza di WebG Client Preview (0.2.2)

Documento per la revisione di sicurezza. Il codice e' piccolo: `src/com_webgclientpreview/admin/src/Service/` (token,
accesso), `src/plg_system_webgclientpreview/src/` (servire l'anteprima), `Controller/LinkController.php` (creare e revocare).

## Token
- 32 byte da `random_bytes()`, base64url, 43 caratteri. Non e' firmato: non si usa il segreto di Joomla, quindi niente
  da ruotare e niente che il revert della PR core 48030 (token firmati col segreto del sito) possa riproporre.
- Nel database `sha256(token)` (colonna unica, e' l'unica cosa che usa la ricerca di un visitatore) e, dalla 0.1.1, una copia
  **cifrata** del token (vedi "Copia cifrata" qui sotto). Il token in chiaro non e' mai nel database. Alla creazione passa dallo
  stato utente di sessione sul server, mai da URL.
- Legato a un articolo: la ricerca ha sempre insieme `token_hash`, `article_id`, `expires > now` e `state = 'active'` (bind, ora del server in UTC);
  poi `hash_equals` sull'impronta. Scadenza e revoca valgono alla richiesta successiva; dalla 0.2.2 la riga di un link chiuso non si cancella, ma la sua
  impronta e' distrutta (vedi "Storico dei link chiusi").
- Formato verificato (`^[A-Za-z0-9_-]{43}$`) prima di toccare il database: un array o una stringa diversa si ignora.

## Copia cifrata, per il pulsante "Copia link" (0.1.1)
Richiesta di Marco: poter ricopiare un link gia' generato. Il compromesso, detto chiaro: prima del 0.1.1 chi leggeva il database
(o un suo backup) non poteva usare nessun link; adesso puo' farlo **solo se ha anche il file della chiave**.
- Cifratura: libsodium `sodium_crypto_secretbox` (estensione nativa o, dove manca, la libreria sodium_compat che Joomla carica da solo: stesse funzioni, stesso formato; solo `sodium_memzero` esiste solo nativo, e dalla 0.1.4 si usa solo li, altrimenti la variabile si sovrascrive; un errore dello strato di cifratura non lascia righe a meta': il link nasce senza copia o non si scrive niente), nonce casuale di 24 byte per riga, in `token_enc` (base64 di nonce e testo cifrato).
  Il testo in chiaro e' `<id articolo>|<token>`: una colonna spostata su un'altra riga o articolo non si apre; dopo l'apertura si
  controlla anche che lo sha256 sia quello della riga.
- Chiave: 32 byte casuali, **non** il segreto di Joomla e non nel database, in `administrator/components/com_webgclientpreview/key.php`
  (file PHP che esce subito fuori da Joomla, permessi 0600). Creata dallo script del pacchetto all'installazione e all'aggiornamento
  solo se manca; non e' nel manifest, quindi aggiornamenti e reinstallazioni non la toccano ne' la cancellano. Letta come testo (non
  `include`: nessuna copia in opcache puo' servire una chiave vecchia dopo una sostituzione). Se il file manca se ne crea una nuova:
  i link vecchi restano validi per i visitatori, ma non si ricopiano piu' (risposta 410).
- Pubblicazione della chiave senza sovrascrivere: il file temporaneo nasce con umask 0077 (0600) e si collega a `key.php` con `link()`, che
  non sostituisce un file esistente (dove i link fisici non ci sono, creazione esclusiva `x`): due richieste che la creano insieme restano con la
  stessa chiave (provato con dodici processi, `t_key.py`). Un file danneggiato non viene mai sovrascritto: la funzione resta spenta.
- **Backup**: `key.php` va nei backup come ogni altro file del sito (decisione di Marco, 22-12-2026). Un backup completo contiene quindi
  database e chiave insieme e permette di decifrare i link attivi: si custodisce come ogni backup del sito (Akeeba lo protegge gia' di
  default). Dopo un ripristino tutto continua a funzionare, ricopia compresa, perche' la chiave torna con i file. Se il server si compromette
  del tutto la chiave e' li': il limite e' quello di qualunque chiave tenuta dal sito, ed e' la ragione per cui i link hanno scadenza e revoca.
- Il link in chiaro non e' mai scritto nell'HTML della lista: la ricopia e' una POST con token CSRF, permesso `core.edit` o
  `core.edit.own` su quell'articolo, legata alla coppia link e articolo (altrimenti 403 o 404), risposta JSON `no-store`.
- I link creati con la 0.1.0 non hanno la copia (Copia disattivato con la spiegazione): per ricopiarli c'e' "Recupera un link gia'
  inviato", dove si incolla l'URL intero o il solo codice. Il server calcola lo sha256, cerca la riga **attiva di quell'articolo** e,
  se c'e', salva la copia cifrata; per ogni altro caso la risposta e' la stessa frase generica. Chi possiede il token dimostra che il
  link e' suo, quindi non si indebolisce niente (stesse regole della ricopia: POST, CSRF, diritto sull'articolo).
- Aggiornamento dalla 0.1.0: nessuna riga cancellata o cambiata, `token_hash`, `expires` e `article_id` intatti, stessi URL e
  stesso parametro `wgp` (provato con sei link creati dalla 0.1.0, `t_upgrade.py`).

## Cosa apre e cosa no
- Solo `GET option=com_content&view=article&id=N` senza task, formato html, con `wgp` valido per N e articolo **non**
  visibile al pubblico (stesso criterio del pulsante e della creazione, `Access::canPreview`: non Pubblicato, oppure
  Pubblicato/Archiviato ma con inizio futuro o fine passata). Un articolo gia' visibile, **archiviato** compreso (per Joomla
  e' visibile), ignora il token e la pagina e' quella normale. Un articolo **nel cestino** non si apre mai col token e al passaggio
  nel cestino (da elenco o da salvataggio) i suoi link si chiudono (stato `trashed`, impronta distrutta).
- Meccanismo: per quella richiesta l'identita' dell'applicazione diventa `PreviewUser`, lo stesso utente (guest resta guest,
  stessi gruppi e livelli di accesso) con un solo diritto in piu': `core.edit.state` sull'asset `com_content.article.N`.
  E' il diritto che il modello articolo del core guarda per togliere il filtro "solo pubblicati"; qualsiasi altra azione o
  altro asset va al controllo normale. L'oggetto non viene salvato in sessione, nessun cookie, nessun login.
- Page Navigation: col diritto concesso sull'articolo il plugin del core elencherebbe vicini e bozze della categoria. Il plugin di
  sistema, su `onContentBeforeDisplay` con priorita' alta, mette `show_item_navigation=0` per quella richiesta (provato: la pagina
  non nomina altre bozze). Gli altri punti del core che leggono `core.edit.state` guardano il componente o la categoria, non
  l'articolo, quindi non sono toccati (elenchi, in evidenza, tag, mod_articles, associazioni). Elementi di navigazione/vicini di
  YOOtheme: non verificabili nel codice qui, da provare sul sito reale con una bozza vicina nella stessa categoria.
- Restano in vigore i controlli del core: categoria non pubblicata (404), livello di accesso (un articolo Registrato non si vede
  da guest, anche col token), lingua. Moduli, elenchi, correlati, ricerca, feed e sitemap non cambiano: usano le loro query.
- Nessun parametro della richiesta sceglie altro contenuto: l'id arriva dal router del core, il token si confronta solo con quell'id.

## Nessun oracolo
Token sbagliato, scaduto, revocato, di un altro articolo, manomesso o malformato: la richiesta non viene toccata e il core
risponde come senza token (stesso 404, stesse intestazioni, stesso corpo; verificato da `t_frontend.py`). 256 bit di entropia
rendono inutile il tentativo a caso; un limite di frequenza si puo' aggiungere in Cloudflare/WAF sul parametro `wgp`.

## Pagina di anteprima
`X-Robots-Tag` e meta robots `noindex, nofollow, noarchive`, `Referrer-Policy: no-referrer` (+ meta referrer),
`Cache-Control: no-store`, `allowCache(false)`, cache di Joomla (conservativa/progressiva) spenta per la richiesta, plugin
`pagecache` che esclude ogni URL con `wgp` dalla Page Cache. **Il plugin "Page Cache - WebG Client Preview" deve restare
attivo**: senza, con "System - Page Cache" acceso la pagina d'anteprima viene messa in cache (per Joomla l'utente resta un guest)
e, dopo la revoca o la scadenza, lo stesso URL continuerebbe a mostrare l'articolo fino alla fine della cache (provato: `t_cache.py
--without-pagecache-plugin` fallisce, col plugin passa). Il pacchetto lo attiva da solo all'installazione; non va spento,
neanche se il sito non usa la Page Cache oggi (potrebbe accenderla domani),
contatore visite non incrementato; nei metadati della pagina (`og:url`, `twitter:url`, e i `url` del JSON-LD di un'estensione SEO,
anche con `\u0026` e barre escapate) il parametro `wgp` viene tolto, perche' quelle copie sono pensate per altri (resta nei form della
pagina stessa); banner con testo da file di lingua e data formattata, escapato.

## Backend
- Creare e revocare: POST, token CSRF Joomla (`checkToken('post')`), diritto `core.edit` sull'articolo o `core.edit.own` sul proprio
  (stessa regola del core), articolo esistente e non visibile, durata limitata al massimo di opzione, al massimo 50 link attivi per articolo.
- La revoca ha `id` del link e `article_id` insieme: non si revoca un link di un altro articolo.
- Panoramica di tutti i link: `core.manage` sul componente, controllato dal dispatcher e di nuovo nella vista (non si raggiunge con
  `task=link.display` o altri task). Saltano `core.manage` solo la finestra di un articolo e i task `link.generate`, `link.revoke`, `link.reveal` e `link.recover`,
  e ognuno controlla il diritto di modifica su quell'articolo.
- Query con bind (`createQuery`, `ParameterType`), output con `htmlspecialchars`, nota del link filtrata (`getString`) e limitata a 190 caratteri.

## Storico dei link chiusi (0.2.2)
Prima della 0.2.2 revoca, scadenza e cestino cancellavano la riga del link e le risposte del cliente: un esito, per esempio "approvato", spariva
con il link. Ora un link che finisce **resta come riga**, con questi stati: `revoked` (revoca da finestra o panoramica), `expired` (data passata),
`trashed` (articolo nel cestino), `deleted` (articolo cancellato). Quello che garantisce che un link chiuso non riapra mai niente:
- tutte le ricerche per codice (anteprima, risposta, ricopia, recupero) chiedono `state = 'active'` **e** `expires > now`;
- alla chiusura l'impronta `token_hash` e' **sostituita** da un valore casuale che comincia per `dead` (`SHA2(UUID...)`, mai l'impronta di un codice) e la
  copia cifrata `token_enc` e' messa a NULL: anche se qualcuno rimette a mano `state` e `expires`, il codice vecchio non corrisponde a nessuna riga (provato
  in `t_history.py`, per revoca e scadenza); la chiave `UNIQUE` resta valida;
- una scadenza chiude da sola alla prima occasione (apertura della panoramica, creazione di un link, attivita' pianificata) e, fino a quel momento, vale
  comunque il controllo sulla data; il titolo dell'articolo e il nome di chi ha creato il link restano sulla riga (`article_title`, `creator_name`), cosi' lo
  storico si legge anche dopo che l'articolo o l'utente non ci sono piu'.
Quello che resta e' un dato del cliente (il commento): si conserva per i **mesi stabiliti nelle opzioni** (24 di default, da 1 a 120) dalla chiusura del
link, e poi la riga e le sue risposte si cancellano (attivita' pianificata e, per un sito senza attivita', anche l'apertura della panoramica). Chi vuole
meno dati sul cliente abbassa i mesi. Lo storico non contiene il codice del link, ne' la sua impronta valida, ne' la copia cifrata.

## Mail di notifica (0.2.2)
Destinatari (decisione di Marco, 23-12-2026): gli amministratori del sito, non chi ha creato il link. Si cercano a ogni invio: utenti non bloccati dei gruppi con `core.admin` (Super Users) che hanno `sendEmail = 1`; se nessuno lo ha, tutti i Super Users attivi; piu' gli indirizzi delle opzioni. **Una mail per destinatario**: nessun indirizzo di un amministratore compare nelle intestazioni di un altro.
Sono messaggi di una macchina: portano `Auto-Submitted: auto-generated`, `Precedence: bulk` e `X-Auto-Response-Suppress: All` (nessuna risposta automatica di assenza o
ferie rimbalza). Il mittente e' quello del sito, oppure quello dei due campi facoltativi delle opzioni (indirizzo validato con `FILTER_VALIDATE_EMAIL` e senza a capo,
nome ridotto a una riga di 100 caratteri); quando c'e' un indirizzo anche il mittente di busta (`-f`, Return-Path) lo segue, cosi' i rimbalzi non vanno alla casella del
cliente. **Non c'e' mai un Reply-To**, nemmeno quello delle impostazioni Mail di Joomla (si toglie esplicitamente). Provato con un sendmail finto che cattura il messaggio
(`t_approval.py`): intestazioni presenti, mittente giusto con i tre casi (indirizzo e nome, solo indirizzo, solo nome), indirizzo non valido o con a capo scartato.
Per la consegna: l'indirizzo scelto deve poter spedire dal server (SPF e DKIM del dominio).

## Robustezza e abusi (0.2.2, dopo la revisione di sicurezza)
- **Deadlock**: ogni scrittura che puo' incrociarsi con un'altra (chiusura dei link scaduti, chiusura per articolo, pulizia, contatore delle aperture, titolo) si ripete fino a 3 volte su errore 1213 (deadlock) o 1205 (attesa di blocco), con una breve pausa casuale. Creare un link non dipende piu' dalla chiusura dei link scaduti (se fallisce, il link si crea lo stesso). Il contatore delle aperture scrive al massimo una volta al minuto per link e un suo errore non e' mai visibile al visitatore. Provato con molte richieste in parallelo (`t_robust.py`): nessun 500.
- **Header Host**: l'indirizzo "Apri l'articolo" della mail non si costruisce piu' dall'host della richiesta (un `Host` falso metterebbe un indirizzo dell'attaccante in una mail agli amministratori). Si usa `live_site` della configurazione di Joomla; se non e' impostato la mail non contiene indirizzi e dice il titolo e il numero dell'articolo. Il 303 dopo la risposta punta a un percorso relativo, mai a un indirizzo con l'host della richiesta; il percorso del 303 rifiuta anche backslash e caratteri di controllo (ripiega su `/`); anche il dominio del Message-ID e' quello del mittente e non il `SERVER_NAME` (che segue l'Host), ma non con SMTP, dove `Hostname` e' anche l'EHLO e resta com'e' in Joomla (`t_unit.py`). Provato con un `Host` contraffatto (`t_approval.py`). Nota: con `live_site` impostato Joomla stesso rimanda con un 301 le richieste con un altro host.
- **Mittente**: indirizzo con forma stretta `^(?!-)[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$`, nel campo delle opzioni (regola di validazione `SenderEmail`, piu' `pattern` lato browser) e di nuovo a ogni invio.
- **Tetto per sito**: al massimo 30 mail all'ora per tutti i link insieme (opzione, 1-500). Oltre il tetto la risposta si salva, la mail non parte e resta una riga nel registro del componente.
- **Destinatari**: se anche un solo Super User ha "Ricevi email di sistema", gli altri Super Users NON ricevono le mail (convenzione di Joomla per le notifiche di sistema); se nessuno lo ha, le ricevono tutti. Per far arrivare le notifiche a una persona, quella persona deve avere l'opzione accesa.
- **Ricerca nella panoramica**: `%` e `_` scritti dall'utente sono lettere, non caratteri jolly del LIKE.

## Risposte del cliente senza cookie di sessione: valutato, e' voluto (23-12-2026)
Il modulo "Approvo / Chiedi modifiche" funziona senza cookie e senza sessione: il valore anti-CSRF e' un HMAC del codice del link col seme del link e l'ora. Perche' va bene:
- l'attacco che l'anti-CSRF classico ferma e' un sito ostile che fa partire dal browser della vittima una richiesta con i **suoi cookie** (un'autorita' che il browser
  aggiunge da solo). Qui non c'e' nessuna autorita' di questo tipo: la sola autorita' e' il codice del link, che e' nell'indirizzo e non lo aggiunge il browser. Chi puo' scrivere
  la richiesta deve gia' conoscere il codice, e allora puo' anche aprire la pagina e rispondere dal suo browser: l'HMAC non cambierebbe niente per lui;
- chi **non** conosce il codice non puo' costruire una richiesta valida ne' leggere la pagina da un altro sito (same-origin policy), quindi non puo' farla fare a un cliente;
- un cookie di sessione, anzi, sarebbe un danno: una pagina con `Set-Cookie` non e' piu' cacheabile nello stesso modo e il cliente avrebbe un cookie da accettare, senza che
  protegga niente in piu';
- l'HMAC serve comunque a due cose: un modulo preso da un altro link o da un altro codice non vale, e un modulo vecchio (piu' di un'ora) non vale piu';
- che il codice sia il vero "segreto" e' il limite gia' scritto qui sotto (chi ha il link puo' rispondere al posto del cliente): e' il funzionamento voluto, e i controlli
  attorno (5 risposte all'ora per link, tutte nello storico, mail agli amministratori del sito) lo rendono visibile e limitato. Provato: tutte le risposte dei test arrivano da
  richieste senza cookie (`t_approval.py`).
Un'ulteriore cintura possibile, non messa: rifiutare un POST con `Origin` di un altro dominio. Dietro certe reti l'`Origin`/`Host` non coincidono (alias del dominio, proxy) e si
rischierebbe di rifiutare il cliente vero per non fermare nessun attacco in piu'.

## Un difetto della 0.1.0, trovato il 22-12-2026
Il pulsante "Copia" non faceva niente: lo script non veniva caricato, perche' l'asset puntava a `com_webgclientpreview/js/copy.js` mentre
Joomla aggiunge da solo la cartella `js/` (l'URI giusto e' `com_webgclientpreview/copy.js`) e, per un asset non risolto, non scrive niente
e non da errore. Ora lo prova un browser vero (`t_copy.py`, Chromium) aprendo la finestra dalla barra dell'articolo.

## Risposta del cliente (0.2.0, facoltativa, spenta di default)
Il modulo "Approvo / Chiedi modifiche" e' pubblico, quindi ogni controllo e' sul server:
- vale solo per un link valido e attivo per quell'articolo (la stessa ricerca dell'anteprima: hash, articolo, scadenza) e solo per un articolo non visibile; con un link non valido la richiesta non viene toccata e il core risponde come sempre (404 identico, niente oracoli);
- solo POST; la pagina non va in cache; senza l'opzione accesa ogni POST e' ignorato;
- valore anti-CSRF senza sessione: HMAC-SHA256 del codice del link con un seme casuale per link (colonna `csrf_seed`) e l'ora corrente (valgono l'ora in corso e la precedente); un valore preso da un altro link o da un altro codice non vale;
- azione ammessa solo `approve` o `changes`; commento di solo testo (tag tolti, caratteri di controllo tolti, al massimo 1500 caratteri), obbligatorio (almeno 3 caratteri) per le modifiche; il testo e' escapato in ogni uscita (finestra, panoramica, mail in testo semplice);
- nessun dato del cliente entra nelle intestazioni della mail: l'oggetto ha solo il titolo dell'articolo, senza a capo e senza tag; gli indirizzi si validano e non possono contenere a capo (provato con una mail vera catturata: nessun Bcc, un solo Subject);
- limite di risposte per link all'ora (5 di default, si cambia nelle opzioni), **atomico dalla 0.2.1**: il conteggio e la registrazione sono un solo passo in una transazione con la riga del link bloccata (`SELECT ... FOR UPDATE`), quindi 50 risposte simultanee danno esattamente 5 righe e 5 mail (provato, `t_race.py`); vale l'ultima risposta, tutte restano nello storico (tabella `#__webgclientpreview_responses`), che e' tagliato a 100 risposte per link (le piu' vecchie si cancellano) e, dalla 0.2.2, resta anche quando il link si chiude (va via solo con la pulizia dello storico, dopo i mesi delle opzioni); la mail parte dopo la risposta (303 a corpo vuoto, connessione chiusa con `fastcgi_finish_request` o `litespeed_finish_request`, `ignore_user_abort(true)` dall'inizio: anche se il cliente chiude la pagina subito la risposta si salva e la mail parte, provato; timeout breve; se la mail non parte resta una riga nel log del componente, `administrator/logs/com_webgclientpreview.php`, senza testi del cliente): un mail server lento non trattiene il cliente e non puo' mai bloccare la risposta;
- gli script di aggiornamento del database si possono rilanciare: ogni ALTER e' marcato `/** CAN FAIL **/` (il segno che l'installatore di Joomla riconosce) e `CREATE TABLE` ha `IF NOT EXISTS`; dopo ogni installazione o aggiornamento lo script del pacchetto controlla che ogni colonna e l'indice di questa versione esistano davvero (`getTableColumns`, `getTableKeys`), rimette a posto quello che manca con un ALTER senza marcatore e, se non ci riesce, mostra un errore col nome del pezzo (provato togliendo colonne e indice a mano e il permesso ALTER all'utente del sito); non si puo' usare SQL dinamico (`PREPARE`) perche' Joomla esegue le query con istruzioni preparate, che `PREPARE` non accetta (provato);
- le etichette dei pulsanti vengono dalle opzioni (una costante di lingua o un testo libero, escapato).

## Icona nell'elenco articoli (0.2.0)
Nessun file del core viene toccato: il plugin di sistema legge la pagina gia' costruita dell'elenco, trova i titoli degli articoli e aggiunge l'icona agli articoli non visibili (`Access::canPreview`) per cui l'utente ha `core.edit` o `core.edit.own` (stesso controllo del pulsante). Una query per gli articoli e una (provata nel log di MariaDB) per lo stato dei link di tutta la pagina. Il dialogo e' il `joomla-dialog` del core.

## 4SEO (verifica in sola lettura su un sito vero, 22-12-2026)
Nessuna delle 25 tabelle `*_forseo_*` contiene un indirizzo con `wgp=` (pagine, collegamenti, errori, referrer, prestazioni, esclusioni). La
configurazione di 4SEO ha `collectIncomingUrls` e `collectIncoming404s` spenti (non registra gli indirizzi in arrivo ne' i 404) e
`collectApplyNoIndex` acceso (le pagine noindex, come l'anteprima, non entrano nella raccolta). Se servisse una cintura in piu', 4SEO offre le
liste `collectionExclusions` e `perfDataExclusions` (esclusione di indirizzi con segnaposto `{*}`, per esempio `{*}wgp={*}`). 4SEO scrive il suo
JSON-LD e le sue meta tag in un `onAfterRender` a priorita' minima: il plugin pulisce quindi anche subito prima dell'invio (`onBeforeRespond`).

## Cambio di nome e migrazione (0.3.0)
- **Codici e link invariati.** Il parametro `wgp`, il formato del codice (32 byte casuali), l'impronta SHA-256, la copia cifrata
  (secretbox con l'id dell'articolo nel testo cifrato) e il valore anti-CSRF delle risposte (`wgp-answer|token|ora`, firmato con il
  `csrf_seed` del link) non dipendono dal nome dell'estensione: con le stesse righe e la stessa chiave tutto continua a valere.
  Provato aggiornando da 0.1.0, 0.1.4, 0.2.1 e 0.2.2 con "Trova aggiornamenti" (`t_upgrade.py`): righe identiche, stessi URL aperti,
  "Copia link" restituisce l'URL inviato, una pagina d'anteprima aperta prima dell'aggiornamento risponde ancora.
- **Prima di installare (preflight)**: se c'e' la vecchia installazione, lo script controlla senza scrivere niente che la chiave
  vecchia si legga, che nella cartella nuova non ci sia gia' una chiave diversa, che la cartella del componente nuovo si possa
  scrivere e che le tabelle nuove, se esistono, siano vuote. Se un controllo fallisce l'aggiornamento si ferma prima di installare
  qualsiasi cosa (Joomla annulla), con il motivo: la vecchia installazione resta com'era.
- **Prima la chiave, poi le tabelle**: la chiave e' copiata byte per byte con creazione esclusiva (`fopen 'xb'`, umask 0077, poi
  0600) e confrontata con sha256 (due letture fallite non valgono come uguali), mai rigenerata. Non un hard link: Joomla, quando
  cancella la cartella del vecchio componente, porta ogni file a 0777 prima di eliminarlo, e un inode condiviso porterebbe la chiave
  nuova a 0777 (visto in prova, corretto). Poi un solo `RENAME TABLE`, atomico: le tabelle vuote appena create dal componente nuovo
  vanno a un nome temporaneo e le vecchie prendono il nome nuovo; le temporanee vuote si eliminano dopo. Se il `RENAME` fallisce si
  toglie la copia della chiave fatta in quel giro.
- **Se lo spostamento fallisce dopo l'installazione**: nessuna chiave nuova, i plugin nuovi restano spenti, la vecchia
  installazione resta accesa con tutti i suoi link, messaggio di errore. Rilanciare l'aggiornamento finisce lo spostamento da
  qualunque punto si fosse fermato (chiave gia' copiata e uguale, tabelle gia' rinominate: si ritrovano). Provato interrompendo
  davvero l'installazione dopo il `RENAME` (`t_upgrade.py`, `docs/test-0.3.0.md`).
- **Mai una chiave nuova al posto di quella vecchia**: lo script e il componente non generano una chiave finche' la chiave vecchia
  esiste, e lo script non la genera se ci sono copie cifrate senza chiave (sito a cui la chiave e' stata tolta a mano: le copie
  vecchie restano illeggibili, "Copia link" lo dice; i link nuovi avranno la loro chiave, creata al primo link). Dopo la
  disinstallazione delle estensioni vecchie, se la chiave vecchia esiste ancora si cancella (o almeno va a 0600).
- **Disinstallazione delle estensioni vecchie**: con un'istanza separata dell'installatore (non quella che sta installando il
  pacchetto nuovo); la loro SQL di disinstallazione (`DROP TABLE IF EXISTS` dei nomi vecchi) non trova piu' tabelle. Il sito degli
  aggiornamenti vecchio va via con il pacchetto, e se ne restasse uno con l'indirizzo vecchio lo toglie lo script.
- **Vecchi indirizzi di amministrazione** (`option=com_webganteprima`): solo nel lato amministrazione, solo a componente vecchio non
  installato, solo per un utente collegato con `core.login.admin`; la destinazione e' sempre `index.php?option=com_webgclientpreview`
  di questo sito con un elenco chiuso di parametri (`view` fra `links` e `link`, `tmpl=component`, `article_id` e `link_id` interi,
  `task` fra i cinque del componente e solo con POST). Nessun parametro dell'indirizzo diventa una destinazione: niente redirect
  aperti. GET con 303; POST con 307, che il browser rimanda con lo stesso corpo: il componente ricontrolla token del modulo e diritti
  come sempre. Un ospite riceve il modulo di accesso di Joomla.

## Registro attivita' (0.3.0)
- Righe in Utenti > Registro attivita' con `ActionlogModel::addLog`, contesto `com_webgclientpreview.link`: link generato (articolo,
  giorni), revocato, ricopiato, recuperato, risposta del cliente (solo l'esito, utente 0, "Cliente (link di anteprima)"), link chiusi
  con l'articolo nel cestino o cancellato (quanti), giro dell'attivita' pianificata che ha chiuso o pulito qualcosa (una riga), la
  migrazione (una riga). Le opzioni le registra il core (`com_config`).
- Mai nel registro: il codice, il link con `wgp=`, la chiave, il testo del commento del cliente, dati del cliente. Provato
  (`t_actionlog.py`).
- Si scrive solo se `com_actionlogs` e' attivo e `com_webgclientpreview` e' fra gli "Eventi da registrare"; l'estensione si aggiunge
  a quell'elenco solo alla prima installazione (o alla migrazione), e un aggiornamento non la rimette se l'amministratore l'ha tolta.
  Un errore del registro non ferma mai l'azione registrata.
- Le righe senza autore (risposta del cliente, attivita' pianificata) si scrivono con `user_id` 0 vero, con gli stessi campi del core:
  `addLog()` con utente 0 userebbe l'utente della richiesta (un amministratore collegato che risponde da un'anteprima, o la cui visita
  fa partire l'attivita', risulterebbe autore). Per queste righe non partono le mail di notifica del registro.
- **IP del cliente**: se nelle opzioni del Registro attivita' di Joomla e' acceso "Registra indirizzo IP" (`ip_logging`), anche la
  riga della risposta del cliente registra il suo indirizzo IP, come fa il core per ogni riga. Con l'opzione spenta (predefinito) no.


## Limiti noti, da sapere
- Il token e' nell'URL: finisce nei log del server e, se il sito ha Analytics o Umami, nel report della pagina visitata dal cliente.
  Per questo i link hanno scadenza e si revocano; il referrer verso terzi e' chiuso.
- Una cache davanti al sito (Cloudflare "Cache Everything") deve escludere le URL con `wgp` (l'origine manda `no-store`).
- Chi ha il link lo puo' inoltrare: e' il funzionamento voluto (link a scadenza, non identita'). Per vincolare a una persona servirebbe un login.
