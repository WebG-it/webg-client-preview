# Sicurezza di WebG Anteprima clienti (0.1.0)

Documento per la revisione di sicurezza. Il codice e' piccolo: `src/com_webganteprima/admin/src/Service/` (token,
accesso), `src/plg_system_webganteprima/src/` (servire l'anteprima), `Controller/LinkController.php` (creare e revocare).

## Token
- 32 byte da `random_bytes()`, base64url, 43 caratteri. Non e' firmato: non si usa il segreto di Joomla, quindi niente
  da ruotare e niente che il revert della PR core 48030 (token firmati col segreto del sito) possa riproporre.
- Nel database solo `sha256(token)` (colonna unica). Il token intero si vede una volta sola, subito dopo la creazione
  (passa dallo stato utente di sessione sul server, mai da URL). Non e' recuperabile: per ritirarlo si revoca.
- Legato a un articolo: la ricerca ha sempre insieme `token_hash`, `article_id`, `expires > now` (bind, ora del server in UTC);
  poi `hash_equals` sull'impronta. Scadenza e revoca (cancellazione della riga) valgono alla richiesta successiva.
- Formato verificato (`^[A-Za-z0-9_-]{43}$`) prima di toccare il database: un array o una stringa diversa si ignora.

## Cosa apre e cosa no
- Solo `GET option=com_content&view=article&id=N` senza task, formato html, con `wgp` valido per N e articolo **non**
  visibile al pubblico (stesso criterio del pulsante e della creazione, `Access::canPreview`: non Pubblicato, oppure
  Pubblicato/Archiviato ma con inizio futuro o fine passata). Un articolo gia' visibile, **archiviato** compreso (per Joomla
  e' visibile), ignora il token e la pagina e' quella normale. Un articolo **nel cestino** non si apre mai col token e al passaggio
  nel cestino (da elenco o da salvataggio) i suoi link vengono revocati.
- Meccanismo: per quella richiesta l'identita' dell'applicazione diventa `PreviewUser`, lo stesso utente (guest resta guest,
  stessi gruppi e livelli di accesso) con un solo diritto in piu': `core.edit.state` sull'asset `com_content.article.N`.
  E' il diritto che il modello articolo del core guarda per togliere il filtro "solo pubblicati"; qualsiasi altra azione o
  altro asset va al controllo normale. L'oggetto non viene salvato in sessione, nessun cookie, nessun login.
- Page Navigation: col diritto concesso sull'articolo il plugin del core elencherebbe vicini e bozze della categoria. Il plugin di
  sistema, su `onContentBeforeDisplay` con priorita' alta, mette `show_item_navigation=0` per quella richiesta (provato: la pagina
  non nomina altre bozze). Gli altri punti del core che leggono `core.edit.state` guardano il componente o la categoria, non
  l'articolo, quindi non sono toccati (elenchi, in evidenza, tag, mod_articles, associazioni). Elementi di navigazione/vicini di
  YOOtheme: non verificabili nel codice qui, da provare su cardiolab con una bozza vicina nella stessa categoria.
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
`pagecache` che esclude ogni URL con `wgp` dalla Page Cache. **Il plugin "Page Cache - WebG Anteprima clienti" deve restare
attivo**: senza, con "System - Page Cache" acceso la pagina d'anteprima viene messa in cache (per Joomla l'utente resta un guest)
e, dopo la revoca o la scadenza, lo stesso URL continuerebbe a mostrare l'articolo fino alla fine della cache (provato: `t_cache.py
--without-pagecache-plugin` fallisce, col plugin passa). Il pacchetto lo attiva da solo all'installazione; non va spento,
neanche se il sito non usa la Page Cache oggi (potrebbe accenderla domani),
contatore visite non incrementato, banner con testo da file di lingua e data formattata, escapato.

## Backend
- Creare e revocare: POST, token CSRF Joomla (`checkToken('post')`), diritto `core.edit` sull'articolo o `core.edit.own` sul proprio
  (stessa regola del core), articolo esistente e non visibile, durata limitata al massimo di opzione, al massimo 50 link attivi per articolo.
- La revoca ha `id` del link e `article_id` insieme: non si revoca un link di un altro articolo.
- Panoramica di tutti i link: `core.manage` sul componente, controllato dal dispatcher e di nuovo nella vista (non si raggiunge con
  `task=link.display` o altri task). Saltano `core.manage` solo la finestra di un articolo e i task `link.generate` e `link.revoke`,
  e ognuno controlla il diritto di modifica su quell'articolo.
- Query con bind (`createQuery`, `ParameterType`), output con `htmlspecialchars`, nota del link filtrata (`getString`) e limitata a 190 caratteri.

## Limiti noti, da sapere
- Il token e' nell'URL: finisce nei log del server e, se il sito ha Analytics o Umami, nel report della pagina visitata dal cliente.
  Per questo i link hanno scadenza e si revocano; il referrer verso terzi e' chiuso.
- Una cache davanti al sito (Cloudflare "Cache Everything") deve escludere le URL con `wgp` (l'origine manda `no-store`).
- Chi ha il link lo puo' inoltrare: e' il funzionamento voluto (link a scadenza, non identita'). Per vincolare a una persona servirebbe un login.
