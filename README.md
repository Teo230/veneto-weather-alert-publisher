# Veneto Weather Alert Publisher

Automazione self-hosted per condividere i bollettini di allerta del Centro Funzionale Decentrato (CFD) del Veneto su Facebook, Instagram, WhatsApp e Telegram. Tutti i connettori sono opzionali e disabilitati per impostazione predefinita. Il container viene compilato localmente: nessuna immagine applicativa precompilata � pubblicata.

**Progetto indipendente, non ufficiale.** Non sostituisce le comunicazioni istituzionali o i canali operativi di emergenza. La fonte resta la [Regione del Veneto](https://www.regione.veneto.it/web/protezione-civile). Verificare anche le condizioni di riutilizzo delle immagini regionali prima della pubblicazione.

## Installazione

Richiede Docker Engine e Docker Compose v2.

```bash
git clone https://github.com/Teo230/veneto-weather-alert-publisher.git
cd veneto-weather-alert-publisher
cp config.example.yaml config.yaml
cp .env.example .env
```

1. Inserire in config.yaml il Comune e le zone ufficiali, verificandole presso il CFD. La lista � vuota intenzionalmente: nessuna zona viene presunta.
2. Attivare i connettori desiderati e completare esclusivamente le relative credenziali in .env.
3. Personalizzare i file TXT in templates/ (montati in sola lettura).
4. Verificare l'anteprima:

```bash
docker compose build
docker compose run --rm weather-alert-publisher --preview
```

La modalit� preview mostra tutti i template, anche quelli dei connettori disabilitati, senza invocare API social o modificare SQLite. La modalit� dry_run, invece, mantiene il monitor attivo e mostra solo i connettori abilitati quando esiste un'allerta rilevante.

Dopo aver verificato origine, zona, immagini e contenuto, impostare publishing.dry_run a false e:

```bash
docker compose up -d --build
docker compose logs -f weather-alert-publisher
```

Non esporre porte per il publisher. Per conservare SQLite usare il volume Docker publisher-data; non eseguire contemporaneamente due publisher sullo stesso volume.

## Configurazione

| Sezione | Funzione |
|---|---|
| monitor | Fonte regionale, intervallo minimo 1 minuto |
| alerts | Zone, soglia 1/2/3, rischi, oggi/domani, aggiornamenti, cessazione |
| publishing | Dry run, retry, percorso SQLite |
| connectors | Abilitazione, template, immagini 1-4, provider WhatsApp |

Soglia zero non ammessa: il verde non genera un post. Lista rischi vuota = tutti quelli presenti nelle zone selezionate. Il parser controlla il numero, la revisione, le date, i livelli e le zone. Il campione reale del 18/12/2026 contiene solo livelli 0 e 1; la mappatura 2/3 � prevista ma deve essere confermata con bollettini reali prima di un utilizzo operativo.

La sorgente individua il link BLMultiCfd e le quattro immagini via HTML, seleziona per alt Immagine 1-4, confronta i riferimenti in due letture della pagina. Se la pagina cambia, il file scade, manca una zona o la struttura non � riconosciuta, blocca la pubblicazione. Non dimostra che le immagini rappresentino il JSON: questa associazione va verificata in anteprima. Le immagini non sono ripubblicate nel repository.

## Template

Sono disponibili direttamente tutti i campi JSON, senza alias o riscritture:
```jinja2
?? CFD Regione Veneto del {{ dati_generali.data_compilazione | replace('/', '-') }}
?? {{ config.municipality.name }} fa parte della zona con codice {{ config.alerts.zones | join(', ') }}
?? {{ source.url }}
```
Utilizzare config per le configurazioni, source.url/source.images per le risorse ed event.current_matches per i rischi filtrati. Jinja2 segnala variabili mancanti. Per template diversi su aggiornamento o cessazione, aggiungere al connettore templates: {alert: templates/alert.txt, update: templates/update.txt, end: templates/end.txt}. In particolare, per la cessazione scegliere un testo esplicito, non riutilizzare implicitamente un messaggio di allerta: la funzione � disabilitata di default.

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

Se un invio � unknown controllare manualmente il canale. Arrestare il publisher prima di qualsiasi modifica amministrativa a SQLite. Riconciliare gli esiti prima di riattivare l'invio; non cancellare il database per forzare un retry.

## Test

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m unittest discover -s tests -v
```

GitHub Actions esegue test e build Docker senza credenziali, senza chiamate social e senza pubblicazione dell'immagine. I test usano fixture sintetiche e mock. La verifica end-to-end live richiede account reali, token e condizioni di test controllate.

## English summary

Self-hosted regional weather alert notifier for Veneto. Build the container locally with Docker Compose; copy the example config and environment files, select official zones and enable only required connectors. Uses the official JSON and original regional image URLs, customizable Jinja2 templates and per-destination SQLite delivery state. All connectors and actual publishing are disabled initially. See the Italian setup instructions above. Not an official emergency-warning system. The optional WAHA integration is unofficial and has account-restriction risks.

