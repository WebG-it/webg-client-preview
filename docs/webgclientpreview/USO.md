# WebG Client Preview: guida d'uso

Per chi gestisce il sito Joomla. Tutto si fa dall'amministrazione di Joomla: niente codice, niente riga di comando.
English version: [USAGE.md](./USAGE.md). Note di sicurezza: [../SICUREZZA.md](../SICUREZZA.md).

In una riga: mandi al cliente **un link privato a un articolo non ancora pubblicato**; lo vede nel layout vero del sito, senza
account, e se vuoi **lo approva o chiede modifiche** direttamente dalla pagina.

![La finestra Genera link di un articolo](./images/window.jpg)

## 1. Cosa ottieni

- Un pulsante **Genera link** nella barra di modifica dell'articolo e una piccola **icona** accanto al titolo in *Contenuti >
  Articoli*, per ogni articolo non visibile al pubblico (non pubblicato, inizio nel futuro o fine passata) e solo per chi può
  modificarlo.
- Un **link privato** a scadenza (15 giorni di default) che apre solo quell'articolo, nel tuo template, con una fascia discreta
  "Anteprima, non pubblicato. Link privato valido fino al ...". Niente accesso, niente sessione, nessun'altra pagina o bozza.
  Lo revochi e smette subito di funzionare.
- **Copia link** quando vuoi dall'elenco dei link, e **Recupera un link già inviato** per i link più vecchi.
- **Approvazione del cliente** (facoltativa): *Approvo* e *Chiedi modifiche* (con commento) sulla pagina d'anteprima, una mail
  agli amministratori del sito, lo storico di ogni risposta.
- La panoramica **Link di anteprima e risposte dei clienti**: tutti i link e tutte le risposte del sito, con filtri e ricerca.
- Righe nel **Registro attività** di Joomla per ogni azione principale.
- Un'**attività pianificata** che chiude i link scaduti e pulisce lo storico vecchio.

Requisiti: Joomla 6.0 o successivo (fatta per la 6 e pronta per la 7; non Joomla 5), PHP 8.3 o successivo, MySQL o MariaDB.
Funziona con o senza l'estensione PHP sodium. Provata su Joomla 6.2 con il plugin *Behaviour - Backward Compatibility* spento.

## 2. Installare e aggiornare

*Sistema > Installa > Estensioni > Carica pacchetto*, trascina `pkg_webgclientpreview-<versione>.zip` (dalla
[cartella dist](https://github.com/WebG-it/webg-client-preview/tree/main/dist)). L'installazione accende i tre plugin. Le
versioni successive arrivano in *Sistema > Aggiorna > Estensioni* come per ogni estensione.

**Se hai la versione precedente (0.2.2 o prima, installata come "pkg_webganteprima")**: usa *Sistema > Aggiorna > Estensioni*.
Lì trovi la 0.3.0, che sposta da sola la vecchia installazione nella nuova: ogni link già inviato mantiene il suo indirizzo e
continua a funzionare, restano risposte, opzioni, permessi e attività pianificata, e la vecchia estensione viene tolta. I
preferiti e i link delle mail verso le vecchie pagine di amministrazione portano alle nuove. Niente da fare a mano.

## 3. Mandare un link di anteprima

1. Apri un articolo non pubblicato (o salva come non pubblicato un articolo nuovo).
2. Premi **Genera link** nella barra (fra Controllo accessibilità e Aiuto).
3. Scegli i giorni (il predefinito e il massimo sono nelle opzioni), aggiungi una nota se vuoi (per esempio a chi lo mandi),
   premi **Genera link**.
4. Premi **Copia** e manda il link al cliente per mail o in chat.

La finestra elenca i link di quell'articolo con scadenza, aperture, risposta del cliente e **Copia link** / **Revoca**. Dalla
finestra, **Tutti i link e le risposte** apre la panoramica.

![L'anteprima vista dal cliente](./images/preview.jpg)

## 4. Cosa vede il cliente

L'articolo nel template del sito, con una fascia sottile in basso "Anteprima, non pubblicato". Con l'approvazione accesa la
fascia ha due pulsanti: **Approvo** e **Chiedi modifiche**, che vuole un breve commento. Il cliente può cambiare idea: vale
l'ultima risposta, si tengono tutte. Quando il link scade o lo revochi, lo stesso indirizzo mostra la normale "pagina non
trovata" del sito.

La pagina non viene mai indicizzata dai motori di ricerca, non va mai in cache e non manda il referrer ad altri siti.

## 5. Approvazione del cliente e mail

*Componenti > WebG Client Preview > Opzioni > Approvazione del cliente*:

- **Approvazione del cliente**: accesa o spenta (spenta di default).
- **Indirizzi email in più**: chi riceve la mail oltre agli amministratori. Gli amministratori sono i Super Users attivi con
  *Ricevi email di sistema* (tutti i Super Users attivi se nessuno ce l'ha).
- **Mittente delle mail di notifica** e **Nome del mittente**: facoltativi; vuoti vuol dire il mittente del sito. Usa un indirizzo
  per cui il server può spedire (SPF e DKIM del suo dominio).
- **Risposte per link all'ora** e **Tetto di mail all'ora per tutto il sito**: limiti contro gli abusi.
- **Testo del pulsante Approvo** e **Testo del pulsante Chiedi modifiche**: vuoti di default (il testo tradotto si vede come
  suggerimento e si usa nella pagina); scrivi parole tue, oppure cambia il predefinito con le sostituzioni di lingua di Joomla
  (chiavi `PLG_SYSTEM_WEBGCLIENTPREVIEW_APPROVE` e `PLG_SYSTEM_WEBGCLIENTPREVIEW_CHANGES`).

La mail dice quale articolo, l'esito, il commento e ha un link **Apri** all'articolo in amministrazione (serve l'indirizzo del
sito in *live_site*).

![La panoramica di tutti i link e le risposte](./images/overview.jpg)

## 6. La panoramica: tutti i link e tutte le risposte

Tre strade, per chi può gestire il componente:

- *Componenti > WebG Client Preview*, oppure l'icona **Link di anteprima e risposte** nel blocco *Sito* del Pannello di
  controllo (si spegne nelle opzioni);
- il pulsante **Link di anteprima e risposte** nella barra di *Contenuti > Articoli*;
- **Tutti i link e le risposte** nella finestra Genera link.

Ogni riga mostra l'articolo, la nota, chi ha creato il link, scadenza, aperture, l'esito attuale con data e motivo, l'ultimo
motivo di modifica e tutto lo storico delle risposte. Filtri: tutti, attivi, approvati, modifiche richieste, in attesa, revocati
o scaduti; ricerca per titolo o nota; ordinamento e paginazione di Joomla. I link revocati, scaduti e di articoli cancellati
restano nello storico (non aprono mai più niente) per i mesi delle opzioni (24 di default).

![L'icona nell'elenco articoli](./images/article-list.jpg)

## 7. L'icona nell'elenco articoli

Accanto al titolo di ogni articolo non visibile, una piccola icona senza testo: grigia, nessun link; blu, link attivo senza
risposta; verde, approvato; arancione, modifiche richieste. Passandoci sopra si legge il significato, con un clic si apre la
finestra Genera link. Si spegne nelle opzioni (*Icone*).

![Le opzioni](./images/options.jpg)

## 8. Opzioni

- **Link di anteprima**: durata predefinita e massima in giorni.
- **Approvazione del cliente**: vedi il punto 5.
- **Icone**: icona nell'elenco articoli, icona nel Pannello di controllo.
- **Storico**: mesi di storico da tenere.
- **Permessi**: chi apre la panoramica e le opzioni (*Accesso all'interfaccia di amministrazione*). Generare e revocare un link
  richiede il diritto di modificare quell'articolo (*Modifica*, o *Modifica propri* sui propri articoli), come in Joomla.

![Il Registro attività](./images/actionlog.jpg)

## 9. Registro attività

*Utenti > Registro attività* mostra: link generato (articolo e giorni), revocato, ricopiato, recuperato; le risposte del
cliente (come "Cliente (link di anteprima)", solo l'esito, mai il commento); i link chiusi perché l'articolo è finito nel
cestino o è stato cancellato; ogni giro dell'attività pianificata che ha chiuso o pulito qualcosa; lo spostamento dalla
vecchia installazione. Le modifiche alle opzioni le registra Joomla stesso. Un codice o un link non compaiono mai nel registro.

Le righe seguono l'opzione *Eventi da registrare* del Registro attività: l'estensione ci viene aggiunta alla prima
installazione; se la togli non si registra niente (un aggiornamento non la rimette).

## 10. Attività pianificata

*Sistema > Attività pianificate > Nuova > Chiudi i link di anteprima scaduti e pulisci lo storico*: chiude per sempre i link
scaduti e cancella lo storico più vecchio dei mesi delle opzioni. Senza l'attività succede lo stesso quando si apre la
panoramica; un link scaduto è comunque rifiutato.

## 11. Da sapere

- **Tieni acceso il plugin *Page Cache - WebG Client Preview***: tiene le pagine d'anteprima fuori dalla cache di Joomla.
- Dietro una CDN con regole "metti in cache tutto" (per esempio Cloudflare), escludi gli indirizzi con il parametro `wgp`.
- Chi ha il link lo può inoltrare: è un link a scadenza, non un'identità. Revocalo quando non serve più.
- Il codice è nell'indirizzo, quindi finisce nei log del server e nei report delle pagine degli strumenti di statistica.
- **Backup**: `administrator/components/com_webgclientpreview/key.php` (la chiave di *Copia link*) è un file normale del sito e va
  nei backup; il backup si custodisce come ogni backup del sito, contiene database e chiave insieme.
- La disinstallazione toglie le tabelle e i link.

## 12. Assistenza

Domande e problemi: [issues](https://github.com/WebG-it/webg-client-preview/issues). Note di rilascio:
[CHANGELOG.md](../../CHANGELOG.md). Fatta da [WebG](https://www.webg.it). GPL v2 o successiva.
