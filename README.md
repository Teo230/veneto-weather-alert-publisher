# Veneto Weather Alert Publisher

Automazione self-hosted per condividere i bollettini di allerta del Centro Funzionale Decentrato (CFD) del Veneto su Facebook, Instagram, WhatsApp e Telegram. Tutti i connettori sono opzionali e disabilitati per impostazione predefinita. Il container viene compilato localmente: nessuna immagine applicativa precompilata è pubblicata.

> **Progetto indipendente, non ufficiale.** 
Non sostituisce le comunicazioni istituzionali o i canali operativi di emergenza. La fonte resta la [Regione del Veneto](https://www.regione.veneto.it/web/protezione-civile). Verificare anche le condizioni di riutilizzo delle immagini regionali prima della pubblicazione.

## Installazione

Richiede Docker Engine e Docker Compose v2. Scegliere una versione dalla pagina [Releases](https://github.com/Teo230/veneto-weather-alert-publisher/releases) e sostituire la tag nell'esempio seguente con quella desiderata.

```bash
git clone --branch v0.1.0 https://github.com/Teo230/veneto-weather-alert-publisher.git

cd veneto-weather-alert-publisher
cp config.example.yaml config.yaml
cp .env.example .env
```

1. Inserire in config.yaml il Comune e le zone ufficiali, verificandole presso il CFD. La lista è vuota intenzionalmente: nessuna zona viene presunta.
2. Attivare i connettori desiderati e completare esclusivamente le relative credenziali in .env.
3. Personalizzare i file TXT in templates/ (montati in sola lettura).
4. Verificare l'anteprima:

```bash
docker compose build
docker compose run --rm weather-alert-publisher --preview
```

La modalità `preview` mostra tutti i template, anche quelli dei connettori disabilitati, senza invocare API social o modificare SQLite. 
La modalità `dry_run`, invece, mantiene il monitor attivo e mostra solo i connettori abilitati quando esiste un'allerta rilevante.

Dopo aver verificato origine, zona, immagini e contenuto, impostare `publishing.dry_run` a `false` ed eseguire:

```bash
docker compose up -d --build
docker compose logs -f weather-alert-publisher
```

Non esporre porte per il publisher. Per conservare SQLite usare il volume Docker publisher-data; non eseguire contemporaneamente due publisher sullo stesso volume.

## Versioni e aggiornamenti

Ogni [GitHub Release](https://github.com/Teo230/veneto-weather-alert-publisher/releases) ha una tag Git `vMAJOR.MINOR.PATCH`, per esempio `v0.1.0`.
Il Compose di quella release costruisce e assegna automaticamente all'immagine locale la medesima tag: `veneto-weather-alert-publisher:v0.1.0`.
Non vengono pubblicate immagini applicative su Docker Hub o GHCR.

Per scegliere una versione, scaricare quella tag (sostituire `v0.1.0` con una versione esistente nella pagina Releases). Da un'installazione esistente, arrestare il servizio, conservare configurazione, template personalizzati e volume SQLite e passare alla tag desiderata:

```bash
docker compose stop weather-alert-publisher
git fetch --tags
git switch --detach v0.1.0
docker compose build weather-alert-publisher
docker compose up -d --force-recreate weather-alert-publisher
```

Eseguire i comandi dalla stessa directory di installazione, senza sovrascrivere `.env` o `config.yaml`. Prima del cambio controllare le eventuali modifiche locali ai template (`git status`) e salvare una copia di configurazione, template e database. In caso di downgrade verificare prima la compatibilità dello schema SQLite e della configurazione. Non rimuovere il volume per cambiare versione.

Verificare la tag configurata e l'immagine in uso:

```bash
docker compose config --images
docker compose images
```

La selezione avviene sulla sorgente Git, non rinominando l'immagine: in questo modo si compila il codice effettivo della release scelta.

### Rilasciare una nuova versione (manutentori)

1. Aggiornare `__version__` in `src/weather_alert_publisher/__init__.py` seguendo MAJOR.MINOR.PATCH (ad esempio da `0.1.0` a `0.1.1`).
2. Impostare la stessa tag, con prefisso `v`, nel campo `image` del servizio in `docker-compose.yml`.
3. Integrare le modifiche in `main`.

GitHub Actions esegue i test, verifica la corrispondenza tra versione Python e tag Compose, compila l'immagine e verifica la versione contenuta. Solo dopo il successo, su `main`, crea la tag e la GitHub Release con note generate da GitHub, puntando al commit testato. Se la release esiste già, non viene sovrascritta. Per ritentare è possibile avviare manualmente il workflow sulla branch `main`.

## Configurazione

| Sezione | Funzione |
|---|---|
| monitor | Fonte regionale, intervallo minimo 1 minuto |
| alerts | Zone, soglia 1/2/3, rischi, oggi/domani, aggiornamenti, cessazione |
| publishing | Dry run, retry, percorso SQLite |
| connectors | Abilitazione, template, immagini 1-4, provider WhatsApp |

- Soglia zero non ammessa: il verde non genera un post. 
- Lista rischi vuota = tutti quelli presenti nelle zone selezionate. 
- Il parser controlla il numero, la revisione, le date, i livelli e le zone.

La sorgente individua il link BLMultiCfd e le quattro immagini via HTML, seleziona per alt Immagine 1-4, confronta i riferimenti in due letture della pagina. Se la pagina cambia, il file scade, manca una zona o la struttura non è riconosciuta, blocca la pubblicazione. Non dimostra che le immagini rappresentino il JSON: questa associazione va verificata in anteprima. Le immagini non sono ripubblicate nel repository.

## Template

Sono disponibili direttamente tutti i campi JSON, senza alias o riscritture:
```jinja2
?? CFD Regione Veneto del {{ dati_generali.data_compilazione | replace('/', '-') }}
?? {{ config.municipality.name }} fa parte della zona con codice {{ config.alerts.zones | join(', ') }}
?? {{ source.url }}
```
Utilizzare config per le configurazioni, `source.url/source.images` per le risorse ed `event.current_matches` per i rischi filtrati. Jinja2 segnala variabili mancanti. Per template diversi su aggiornamento o cessazione, aggiungere al connettore templates: {alert: templates/alert.txt, update: templates/update.txt, end: templates/end.txt}. 
In particolare, per la cessazione scegliere un testo esplicito, non riutilizzare implicitamente un messaggio di allerta: la funzione è disabilitata di default.

## Connettori

- [Facebook e Instagram](docs/meta.md)
- [WhatsApp Business e gateway WAHA](docs/whatsapp.md)
- Telegram: creare un bot con BotFather, aggiungerlo al gruppo/canale autorizzato, impostare TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID.

Tutti i token rimangono in .env (ignorato da Git). L'immagine locale non li incorpora.

## Stato e duplicati

SQLite registra osservazioni e singoli invii, senza server DB. Un nuovo bollettino rilevante genera un evento; una revisione dello stesso bollettino con identici dati locali non genera duplicati. Invii rifiutati esplicitamente possono essere ritentati; esiti incerti e invii interrotti sono marcati unknown per evitare duplicazioni. I gruppi WAHA ricevono le immagini come messaggi distinti, con testo nella prima immagine.

```bash
docker compose run --rm weather-alert-publisher --status
```

Se un invio è `unknown` controllare manualmente il canale. Arrestare il publisher prima di qualsiasi modifica amministrativa a SQLite. Riconciliare gli esiti prima di riattivare l'invio; non cancellare il database per forzare un retry.

## Test

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m unittest discover -s tests -v
```

GitHub Actions esegue test e build Docker senza credenziali social, senza chiamate social e senza pubblicazione dell'immagine. Su main pubblica una GitHub Release solo per una versione non ancora rilasciata. I test usano fixture sintetiche e mock. La verifica end-to-end live richiede account reali, token e condizioni di test controllate.
