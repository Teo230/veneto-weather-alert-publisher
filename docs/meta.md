# Configurazione Meta — Facebook e Instagram

Questa guida è pensata per un'associazione che pubblica sui propri account, con Docker.
Ogni installazione usa la propria Meta App; non occorre un account condiviso tra gli utilizzatori di questo repository.
Il publisher non implementa una pagina di login OAuth: legge credenziali già autorizzate da Meta.

## 1. Prerequisiti

- Un account personale Facebook con accesso alla Pagina dell'associazione e autorizzazione a pubblicare contenuti.
- Per Instagram, un account **professionale** (Business o Creator). Per il percorso Facebook Login, collegarlo alla Pagina Facebook.
- In [Meta Business Suite](https://business.facebook.com/), aprire Impostazioni e verificare che Pagina e account Instagram siano nel portfolio aziendale corretto e assegnati all'amministratore.
- Un account [Meta for Developers](https://developers.facebook.com/) registrato.

Non servono account pubblicitari per pubblicare normali post.

## 2. Creare la Meta App

1. Aprire [My Apps](https://developers.facebook.com/apps/) e selezionare **Create App**.
2. Assegnare un nome, ad esempio `Veneto Weather Alert Publisher - Nome associazione`, e un indirizzo email di contatto.
3. Per Facebook selezionare il caso d'uso **Manage everything on your Page**. Per Instagram aggiungere **Manage messaging & content on Instagram**. I casi d'uso disponibili dipendono dal tipo di app; se non sono combinabili, creare due app separate.
4. Associare l'app al portfolio aziendale dell'associazione (necessario per Unified Login).
5. Completare la creazione. In App Settings > Basic sono disponibili App ID e App Secret. Non sono i token richiesti dal publisher.
6. In Use cases > Customize verificare i permessi e lo stato di accesso. I nomi delle voci possono variare con la lingua e il tipo di app.

Iniziare in Development con account propri e utenti con ruolo nell'app. Per l'uso effettivo, verificare modalità Live, accesso ai permessi, eventuale App Review e Business Verification richiesti da Meta. Un post di test potrebbe non essere visibile al pubblico. Non usare l'automazione come unico canale di allerta.

## 3. Facebook: recuperare ID della Pagina e token

### 3.1 Autorizzare l'app

Aprire [Graph API Explorer](https://developers.facebook.com/tools/explorer/).
Selezionare **la propria app** dal menu Meta App, scegliere la versione Graph API e ottenere uno User Access Token (non App Token) per l'utente con accesso alla Pagina.

| Permesso | Scopo |
|---|---|
| `pages_show_list` | Elencare le Pagine gestite |
| `pages_read_engagement` | Leggere informazioni della Pagina |
| `pages_manage_posts` | Creare post e foto |
| `instagram_basic` | Solo per Instagram con Facebook Login |
| `instagram_content_publish` | Solo per Instagram con Facebook Login |

Premere Generate Access Token e autorizzare la Pagina desiderata. Se un permesso non appare, tornare alla personalizzazione del caso d'uso e verificarne l'accesso. L'utente deve poter creare contenuti per la Pagina (task `CREATE_CONTENT`).

### 3.2 Ottenere un token di durata adeguata

Aprire [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/) con lo User Access Token. Controllare che appartenga all'app e abbia gli scope richiesti. Se disponibile, utilizzare **Extend Access Token** per ottenere uno User Access Token a lunga durata; altrimenti seguire la procedura ufficiale di [scambio del token](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived/). Lo scambio richiede App ID, App Secret e token utente: effettuarlo in un ambiente privato.

Nel Graph API Explorer inserire il token utente a lunga durata, selezionare GET ed eseguire:

```text
/me/accounts?fields=id,name,access_token,tasks,instagram_business_account{id,username}
```

Se non si usa Instagram o il permesso non è disponibile, omettere il campo `instagram_business_account{id,username}`.

Esempio indicativo (non sono credenziali reali):

```json
{
  "data": [
    {
      "id": "123456789",
      "name": "Pagina associazione",
      "access_token": "<PAGE_ACCESS_TOKEN>",
      "tasks": ["CREATE_CONTENT"],
      "instagram_business_account": {
        "id": "987654321",
        "username": "associazione"
      }
    }
  ]
}
```

Copiare l'ID e il token della **Pagina corretta**, non il token utente iniziale.
Se la Pagina non compare, controllare assegnazione asset, ruoli e autorizzazioni concesse. Se necessario, seguire la paginazione della risposta.

```dotenv
META_GRAPH_API_VERSION=v27.0
FACEBOOK_PAGE_ID=123456789
FACEBOOK_PAGE_ACCESS_TOKEN=<PAGE_ACCESS_TOKEN>
```

Qui `v27.0` è la versione indicata negli esempi Meta al momento della stesura: usare la versione supportata dalla propria app, selezionata nell'Explorer.

### 3.3 Verificare

Nel Graph API Explorer impostare il nuovo Page Access Token ed eseguire `GET /me?fields=id,name`. L'identità restituita deve essere la Pagina, non il profilo personale. Nel Debugger controllare i permessi, l'app di appartenenza, gli asset autorizzati e le eventuali scadenze. Un Page Access Token derivato da uno User Access Token a lunga durata può non avere una scadenza programmata, ma resta revocabile.

## 4. Instagram: scegliere il tipo di accesso

| Modalità | Valore di INSTAGRAM_LOGIN_MODE | Host API | Permessi di pubblicazione |
|---|---|---|---|
| Facebook Login | `facebook` | graph.facebook.com | instagram_basic, instagram_content_publish |
| Unified Login | `unified` | graph.facebook.com | instagram_basic, instagram_content_publish |
| Instagram Login (precedente) | `instagram` | graph.instagram.com | instagram_business_basic, instagram_business_content_publishing |

Se Facebook e Instagram sono già collegati, il percorso Facebook Login è comodo perché può riutilizzare il token della Pagina, se autorizzato. Meta propone Unified Login per le nuove integrazioni. Scegliere una modalità realmente disponibile nella propria app. Non mescolare ID ottenuti con un flusso e token ottenuti con un altro.

### 4.A Facebook Login — Pagina e Instagram collegati

1. Abilitare i permessi Instagram della tabella al punto 3.1, oltre a quelli per la Pagina. A seconda dei ruoli nel Business Manager, Meta può richiedere ulteriori autorizzazioni: seguire i requisiti della propria app.
2. Autorizzare gli asset e ripetere la procedura del punto 3 per ottenere un Page Access Token con i permessi Instagram.
3. Recuperare `instagram_business_account.id` dalla risposta di `/me/accounts`, oppure interrogare `GET /<PAGE_ID>?fields=instagram_business_account{id,username}` con il token della Pagina.
4. Configurare il file `.env`:

```dotenv
INSTAGRAM_LOGIN_MODE=facebook
INSTAGRAM_ACCOUNT_ID=987654321
INSTAGRAM_ACCESS_TOKEN=<PAGE_ACCESS_TOKEN_AUTORIZZATO_ANCHE_PER_INSTAGRAM>
```

Se il campo Instagram è assente, controllare che il profilo sia professionale, collegato alla Pagina e assegnato all'utente/portfolio.

### 4.B Unified Login — nuova integrazione

1. Aprire My Apps > app > Use cases > Manage messaging & content on Instagram > Customize.
2. Aprire **API setup with Unified login**. Se manca, verificare che l'app appartenga a un business portfolio e usi Facebook Login for Business.
3. Per il test con account proprio, aprire **Generate access tokens**. Aggiungere l'account professionale come Instagram Tester.
4. Entrare in Instagram dal browser con tale account, aprire Impostazioni > autorizzazioni dei siti web > app e siti web > inviti tester e accettare.
5. Tornare alla dashboard Meta, scegliere Generate token, completare l'autorizzazione e conservare il token in privato: compare una sola volta. Verificare che includa `instagram_basic` e `instagram_content_publish`.
6. Per un Business Integration System User Access Token, la documentazione Meta indica `GET /me/assigned_instagram_accounts?fields=id,username` per ricavare gli ID autorizzati. Usare l'ID dell'account corretto. Se il token di test non supporta l'endpoint, utilizzare l'ID visualizzato nella dashboard e verificare con la richiesta di lettura seguente.

```dotenv
INSTAGRAM_LOGIN_MODE=unified
INSTAGRAM_ACCOUNT_ID=<INSTAGRAM_ACCOUNT_ID>
INSTAGRAM_ACCESS_TOKEN=<UNIFIED_ACCESS_TOKEN>
```

La configurazione del flusso completo per nuovi clienti richiede `config_id`, redirect HTTPS, scambio del codice e configurazione dei webhook secondo Meta. Tale onboarding non è implementato in questo container: i token di test sono solo per la verifica in Development. Per l'uso operativo ottenere un token autorizzato e di durata appropriata tramite le procedure ufficiali disponibili per la propria app. Valutare un system user per asset propri se l'app e il portfolio risultano idonei.

### 4.C Instagram Login — installazioni precedenti

Se già si usa **API setup with Instagram login** nella propria app, utilizzare il token dell'account professionale ottenuto da quel flusso, con permessi `instagram_business_basic` e `instagram_business_content_publishing`. Impiegare l'ID restituito dal flusso Instagram e configurare:

```dotenv
INSTAGRAM_LOGIN_MODE=instagram
INSTAGRAM_ACCOUNT_ID=<INSTAGRAM_ACCOUNT_ID>
INSTAGRAM_ACCESS_TOKEN=<INSTAGRAM_LOGIN_TOKEN>
```

Le installazioni senza la variabile INSTAGRAM_LOGIN_MODE mantengono questa modalità per compatibilità.

### 4.D Verifica Instagram senza creare post

Con il token autorizzato consultare `GET /<INSTAGRAM_ACCOUNT_ID>?fields=id,username` sull'host della modalità scelta. Ad esempio da Bash su Linux, senza scrivere il token letterale nella cronologia:

```bash
read -rsp 'Instagram access token: ' TOKEN; echo
curl -sS -H "Authorization: Bearer $TOKEN" \
  'https://graph.facebook.com/v27.0/<INSTAGRAM_ACCOUNT_ID>?fields=id,username'
unset TOKEN
```

Sostituire host, ID e versione con quelli effettivi. Verificare corrispondenza dell'account, scope e scadenza. La lettura non prova che il permesso di pubblicazione sia operativo.

Instagram accetta immagini JPEG pubblicamente raggiungibili e conformi ai limiti Meta. Il publisher crea un container media, attende il completamento e pubblica; più immagini creano un carousel. Eventuali PNG richiedono una conversione e hosting media autorizzato, non inclusi nel progetto.

## 5. Attivare il container

In `config.yaml` verificare i blocchi dei connettori e mantenere inizialmente il dry run attivo. Esempio dei soli valori da modificare (non sostituire l'intero file):

```yaml
publishing:
  dry_run: true
connectors:
  facebook:
    enabled: true
  instagram:
    enabled: true
```

```bash
docker compose build
docker compose run --rm weather-alert-publisher --preview
docker compose up -d
docker compose logs -f weather-alert-publisher
```

L'anteprima non invia richieste a Meta: serve per controllare bollettino, immagini e testo. Verificare separatamente i token come sopra e, prima dell'uso reale, effettuare una pubblicazione controllata su account di test con `dry_run: false`, solo in presenza di un'allerta che soddisfa il filtro. Non alterare i bollettini ufficiali per generare un falso allarme. Verificare anche la visibilità del post da un account senza ruolo nell'app.

## 6. Risoluzione problemi e manutenzione

| Problema | Controllare |
|---|---|
| `OAuthException`, codice 190 | Token scaduto, revocato o appartenente a un'altra app |
| Codice 10 / 200 | Permessi, ruoli e accesso ai singoli asset, App Review |
| Pagina non elencata | Token utente, pages_show_list, accesso alla Pagina |
| Instagram non trovato | Account professionale, collegamento se necessario, ID, host e tipo token |
| Media container ERROR | URL pubblicamente raggiungibile, formato JPEG, limiti immagine |
| Post visibile solo agli amministratori | Modalità Development/Live e accessi richiesti da Meta |
| Nessun post | Dry run, allerta rilevante e stato SQLite (vedi README) |

- Conservare `.env` esclusivamente sul server; non condividere token, App Secret o screenshot con credenziali. Limitare l'accesso al file (su Linux, `chmod 600 .env`).
- Il container non rinnova automaticamente i token. Controllare regolarmente scadenza, revoche e permessi; predisporre un promemoria prima della scadenza.
- Dopo la rotazione, aggiornare `.env` e ricreare il servizio: `docker compose up -d --force-recreate weather-alert-publisher`. Un semplice restart non ricarica le variabili d'ambiente.
- Non eliminare SQLite per ripetere un invio: verificare gli esiti prima di intervenire.

## Documentazione ufficiale

- [Graph API Explorer](https://developers.facebook.com/tools/explorer/)
- [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/)
- [Pages API](https://developers.facebook.com/docs/pages-api/)
- [Long-lived access tokens](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived/)
- [Page photos](https://developers.facebook.com/docs/graph-api/reference/page/photos/)
- [Instagram Platform](https://developers.facebook.com/docs/instagram-platform/)
- [Unified Login setup](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started)
- [Unified Login authentication](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication)
- [Content Publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing)
