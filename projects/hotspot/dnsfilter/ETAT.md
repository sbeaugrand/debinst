# dnsfilter : objectifs et état actuel

## Objectifs

- Filtrer le DNS des smartphones de la maison avec dnscrypt-proxy (`/etc/dnscrypt-proxy/blocked-names.txt`).
- Bloquer la télémétrie, la publicité, le pistage et le contournement du filtre (VPN, DoH, relais privés), ainsi que les contenus indésirables (adulte, streaming illégal, APK hors store, arnaques).
- Garder ce qui est nécessaire au fonctionnement normal : système Android/Samsung/iOS, ENT et outils scolaires, applis utilisées.
- Réduire chaque semaine la sortie de `make S=1w` (check.sh) aux seuls domaines encore à classer.

## Fonctionnement

| Fichier | Rôle |
|---|---|
| `/etc/dnscrypt-proxy/blocked-names.txt` | Seule liste appliquée. `domaine.tld` bloque aussi les sous-domaines, `*` est un joker. |
| `deny` | Généré par `make` depuis blocked-names.txt. Sert uniquement à check.sh. |
| `allow.in` → `allow` | Motifs grep (pas des domaines) des noms déjà vus et acceptés. Sert uniquement à masquer ces noms dans check.sh. |
| `deny-suggest.txt` | Propositions à copier dans blocked-names.txt. Sans ligne vide ni commentaire en fin de ligne : la règle `deny:` du Makefile ne les retire pas, et une ligne vide dans `grep -f` correspond à tout. |
| `allow-suggest.in` | Propositions à copier dans allow.in (commentaires ` # ...` acceptés en fin de ligne). |
| `check-1w.out` | Sortie de `make S=1w` : les noms ni dans allow ni dans deny, avec leur nombre de requêtes. |

Les deux listes peuvent se chevaucher sans problème. dnscrypt-proxy n'utilise que la liste de blocage (pas de `allowed_names`), donc un nom présent dans les deux reste bloqué. Ce chevauchement est même voulu quand on autorise un domaine mais qu'on bloque un de ses sous-domaines (par exemple `static.microsoft` autorisé et `otelrules.svc.static.microsoft` bloqué).

Le seul effet du chevauchement concerne le rapport : un motif large dans allow.in (`facebook.com`, `weward`, `mozilla.org`…) masque aussi les nouveaux sous-domaines de ce domaine, y compris un futur traceur. On accepte ce compromis pour les domaines de confiance, mais pas pour les autres. Ainsi, le 2026-11-08, `yandex.` (qui recouvrait mc.yandex, appmetrica et startup.mobile.yandex) a été remplacé par les seuls noms de la recherche (`yandex.ru`, `yandex.com`, `ya.ru`, `familysearch.yandex`, `yastatic.net`, `avatars.mds.yandex.net`).

Chevauchements restants (motif d'allow.in → nombre d'entrées bloquées qu'il recouvre) : `fbcdn.net` 5, `vinted` 3, `cloudflare.com` 3, `scdn.co` 2, `clients6.google.com` 2, puis une quinzaine de motifs qui en recouvrent un seul. Prochain candidat à réduire : `cloudflare.com`. Le 2026-12-06, `scdn.co` a été ancré (`.scdn.co.$`) : il correspondait aussi à `sascdn.com`, une régie publicitaire.

## Décisions prises

- **Autorisés** : Facebook/Messenger (graph, mqtt, z-m-gateway, fbsbx, fbcdn, Meta AI) et WeWard (weward.*, cdn-weward.app, verisoul.ai, revenuecat, expo.dev, wonderpush, mapbox, Google Fit). Restent bloqués : `facebook.net` (pixel et SDK sur les sites), `an.facebook.com` (régie Audience Network), les sondes réseau netseer/traffic-nts et `events.mapbox.com`.
- **Bloqués** : Snapchat (`*snapchat*` et maintenant `sc-cdn.net`, `sc-static.net`, `snap.com`, `snapkit.com`, `bitmoji.com`…).
- **Sondages rémunérés et offerwalls** (Prime Opinion/Insights, CloudResearch, Cint, Lucid, ayet, besitos, Mistplay…) : bloqués. Ils viennent probablement des fonctions « gagner plus » de WeWard. Le podomètre de WeWard devrait continuer à fonctionner (à vérifier). Pour réactiver ces fonctions, retirer la section correspondante de deny-suggest.txt.
- **CapCut** est autorisé, donc les CDN ByteDance (ibyteimg, byteoversea, tiktokcdn…) le sont aussi.
- **TikTok** est autorisé sur le PC et bloqué sur les téléphones par nft, pas par le DNS. Il ne figure donc pas dans blocked-names.txt, et `tiktok.com` et `tiktokv.com` sont dans allow.in.
- **Epic Games / Fortnite** : autorisé (`epicgames.com`, `epicgames.dev`, `unrealengine.com`). Sa télémétrie (tracking, datarouter, faro-receiver) reste bloquée.
- **SDK d'applis non identifiés** (everestop, mossturbo, rqmob, zipoapps, vgamepop, snapplay) : bloqués le 2026-11-08 après deux semaines de présence. Le 2026-11-22, même règle pour `binfenxie.com`, `ankhx.com`, `dailyinnovation.biz` et `storage.yandexcloud.net` (troisième semaine). Si une appli ou un jeu ne marche plus, regarder d'abord de ce côté.
- **Stores d'APK hors Play Store** (Aptoide, APKMirror, Aurora Store, F-Droid) : bloqués. Aptoide a servi à installer Fortnite.
- **Huya** (`cdnws.api.huya.com`) et **`dcg.microsoft.com`** : bloqués le 2026-11-08 sans en connaître le rôle. Il faut vérifier que rien ne casse (une appli sur les téléphones pour Huya, Windows ou Office sur le PC pour Microsoft).
- **Ezoic** (`ezoic.net`, `ezojs.com`, `ezodn.com`, vidéo `open.video`, `bidsystem.ai`) : bloqué le 2026-11-15. C'était le premier poste de la semaine (environ 400 requêtes). Son bandeau cookies `gatekeeperconsent.com` reste autorisé, comme les autres bandeaux.
- **Qihoo 360** (`360.cn`, `360safe.com`) : bloqué le 2026-11-15. Ces requêtes viennent d'un antivirus ou nettoyeur chinois, souvent porteur de pub. Il faut chercher sur quel appareil il est installé.
- **HubSpot** : les formulaires (`hsforms.com`) et le bandeau (`hs-banner.com`) sont autorisés, le suivi (`hs-scripts.com`, `hs-analytics.net`, `hscollectedforms.net`) est bloqué.
- **Samsung** : `api.mop.apps.samsung.com` et `stc.samsungdis.com` sont bloqués le 2026-11-15 sans en connaître le rôle, après deux semaines de présence (même règle que pour les SDK inconnus). Si une appli Samsung ne marche plus (Galaxy Store, Samsung Members, thèmes), regarder d'abord de ce côté. `1.ssiloc.com` (localisation probable) et `dvs.samsungmobile.com` sont autorisés.
- **Telegram** : autorisé le 2026-11-15 (`telegram.org`, `telegram.me`, `t.me`).
- **CloudFront** : les distributions anonymes (`d` suivi de 12 ou 13 caractères, puis `.cloudfront.net`) sont masquées dans le rapport par un motif ancré d'allow.in, parce qu'on ne peut pas les classer par le nom. Elles n'ont jamais été bloquées. En contrepartie, un traceur hébergé sur CloudFront n'apparaît plus. Les noms personnalisés en `*.cloudfront.net`, s'il y en a, restent visibles.
- **Paiement et protection des applis bancaires** (SumUp, Worldline Sips, Klarna, Zimperium) : autorisés. `6f74656c.sumup.com` est bloqué : `6f74656c` est « otel » en hexadécimal, c'est-à-dire la télémétrie OpenTelemetry.
- **Bandeaux cookies** (Didomi, Cookiebot, Usercentrics, OneTrust, Axeptio, Pandectes, Sourcepoint…) : autorisés, car les bloquer casse souvent l'affichage des sites et de certaines applis. Les gestionnaires de balises (TagCommander, Adobe DTM, Tealium `tiqcdn.com`, puis le GTM côté serveur Stape et les sous-domaines du type `load.`, `ggl.`, `analytik.` sur les boutiques) et LiveRamp (privacymanager.io) sont bloqués.
- **École** : Kahoot, Jamf School (`jamfcloud.com`, MDM des iPad) et Okta (SSO) sont autorisés le 2026-11-22.
- **Opérateurs** : `orange.fr` et son CDN `woopic.com` sont autorisés (portail, mail, jeux), sauf `datalayer.orange.fr` et `pdata.orange.fr` (bloqués, donc recouverts par le motif). Utiq (`utiq.com`, `utiqcontent.com`), l'identifiant publicitaire fourni par les opérateurs, est bloqué. Free (`mno.link`, messagerie vocale `vvm.proxad.net`) est autorisé.
- **Anti-adblock à noms aléatoires** : des domaines de la forme `mot.adjectifnom.tld` (`hose.boldpasta.me`, `chow.trailwind.pro`, `meal.gracefulbucket.com`…) sont bloqués le 2026-11-22. Ils changent souvent : il en reviendra de nouveaux chaque semaine.
- **`shopify.jsdeliver.cloud`** : imite `jsdelivr` (CDN légitime) sur une boutique Shopify. Bloqué comme probable script malveillant (vol de carte bancaire ou redirection).
- **Microsoft** : les sondes réseau (`footprintdns.com`, `fp.msedge.net`) sont bloquées, comme celles de Facebook. Les autres noms `msedge.net` (`s-ring`, `t-ring`, `tunicast`) restent autorisés car Office et Teams s'en servent.
- **Feature flags** : on ne bloque que la télémétrie (`events.launchdarkly.com`, `statsigapi.net`, cohérent avec `featureassets.org`). `app` et `clientstream.launchdarkly.com` restent autorisés pour ne pas casser les applis.
- **Liens de suivi** : `app.link` et `bnc.lt` (Branch, `branch.io` était déjà bloqué) et `mj.am` (Mailjet, comme `awstrack.me`) sont bloqués le 2026-11-22. Conséquence : les liens de certains e-mails ou SMS ne s'ouvrent plus. Si c'est trop gênant, retirer ces lignes.
- **TimeLimit** (`api.parental-controls.com`, contrôle parental timelimit.io) : autorisé le 2026-11-22. Le bloquer empêcherait l'appli de synchroniser ses règles.
- **Anti-fraude des paiements** (iovation `iesnare.com`, Sift) : autorisés, comme Zimperium.
- **Services Google inconnus** (`voilatile-pa`, `voledevice-pa`, `ulp1p-pa`) : bloqués le 2026-12-06, troisième relevé. Si un service Google ou Android se met à mal fonctionner, regarder d'abord de ce côté.
- **Sites de jeux en navigateur** (Geometry Dash non officiels, fortnite.gg, lolygames…) : autorisés le 2026-12-06, comme Poki. Leurs régies (`wgplayer.com`, Playwire/Intergient, Vidazoo, Qortex, Venatus `fusion-platform.com`, Raptive `rapt-c-*`) sont bloquées. Si un jeu ne se charge plus, `wgplayer.com` est le premier suspect (il sert peut-être aussi de lanceur).
- **Télémétrie et sondages d'applis** : Segment, Iterable (comme Braze), Screeb et Survicate (comme Hotjar), Matomo Cloud (`matomo.cloud`, vu chez IDFM), `adjust.world` et `uaas.yandex.ru` (expériences A/B de Yandex, 26 requêtes) bloqués le 2026-12-06. `data.amazon.*` est bloqué avec `unagi` et `fls` puisqu'il apparaît maintenant avec eux sur amazon.de. Les liens de suivi Iterable dans les e-mails ne s'ouvriront plus.
- **`tirokdo.com`** (jeux-concours qui collectent des données personnelles pour le marketing) et **`content-loader.com`** (44 requêtes, rôle inconnu, probablement un chargeur de pub sur les sites de jeux) : bloqués le 2026-12-06.
- **IDFM** : `iledefrance-mobilites.fr` et Wizway (passe Navigo sur le téléphone) autorisés le 2026-12-06.
- **Musique et vidéo** : Deezer (`deezer.com`, `dzcdn.net`) et Dailymotion (`dailymotion.com`, `dmcdn.net`, ses régies `dmads` et `dmxleo` restent bloquées) autorisés le 2026-12-06.
- **Noms techniques AWS** (`execute-api`, `lambda-url…on.aws`, `awsglobalaccelerator`) : masqués dans le rapport par des motifs ancrés, comme CloudFront. Le 2026-12-13, `cognito-identity.*.amazonaws.com` (authentification des applis, vu avec Swile) s'y ajoute.
- **Lecteurs vidéo Brightcove et Bunny** : autorisés le 2026-12-13. Leur télémétrie est bloquée : `metrics.brightcove.com`, `metrics-bunny.net`, `rum-metrics.bunny.net` et les sondes de latence `edgezone-*.bunnyinfra.net` (une centaine de noms, une par région), comme les sondes de Facebook et de Microsoft.
- **Mesure d'audience et régies** : StatCounter, Cxense (Piano), la régie vidéo Viralize, l'identifiant `anonymous.qub.ca` de Québecor, le rapport de plantage Bugsnag de l'Amazon Appstore, ainsi que Flipp et ShopFully (prospectus numériques, probablement servis par Samsung News) : bloqués le 2026-12-13.
- **NTP** : `time-a.nist.gov`, `clock.via.net` et `hshh.org` (t1 à t3) autorisés le 2026-12-13, 8 requêtes chacun. Ils viennent probablement d'un client NTP du réseau (horloge rc-switch ou ntpd-test.py).
- **Swile** (titres-restaurant : `swile.co`, son support Zendesk `lunchr` et le chat `ada.support`), **Family Link** (`kidsmanagement-pa`), **Samsung Knox Matrix** et **VTech** (`vtechda.com`, appareils pour enfants) : autorisés le 2026-12-13.
- **`fo.iemiq.com`** et **`connect.museagent.com`** : bloqués le 2026-12-13, deuxième relevé (règle notée le 2026-12-06). Même chose pour `www.infinitevisibility7.com`, d'allure douteuse.
- **DNS chiffré** : `one.one.one.one` et `dns.google` (noms à saisir dans le « DNS privé » d'Android, en DoT ou DoH) sont bloqués le 2026-12-20, comme `cloudflare-dns.com`. `one.one.one.one` a été interrogé 2 fois : un appareil a peut-être essayé de configurer un DNS privé.
- **Streaming illégal probable** : `sharecloudy.com`, `dotrab.com`, `fradov.com`, `fratov.com` et `liborv.com` (36 requêtes) bloqués le 2026-12-20. Ce sont des domaines tournants d'un même lecteur (le numéro 265724 revient dans `dot265724.dotrab.com` et `fra265724.fradov.com`). `image.tmdb.org` (affiches de films, 14 requêtes), qui les accompagne, reste autorisé, car il est aussi utilisé par des applis légales.
- **Télémétrie** : CloudWatch RUM (`client.rum.*.amazonaws.com`), `app-performance.music.amazon.dev` (Amazon Music), `wsmetrics.batch.com` (les notifications push `ws.batch.com` restent autorisées), `emitter.kilometrix.de` et `feedbackws.icloud.com` (comme `metrics.icloud.com`) sont bloqués le 2026-12-20. La régie de Webedia `getjad.io` l'est aussi, alors qu'AlloCiné reste autorisé.
- **Autorisés le 2026-12-20** : Amazon Music, AlloCiné, JW Player (`jwpltx.com` reste bloqué), Stripe, Intersport, Pandora, Imgur, `lecratere.net`, iAdvize (chat client), Queue-it (file d'attente des boutiques), `pin.it` (Pinterest), `tiktokcdn-eu.com` (CapCut), `icanhazip.com` (comme `checkip.amazonaws.com`) et quelques noms Apple en `.v.aaplimg.com`.
- **Sites de streaming illégal** : `*anime-sama*`, `*papadustream*`, `*vidmoly*` et leurs lecteurs sont bloqués le 2026-12-27. Les relais `vmptp.online`, `vmpx.online`, `vmeas.cloud`, `vmbox.space` et `imgvm.com` le sont aussi : rattachés à Vidmoly d'après leur nom seulement, aucune liste publique ne les mentionne. ADN (`animationdigitalnetwork`), légal, est autorisé.
- **Régies pop-under** : elles accompagnent probablement ces sites. `preroll.hostave3.net` fait à lui seul 160 requêtes sur 772. `*onclck*` couvre toute une famille de domaines. `chaturbate.com` (14 requêtes) est bloqué ; il a pu être ouvert par une pop-under, le relevé ne permet pas de le savoir.
- **Affiliation et liens de suivi** : Awin (`awin1.com`), Impact (`pxf.io`), `onelink.shein.com` et `t6.info.cooperative-u.fr` bloqués le 2026-12-27. Conséquence : certains liens de bons plans et des e-mails Système U ne s'ouvrent plus. `m.shein.com` est autorisé, comme Temu.
- **Gemini** : autorisé le 2026-12-27, comme ChatGPT. Plex aussi.
- **Vérification par listes publiques** : depuis le 2026-12-27, les noms inconnus sont comparés à EasyList, StevenBlack, ShadowWhisperer et HaGeZi (ultimate, popupads, tif, anti.piracy, nsfw), téléchargées en entier depuis `cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/wildcard/<liste>-onlydomains.txt` pour HaGeZi. C'est un indice, pas une règle : elles contiennent aussi `ipify.org`, `onetrust.com` ou ADN, autorisés ici.

## Historique

| Date | Requêtes non classées en entrée | Après les suggestions | Notes |
|---|---|---|---|
| 2026-10-25 | ~15 500 | ~4 100 (74 % classées) | Première passe : listes de base. |
| 2026-11-01 | 4 912 (729 noms) | 478 (97 noms, 90 % classées) | Facebook et WeWard autorisés, Snapchat bloqué, sondages bloqués. |
| 2026-11-08 | 1 064 (341 noms) | 233 (79 noms, 78 % classées) | Stores d'APK bloqués, Epic Games autorisé, Huya, dcg.microsoft et SDK inconnus bloqués, `yandex.` réduit. |
| 2026-11-15 | 1 468 (344 noms) | 83 (37 noms, 94 % classées) | Ezoic, Qihoo 360, Hotjar, ShareThis, Outbrain (images) bloqués. Telegram, les distributions CloudFront anonymes, beaucoup de sites marchands et de sites sur l'audition autorisés. |
| 2026-11-22 | 430 (184 noms) | 26 (17 noms, 94 % classées, simulé) | Tealium et GTM côté serveur, Utiq, Smartlook, sondes Microsoft, anti-adblock à noms aléatoires, Branch/Mailjet, faux jsdelivr bloqués. École (Kahoot, Jamf, Okta), Orange, Free et boutiques autorisés. |
| 2026-12-06 | 580 (189 noms) sur deux semaines | 31 (15 noms, 95 % classées, simulé) | Tirokdo, `content-loader.com`, régies des sites de jeux, synchronisation d'identifiants, Segment, Iterable, Screeb, Survicate, Matomo Cloud, Yandex UaaS et les trois services Google inconnus bloqués. Deezer, Dailymotion, IDFM, sites de jeux, applis Shopify autorisés. |
| 2026-12-13 | 778 (198 noms), dont environ 250 pour les sondes `edgezone-*.bunnyinfra.net` | 54 (2 noms, 93 % classées, simulé) | StatCounter, Cxense, Viralize, télémétrie Brightcove et Bunny, Flipp, ShopFully, Bugsnag (Amazon Appstore), iemiq et museagent bloqués. Swile, NTP, Family Link, VTech, Brightcove, Bunny Stream, Fandom et sites One Piece autorisés. |
| 2026-12-20 | 133 (44 noms) | 0 (100 % classées, simulé) | Semaine calme. DNS chiffré (`one.one.one.one`, `dns.google`), lecteur de streaming illégal à domaines tournants, `getjad.io`, CloudWatch RUM, Kilometrix et télémétrie d'Amazon Music, Batch et iCloud bloqués. Amazon Music, AlloCiné, JW Player, Stripe, Intersport et Imgur autorisés. |
| 2026-12-27 | 772 (190 noms) | 27 (12 noms, 97 % classées, simulé) | Streaming illégal (Anime-Sama, Papadustream, Vidmoly), une quarantaine de régies pop-under et de domaines jetables, ToggleVPN, Chaturbate, Omnisend, Awin et Impact bloqués. ADN, Plex, Gemini, Shein, sites et boutiques manga autorisés. |

## À décider ou à identifier

Restants du relevé du 2026-12-27 (simulation avec les suggestions appliquées) :

- **À décider** : `x.com` (4 requêtes, réseau social qui héberge aussi du contenu adulte) ; `gw2ru.com` et `mf.b37mrtl.ru` (Gateway to Russia, édité par TV-Novosti, la maison mère de RT) ; `brave.com` (`laptop-updates` et `referrals` indiquent que le navigateur Brave est probablement installé ou vient de l'être : chercher l'appareil).
- **À identifier** : `burp` (nom local de l'outil Burp Suite, ou sonde d'un site qui cherche à le détecter), `img-place.com`, `i.pinimgproxy.com` (imite `pinimg.com` de Pinterest ?), `main-p.agmcdn.com`, `api-production.8-lives-cat.io`. À bloquer s'ils reviennent.

Toujours ouverts depuis les relevés précédents (absents de celui-ci) : `www.google.cn` (déjà redirigé vers le safe search, sert de test de connectivité aux applis chinoises et aux clients proxy ou VPN : chercher l'appareil), `prod-ugap.ready2tap.eu` (titres de transport ?), `s-install.avcdn.net` (installeur Avast ou AVG, chercher l'appareil), `hostels.assd.com`, `cdn.506.io`, `drrv.co`.

Fermés le 2026-12-27 : `polarbyte.com`, `flower-byte.com`, `thecatmachine.com`, `consentag.eu` et `api.sve.cc`, présents dans des listes publiques, sont bloqués, ainsi que `mczbf.com`, `qovani.com`, `tblcontent.com` et `pdscrb.com`, vus une fois auparavant, et `listdl.com`, revenu cette semaine.

## Pistes hors de ce répertoire

- Dans `cloaking-rules.txt`, seul `yandex.ru` est redirigé vers le safe search. `yandex.com` (7 requêtes) ne l'est pas : ajouter `yandex.com familysearch.yandex.com`.
- `www.qwant.com` et `fr.search.yahoo.com` ne permettent pas d'imposer le safe search par DNS. Il reste à les tolérer ou à les bloquer.

## Procédure pour la prochaine fois

1. Copier dans blocked-names.txt les sections de deny-suggest.txt qui ne s'y trouvent pas encore. Toutes les sections jusqu'à « Ajouts du 2026-12-20 » incluse y sont déjà (vérifié le 2026-12-27). Reste à copier « Ajouts du 2026-12-27 ». Pour le vérifier : `grep -v '^#' deny-suggest.txt | grep -vxF -f /etc/dnscrypt-proxy/blocked-names.txt`.
2. Copier allow-suggest.in à la fin d'allow.in (depuis le 2026-12-06, Claude modifie directement allow.in et il n'y a plus d'allow-suggest.in).
3. Redémarrer dnscrypt-proxy, attendre une semaine, puis lancer `make S=1w > check-1w.out`.
4. Demander à Claude d'affiner à partir de ce fichier, de `check-1w.out`.
5. Mettre à jour le tableau « Historique » et la liste « À décider ».
