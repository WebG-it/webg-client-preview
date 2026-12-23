# WebG Client Preview: pagina prodotto e scheda JED (italiano)

Testi in bozza, non pubblicati. La fonte dei fatti e' `README.md`, `CHANGELOG.md`, `docs/SICUREZZA.md` di questo repository.

## Nome
WebG Client Preview

## Descrizione breve (JED, massimo 150 caratteri, qui in italiano per webg.it)
Mostra a un cliente un articolo Joomla non pubblicato con un link privato a scadenza. Senza login. Approvazione facoltativa e icona nell'elenco articoli.

## Riga di sintesi (lista estensioni di webg.it)
Manda ai clienti il link privato di anteprima di un articolo non pubblicato, con scadenza e, se vuoi, la risposta Approvo / Chiedi modifiche per mail.

## Descrizione lunga
**WebG Client Preview** ti permette di far vedere a un cliente un articolo non ancora pubblicato, nel layout vero del tuo sito, senza dargli un account Joomla e senza pubblicare niente.

Apri l'articolo, premi **Genera link**, scegli per quanti giorni vale (15 di default, modificabile per ogni link) e copialo. Il cliente apre il link e vede solo quell'articolo: il link non apre nessun'altra pagina o bozza del sito. Quando scade, o quando lo revochi, smette di funzionare subito.

**Approvazione del cliente (facoltativa, spenta di default).** Accendila nelle opzioni e il cliente trova nell'anteprima due pulsanti: **Approvo** e **Chiedi modifiche**, con commento obbligatorio. L'ultima risposta, con data e commento, resta sul link, tutte le risposte vanno in uno storico, le vedi nella finestra Genera link e nella panoramica, e gli amministratori del sito (Super Users che ricevono le email di sistema) ricevono una mail, e puoi aggiungere altri indirizzi. Il cliente puo' cambiare idea: vale l'ultima risposta.

**Un'icona nell'elenco articoli (facoltativa, accesa di default).** Accanto al titolo di ogni articolo non visibile al pubblico una piccola icona dice com'e' messo: nessun link, link attivo, approvato, modifiche richieste. Un clic apre la stessa finestra Genera link.

### Funzioni
- Link privato con codice casuale, scadenza (15 giorni di default, massimo deciso da te) e revoca immediata.
- Mostra l'articolo nel template vero del sito. Funziona con YOOtheme Pro e con gli altri costruttori di pagine perche' usa la normale vista articolo.
- Si apre solo quell'articolo: nessuna sessione, nessun login, nessun permesso in piu' altrove; le altre bozze non compaiono, nemmeno nella navigazione precedente/successivo.
- Pulsante Genera link nella barra dell'articolo, solo per gli articoli non visibili e solo per chi puo' modificarli.
- Elenco dei link attivi di un articolo con scadenza, ultima apertura e revoca; panoramica di tutti i link come storico: esito e motivo di ogni risposta, anche per i link revocati o scaduti e per gli articoli cancellati, con filtri, ricerca e paginazione.
- Si puo' ricopiare un link in qualsiasi momento dalla lista (copia cifrata, chiave in un file fuori dal database) e recuperare i link gia' inviati.
- Approvazione del cliente facoltativa, con mail, commento, storico e limite di risposte.
- Icona facoltativa in Contenuto > Articoli, una sola query al database per tutta la pagina.
- Le pagine d'anteprima sono noindex, mai in cache (anche con la Page Cache di Joomla e le cache dei CDN), non mandano il referrer e portano un piccolo banner "Anteprima, non pubblicato".
- Panoramica "Link di anteprima e risposte dei clienti", raggiungibile dalla finestra Genera link, da un pulsante nell'elenco articoli e da un'icona nel Pannello di controllo.
- Righe nel Registro attivita' per ogni azione principale (mai un codice o un link).
- Attivita' pianificata per chiudere i link scaduti e pulire lo storico oltre i mesi che scegli. File di lingua: inglese e italiano.
- Nessuna modifica ai file del core di Joomla; scritta con namespace, service provider ed eventi tipizzati per Joomla 6 e pronta per Joomla 7.

### Sicurezza in breve
Codici casuali da 32 byte, per riconoscere un link si usa solo l'impronta SHA-256, ogni codice vale per un solo articolo, la scadenza si controlla sul server, ogni azione ha protezione CSRF e controllo dei permessi (`core.edit` / `core.edit.own` su quell'articolo), tutte le query usano parametri vincolati, ogni testo in uscita e' escapato. Un link sbagliato, scaduto o revocato riceve la stessa risposta di nessun link. Il modulo del cliente e' protetto dal codice del link, da un valore anti-CSRF senza sessione, accetta solo POST, commenti di solo testo con lunghezza massima, nessuna iniezione nelle intestazioni delle mail e un limite di risposte all'ora. Le note complete della revisione sono nella documentazione.

### Requisiti
- Joomla 6.0 o successivo (pensata per Joomla 6 e 7; Joomla 5 non e' supportato).
- PHP 8.3 o successivo; funziona con l'estensione PHP sodium o con la libreria sodium_compat che Joomla carica quando l'estensione manca.
- MySQL o MariaDB come per Joomla.
- Se il sito sta dietro un CDN con regole "cache everything", escludi gli indirizzi col parametro `wgp` (le pagine mandano `no-store`).
- Tieni attivo il plugin "Page Cache - WebG Client Preview" (tiene le anteprime fuori dalla Page Cache di Joomla).

### Cosa si installa
Un solo pacchetto: il componente, il plugin di sistema, il plugin della page cache e il plugin dell'attivita' pianificata.

### Licenza
GNU General Public License versione 2 o successiva.

### Documentazione e assistenza
- Documentazione e note di sicurezza: https://github.com/WebG-it/webg-client-preview (README e cartella docs).
- Note di rilascio: CHANGELOG.md nello stesso repository.
- Assistenza e contatti: WebG, https://www.webg.it

## Campi della scheda JED (proposta)
- **Categoria:** Contenuti / flusso di lavoro e revisione dei contenuti (o la categoria "revisione contenuti" piu' vicina).
- **Etichette:** anteprima, bozza, approvazione, cliente, non pubblicato, articolo, revisione, link con codice
- **Versioni di Joomla:** 6.x
- **Licenza:** GPL
- **Tipo:** gratuita
- **Server di aggiornamento:** https://raw.githubusercontent.com/WebG-it/webg-client-preview/main/updates.xml
- **Schermate:** `docs/webgclientpreview/images/` (1200x525). Campi del modulo JED: `docs/JED-listing.md`.
