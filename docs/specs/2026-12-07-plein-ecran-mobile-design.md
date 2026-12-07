# Plein écran sur téléphone — design (court)

## Pourquoi
La barre de Chrome/Safari mange de la hauteur sur téléphone. L'utilisateur se sert d'un iPhone et d'un Android et veut la page en plein écran sans manipulation à chaque ouverture.

## Contrainte
Un site ne peut pas passer en plein écran tout seul dans un navigateur. Seules voies : être installé sur l'écran d'accueil (iOS + Android) ou l'API Fullscreen après un geste (Android seulement ; indisponible sur iPhone).

## Approches
- **Retenue — détection par plateforme** : installation guidée + plein écran au premier toucher sur Android.
- Écartée : scroll pour masquer la barre (inopérant sur navigateurs actuels).
- Écartée : bouton plein écran sur iPhone (API absente).

## Comportement
- **Déjà installée** (`display-mode` standalone/fullscreen ou `navigator.standalone`) : rien n'est affiché.
- **iPhone (Safari ou Chrome)** : bandeau bas « touche ⬆︎ Partager → Sur l'écran d'accueil », fermable, ne revient plus (localStorage, en try/catch).
- **Android** :
  - premier toucher n'importe où → `requestFullscreen()` (une seule tentative automatique) ;
  - icône ⛶ dans la ligne du haut pour entrer/sortir, masquée si l'API est absente ;
  - bandeau « Installer l'app » via `beforeinstallprompt`, fermable, ne revient plus.
- **Manifeste** : `display_override: ["fullscreen"]`, `display: "standalone"` en repli.

## Laissé au constructeur
Style exact du bandeau et de l'icône, cohérents avec l'en-tête actuel. Tout dans `web/index.html` + `web/manifest.webmanifest`, sans dépendance.
