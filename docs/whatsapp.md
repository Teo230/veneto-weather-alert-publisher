# WhatsApp

## Gruppo già presente (WAHA, opzionale, non ufficiale)
Le API WhatsApp Business ufficiali non possono pubblicare in un normale gruppo creato nell'app. WAHA collega il telefono come dispositivo e offre una HTTP API. 

> E' un'integrazione non ufficiale: possibili incompatibilità, cambi di protocollo o restrizioni dell'account. Non utilizzarla come unico canale operativo di emergenza.

1. Impostare WAHA_API_KEY (casuale e forte), WAHA_DASHBOARD_PASSWORD e, se necessario, WAHA_IMAGE in .env.
2. Avviare il gateway opzionale:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.whatsapp.yml up -d --build
   ```
3. Accedere localmente a http://127.0.0.1:3000/dashboard (se server remoto usare un tunnel SSH, non esporre la porta su Internet). Creare la sessione default e scansionare il QR dal telefono dedicato.
4. Consultare GET /api/default/groups tramite Swagger con autenticazione. Copiare l'identificativo esatto del gruppo (termina in @g.us) in WAHA_CHAT_ID. Non pubblicare dati dei membri.
5. Configurare WAHA_API_URL=http://waha:3000, WAHA_SESSION=default, e whatsapp.enabled=true, provider=waha; verificare in preview.

Il gateway usa /api/sendImage, una richiesta per immagine; la didascalia è allegata alla prima. La sessione resta nel volume waha-sessions, da proteggere come una credenziale. Dopo un cambio di versione verificare di nuovo il comportamento del gateway e scegliere un tag funzionante con WAHA_IMAGE.

Documentazione: https://waha.devlike.pro/docs/how-to/send-messages/ e https://waha.devlike.pro/whatsapp-groups/

## Cloud API ufficiale (solo invio individuale)
Configurare WhatsApp Business Platform in Meta. Impostare WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_ACCESS_TOKEN, WHATSAPP_RECIPIENT, WHATSAPP_TEMPLATE_NAME, WHATSAPP_TEMPLATE_LANGUAGE. Il destinatario deve aver autorizzato i messaggi e il template deve essere approvato da Meta con header immagine e un parametro testuale nel corpo. Il testo completo arbitrario/multilinea potrebbe non essere ammesso come parametro: creare un template conforme e adattare il TXT locale.

Selezionare whatsapp.provider=cloud e esattamente un indice in image_indices. Questo non è un metodo per inviare ai gruppi dell'app WhatsApp. Le API Cloud hanno condizioni e costi propri.

