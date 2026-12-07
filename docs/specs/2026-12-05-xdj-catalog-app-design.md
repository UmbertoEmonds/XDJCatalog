# XDJ Catalogue — application Mac + page mobile

*Conception — 5 décembre 2026*

## Intention

Le XDJ-R1 n'a qu'un écran d'une ligne, et l'app remotebox qui servait d'écran de navigation sur tablette
n'est plus installable. Le DJ (ingénieur en informatique, propriétaire de la platine) veut voir sur son
téléphone la liste complète de ce qu'il peut jouer — clés USB rekordbox, CD gravés, CD chinés — avec,
pour chaque morceau, **le repère que l'écran du XDJ affiche** (position dans la playlist pour l'USB,
numéro de piste pour un CD), plus BPM et tonalité pour préparer le mix.

Il veut un outil Mac qu'il **lance simplement** : il branche une clé ou insère un CD, l'outil fait tout le
travail, et la page sur le téléphone se met à jour toute seule. La page doit marcher **chez lui et en
soirée**, y compris sans réseau, sur son **iPhone** et sur un **vieil Android** éventuel.

## Ce qui existe déjà (dans `~/xdj-catalog/`)

- `rb_catalog.py` — lecteur maison de `PIONEER/rekordbox/export.pdb` (format DeviceSQL, sans dépendance).
  Vérifié sur la clé « UMBERTO » : positions identiques à l'écran du XDJ (n°1 Milky, n°10 AESTHETICS,
  n°19 Atm Jam), BPM/tonalité/durée corrects.
- `template.html` — page catalogue (recherche, filtres BPM, tri, onglets playlists, mode « Compatibles »,
  tonalité Camelot + notation classique, couleurs Camelot). Vérifiée à 390 px de large.
- `analyze_compare.py` — analyse Essentia vs rekordbox. Résultats mesurés sur 151 morceaux :
  - BPM : ≤ 0,1 BPM de rekordbox dans 76 % des cas au mieux (régression sur les temps + arrondi),
    ≤ 0,5 dans 92 %. Percival ne se trompe jamais d'octave (99 % ≤ 0,5) mais est imprécis.
  - Tonalité : profil `bgate` 67,5 % identique, 85 % compatible pour mixer. Quand `edma` et `bgate`
    sont d'accord (85 % des morceaux), 72 % d'identité ; en désaccord, 27 %.
- pyrekordbox 0.4.4 lit la base rekordbox 6.8 locale (`master.db`, 362 morceaux) — vérifié.
- Environnement : macOS arm64, Python 3.10, Homebrew, ffmpeg, Essentia (pip) installés.

## Objectifs

1. **Clé USB rekordbox** branchée → catalogue de la clé mis à jour (positions XDJ, BPM, tonalité rekordbox).
2. **CD audio** inséré dans le lecteur ASUS externe → identifié, numéroté (CD-001…), rippé, analysé,
   ajouté au catalogue.
3. **CD de données** (MP3/WAV/AIFF) → listé à partir des fichiers et de leurs tags.
4. **Rekordbox fait foi** pour BPM et tonalité dès qu'il connaît le morceau ; Essentia ne fournit
   qu'une valeur provisoire, signalée comme telle.
5. **Page mobile** publiée en HTTPS, installable sur l'écran d'accueil, utilisable hors ligne,
   mise à jour automatiquement quand le réseau est là. iPhone (Safari) et Android 7+ (Chrome).
6. **Zéro manipulation** en usage courant : lancer l'app, brancher, insérer.

## Non-objectifs

- Communiquer avec le XDJ-R1 (pas de wifi, pas de MIDI, pas d'affichage du morceau en cours).
- Décoder le protocole remotebox.
- Lire de la musique, gérer une bibliothèque, remplacer rekordbox.
- Imprimer des étiquettes de CD.

## Anti-objectifs (échec même si « ça marche »)

- **Écrire dans la base rekordbox** (`master.db`) ou modifier la collection : lecture seule, toujours.
- **Afficher un repère faux** : une position ou un numéro de piste qui ne correspond pas à ce que montre
  le XDJ rend l'outil pire qu'inutile. En cas de doute, l'afficher comme douteux plutôt que de deviner.
- **Présenter une estimation comme une mesure** : un BPM Essentia ne doit jamais ressembler à un BPM rekordbox.
- Perdre un rip ou une saisie manuelle lors d'une nouvelle analyse.

## Approches envisagées (hébergement de la page)

| | A. Hébergeur HTTPS synchronisé (**retenu**) | B. HTTPS local servi par le Mac |
|---|---|---|
| Hors ligne en soirée | oui (cache) | oui (cache) |
| Mises à jour | partout où il y a du réseau | seulement chez soi, Mac allumé |
| Installation | compte gratuit une fois | certificat maison à approuver sur chaque appareil |
| Vie privée | liste de morceaux chez l'hébergeur | rien ne sort de chez soi |

Écartés : fichier HTML envoyé par AirDrop/iCloud (l'aperçu iOS n'exécute pas le JavaScript) ;
HTTP simple sur le wifi (pas de cache hors ligne possible sans HTTPS).
**Choix du DJ : A.**

## Conception

### Vue d'ensemble

```
             ┌──────────── App Mac (Python, fenêtre native) ────────────┐
Clé USB ───► │ détection /Volumes ─► lecteur export.pdb ─┐               │
CD audio ──► │ détection ─► DiscID/MusicBrainz, CD-TEXT ─┼─► catalog.json ├─► génération site ─► Netlify (HTTPS)
CD données ► │ détection ─► tags fichiers ───────────────┤      ▲        │                        │
             │ rip AIFF ─► Essentia (provisoire)          │      │        │                        ▼
             │ master.db rekordbox (lecture seule) ───────┘──────┘        │              iPhone / Android
             └───────────────────────────────────────────────────────────┘              (PWA hors ligne)
```

### Application Mac *(choix de l'auteur)*

- **Python + pywebview** : fenêtre native macOS (WKWebView) dont l'interface est en HTML/CSS, le moteur en
  Python. Réutilise le code existant ; pas de Xcode. Lancée depuis un `.app` (bundle minimal créé par un
  script d'installation) pour un double-clic depuis le Dock.
- Les dépendances vivent dans un environnement virtuel propre à l'app (`~/xdj-catalog/.venv`).
- **Détection** : scrutation de `/Volumes` toutes les 2 s (simple et robuste ; DiskArbitration non nécessaire).
  - clé USB = volume contenant `PIONEER/rekordbox/export.pdb` ;
  - CD audio = volume contenant `.TOC.plist` (montage « Audio CD » de macOS) ;
  - CD de données = volume optique (via `diskutil info`) contenant des fichiers audio.
- Les traitements longs (rip, analyse) tournent en arrière-plan avec une file d'attente ; la fenêtre reste réactive.

Esquisse de la fenêtre :

```
┌ XDJ Catalogue ────────────────────────────────────────────────┐
│ ● Clé UMBERTO       151 morceaux · 1 playlist   ✓ à jour      │
│ ● CD-043  Daft Punk – Homework (1997)   rip 7/16 ▓▓▓▓░░░      │
│                                                               │
│ Catalogue : 2 clés · 42 CD · 1 873 morceaux                   │
│ Page : https://xdj-xxxxxx.netlify.app   ✓ publiée à 23:41     │
│                                                               │
│ [ CD ]  CD-043 Homework ✎    CD-042 Discovery ✎   …          │
│ Rekordbox : 12 morceaux rippés pas encore analysés            │
│   → glisser ~/Music/XDJ-CD dans rekordbox   [Ouvrir le dossier]│
│                                         [Publier maintenant]  │
└───────────────────────────────────────────────────────────────┘
```

### Clés USB

- Lecture de `export.pdb` avec `rb_catalog.py` (existant).
- Une clé est identifiée par l'**UUID du volume** (`diskutil info`), et affichée sous son nom de volume.
  Une nouvelle lecture de la même clé remplace intégralement son contenu précédent ; une clé renommée
  garde son identité (le nom affiché est mis à jour). Deux clés portant le même nom restent distinctes.
  Les clés déjà vues restent consultables (marquées avec la date de dernière lecture) et peuvent être
  retirées du catalogue depuis l'app. *(choix de l'auteur)*
- **Morceaux hors playlist** : présents sur la clé mais dans aucune playlist, ils apparaissent dans une
  section « Hors playlist », **sans numéro** (le repère XDJ dans les menus Titre/Artiste n'est pas
  maîtrisé), avec l'indication « menu ARTIST › <artiste> » ou « menu TRACK ». *(choix de l'auteur)*
- Avertissement si une playlist dépasse 99 morceaux (l'écran n'affiche que 2 chiffres — comportement
  au-delà de 99 **à vérifier sur la platine**).
- BPM/tonalité : ceux de la clé (rekordbox) ; jamais d'analyse Essentia pour une clé.

### CD audio

1. **Sommaire** : lu dans `.TOC.plist` ; calcul du **DiscID MusicBrainz**.
2. **Identification**, dans l'ordre :
   - MusicBrainz (API web, User-Agent identifiant l'app) → artiste, album, année, label, titres ;
     si plusieurs pressages correspondent, prendre le premier et permettre d'en choisir un autre ;
   - CD-TEXT via `cd-info` (libcdio, Homebrew) — typique des CD gravés ;
   - rapprochement avec la base rekordbox par **durées de pistes** (±1 s, séquence) — typique des CD
     gravés depuis la bibliothèque ;
   - sinon : saisie manuelle dans l'app (titres pré-remplis « Piste 01… »).
3. **Numéro** : prochain numéro libre (CD-001, CD-002…), modifiable dans l'app. Le DiscID sert de clé :
   réinsérer un CD déjà catalogué le reconnaît sans le re-ripper.
   **CD gravé reconnu dans rekordbox** : si *toutes* les pistes correspondent sans ambiguïté
   (une seule piste de la bibliothèque par durée, dans l'ordre), BPM et tonalité rekordbox sont repris
   directement comme valeurs mesurées et le CD **n'est ni rippé ni analysé**. Si la correspondance est
   partielle ou ambiguë, seules les pistes sûres reprennent les valeurs rekordbox ; les autres suivent
   le circuit normal (rip + Essentia provisoire). *(choix de l'auteur)*
4. **Rip** immédiat, dans un dossier au nom **stable** qui ne contient que le numéro :
   `~/Music/XDJ-CD/CD-043/07.aiff`. Titre, artiste, album et numéro de CD sont écrits dans les **tags**
   (mutagen), pas dans les noms de fichiers : changer de pressage MusicBrainz ou corriger un titre
   réécrit les tags, jamais les chemins, donc le rapprochement rekordbox par chemin ne casse pas.
   Changer le **numéro** d'un CD renomme son dossier seulement tant qu'aucune de ses pistes n'est
   connue de rekordbox ; ensuite le numéro est figé (l'app le dit). *(choix de l'auteur)*
   Les rips ne sont jamais écrasés ni supprimés par l'app.
5. **Analyse provisoire** Essentia sur chaque piste rippée :
   - BPM : régression sur les temps (RhythmExtractor2013 multifeature), octave validée par Percival,
     arrondi à l'entier si à moins de 0,15 ; affiché « ≈ ».
   - Tonalité : profil `bgate` ; « ? » si `edma` donne un autre résultat.
6. **Confirmation par rekordbox** : le DJ glisse le dossier rippé dans rekordbox (analyse à l'import).
   L'app relit `master.db` (au lancement, puis dès que le fichier change) et remplace les valeurs
   provisoires par celles de rekordbox pour les fichiers sous `~/Music/XDJ-CD`, rapprochés par chemin.
   *Automatiser cette étape d'import n'est pas prévu ; si une voie fiable existe (XML, dossier surveillé),
   le constructeur peut la proposer.*

### CD de données

- **Identité** : empreinte (hash) de la liste des fichiers (chemins relatifs + tailles). Le disque reçoit
  un numéro CD-xxx comme un CD audio ; le réinsérer le reconnaît et conserve les corrections manuelles.
  *(choix de l'auteur)*
- **Pas de copie locale** : les fichiers sont lus et analysés directement sur le disque (ce sont en
  général des fichiers que le DJ possède déjà). *(choix de l'auteur)*
- Liste des fichiers audio lisibles par le XDJ (MP3, WAV, AIFF ; pas d'AAC sur CD), tags lus avec mutagen.
- Numéro de piste = **ordre d'affichage du XDJ**, qui n'est pas encore connu (ordre des fichiers sur le
  disque, ordre alphabétique, dossiers ?). **À vérifier sur la platine** avant d'afficher des numéros ;
  d'ici là, ces numéros sont marqués douteux.
- BPM/tonalité : rekordbox si le fichier y est connu (même nom + durée), sinon Essentia provisoire.

### Données

- `~/xdj-catalog/data/catalog.json` : source de vérité de l'app. Pour chaque clé ou CD : identité,
  numéro, date, pistes (repère XDJ, titre, artiste, album, label, durée, BPM, tonalité, **origine de
  chaque valeur** : `rekordbox` | `essentia` | `cdtext` | `musicbrainz` | `manuel`).
- Les **corrections manuelles** sont stockées à part et réappliquées après chaque relecture/analyse.
- Sauvegarde automatique de `catalog.json` avant chaque écriture (5 dernières versions).

### Page mobile

- Évolution de `template.html` : le catalogue devient un **site statique** (`index.html`, `data.json`,
  `manifest.webmanifest`, `sw.js`, icônes).
- Onglets **Clés USB** / **CD** ; recherche transversale. Repère affiché selon la source :
  « UMBERTO › test › n°19 » ou « CD-042 › piste 07 ».
- Indicateurs : « ≈ » BPM provisoire, « ? » tonalité douteuse, repère rouge au-delà de 99.
- **Hors ligne** : service worker — page en cache, `data.json` en « réseau d'abord, cache sinon ».
  Bandeau discret « hors ligne · données du 05/12 23:41 » quand le réseau manque.
- **Compatibilité** : Safari iOS 15+ et Chrome Android 7+. JavaScript sans dépendance, syntaxe
  ES2017 maximum, pas de fonctionnalités CSS récentes indispensables.
- `noindex` ; adresse non devinable.

### Publication *(choix de l'auteur)*

- **Netlify**, déploiement par son API HTTP (envoi d'un zip) — pur Python, pas d'outil Node.
- Compte gratuit créé une fois par le DJ ; le jeton d'accès est saisi une fois dans l'app et rangé dans
  le **trousseau macOS**.
- Nom de site aléatoire (ex. `xdj-7f3k9q.netlify.app`) ; pas de mot de passe (option payante chez
  Netlify) — la liste de morceaux n'est pas jugée sensible.
- Publication automatique après chaque changement du catalogue (regroupée : au plus une toutes les 30 s),
  plus un bouton « Publier maintenant ». Sans internet, l'app réessaie plus tard.

## Contraintes

- macOS arm64, Python 3.10 existant, Homebrew disponible ; rekordbox 6.8 installé sur le même Mac.
- Le XDJ-R1 lit les clés FAT32 ; caractères CD-TEXT limités à ASCII/ISO-8859-1.
- `master.db` est chiffrée (gérée par pyrekordbox) et peut être ouverte par rekordbox en même temps :
  lecture seule, tolérer un fichier verrouillé ou en cours d'écriture (réessayer).
- Le lecteur ASUS peut être branché sur le Mac (pas de Raspberry Pi dans cette version).

## À vérifier sur la platine (avant de faire confiance aux numéros)

1. Affichage au-delà de 99 morceaux dans une playlist USB.
2. Ordre d'affichage des fichiers d'un CD de données.
3. Numérotation d'un CD audio gravé (piste 1 = première piste, a priori évident).

## Laissé au constructeur

- Structure du code, tests, format exact de `catalog.json`.
- Bibliothèques secondaires (client MusicBrainz, calcul DiscID, mutagen…).
- Détails de l'interface de la fenêtre Mac et des icônes de la page.
- Stratégie de cache du service worker au-delà de ce qui est décrit.
