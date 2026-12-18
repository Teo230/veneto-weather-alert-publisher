# Meta: Facebook e Instagram

## Facebook
1. Creare un'app su https://developers.facebook.com/ e configurare l'accesso alla propria pagina Facebook.
2. Con Graph API Explorer o il flusso di accesso Meta, ottenere le autorizzazioni pages_show_list, pages_read_engagement e pages_manage_posts; l'utente deve avere il compito CREATE_CONTENT sulla pagina.
3. Recuperare la pagina tramite GET /me/accounts e ottenere un **Page access token**, non un token app.
4. Impostare FACEBOOK_PAGE_ID e FACEBOOK_PAGE_ACCESS_TOKEN in .env.
5. Selezionare META_GRAPH_API_VERSION fra le versioni supportate dalla propria app. Non usare una versione indovinata.
6. Attivare facebook.enabled. L'API usa /photos per immagini singole, /photos con published=false e /feed per il post multi-immagine.

Documentazione: https://developers.facebook.com/docs/graph-api/reference/page/photos/

## Instagram
Il progetto usa Instagram API with Instagram Login, non Facebook Login. Configurare il prodotto Instagram nell'app Meta e collegare un account professionale. Ottenere un token con instagram_business_basic e instagram_business_content_publishing. Recuperare l'ID dell'account professionale tramite il flusso Instagram e valorizzare INSTAGRAM_ACCOUNT_ID e INSTAGRAM_ACCESS_TOKEN. Il token è distinto da quello Facebook.

L'API su graph.instagram.com crea media container, ne verifica lo stato e pubblica con media_publish. Per quattro immagini crea un carousel. Le immagini devono essere JPEG pubblicamente raggiungibili e rispettare i limiti Meta. Se il sito regionale serve PNG o altri formati, il publisher Instagram rifiuta l'invio; selezionare immagini compatibili o predisporre un hosting media autorizzato (non incluso in questa versione).

Documentazione: https://developers.facebook.com/docs/instagram-platform/

## Permessi e token
Ogni installatore usa la propria Meta App. Non inserire token nel repository. Review, verifica business, ruoli e accessi dipendono dall'app e dagli asset. Non assumere che un token di test sia permanente: controllare la scadenza, rinnovare/ruotare e aggiornare .env; riavviare il container. Nessun rinnovo automatico è implementato. Un system user può essere valutato per asset propri se l'app è idonea. Provare inizialmente con pagine/account di test. Non attivare pubblicazione automatica prima della verifica del post.

