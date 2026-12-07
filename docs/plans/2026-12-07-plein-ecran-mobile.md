# Plein écran mobile — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** La page téléphone se met en plein écran au mieux selon la plateforme (installation guidée sur iPhone ; plein écran au toucher + installation sur Android).

**Architecture:** Une fonction pure `fsMode(env)` décide du mode ; le reste est du câblage DOM dans `web/index.html`. Le manifeste demande `fullscreen` avec repli `standalone`.

**Tech Stack:** HTML/JS ES5 inline (style existant), pytest ; node pour tester la fonction pure.

**Spec:** `docs/specs/2026-12-07-plein-ecran-mobile-design.md`

## Global Constraints
- Aucune dépendance ; tout dans `web/index.html` et `web/manifest.webmanifest`.
- Bandeaux fermables, mémorisés en localStorage sous `xdj-fs-hint` (accès en try/catch).
- Une seule tentative de plein écran automatique par chargement de page.
- Pas de git dans ce dossier : pas d'étape de commit.

## Review Focus
- Page déjà installée (standalone ou fullscreen) → aucun bandeau ni bouton ⛶.
- Chrome sur iPhone (UA `CriOS`) → traité comme iPhone, pas Android.
- iPad récent (UA « Macintosh » + écran tactile) → traité comme iPhone.
- localStorage indisponible (navigation privée) → page fonctionne, bandeau simplement réaffiché.
- Ordinateur de bureau → rien n'apparaît.

---

### Task 1: Décision de mode (`fsMode`) + manifeste

**Files:**
- Modify: `web/index.html` (bloc script, avant `// --- Rendu ---`)
- Modify: `web/manifest.webmanifest`
- Test: `tests/test_site.py`

**Interfaces:**
- Produces: `fsMode({ua, standalone, touch, maxTouch}) -> 'installed' | 'ios' | 'android' | 'desktop'`

- [ ] **Step 1: Tests** — `test_manifest_fullscreen` (manifest `display_override == ["fullscreen"]`, `display == "standalone"`) et `test_fs_mode` (skip si `node` absent) : extrait le bloc entre `// --- Plein écran ---` et `// --- Rendu ---`, l'évalue avec node et vérifie :
  - `{ua: iPhone Safari, standalone: true}` → `installed`
  - `{ua: '... iPhone ... CriOS/120 ...'}` → `ios`
  - `{ua: 'Macintosh ... Safari', maxTouch: 5}` → `ios`
  - `{ua: 'Linux; Android 14 ... Chrome/120'}` → `android`
  - `{ua: 'Macintosh ... Chrome', maxTouch: 0}` → `desktop`
- [ ] **Step 2:** `pytest tests/test_site.py -q` → les 2 nouveaux échouent.
- [ ] **Step 3:** Implémenter `fsMode` et modifier le manifeste.
- [ ] **Step 4:** `pytest tests/test_site.py -q` → tout passe.

### Task 2: Câblage UI

**Files:**
- Modify: `web/index.html` (CSS, `.row.top`, fin du script)

**Interfaces:**
- Consumes: `fsMode(env)` (Task 1)

- [ ] **Step 1:** Bouton `#fs` (icône ⛶ en SVG, même style que `#compat`) dans `.row.top` avant `#seg`, affiché seulement si mode `android` et `document.documentElement.requestFullscreen` existe ; bascule entrée/sortie ; classe `on` pendant le plein écran (`fullscreenchange`).
- [ ] **Step 2:** Android : premier `pointerdown` sur `document` (`{once: true}`) → `requestFullscreen()` avec `.catch` silencieux.
- [ ] **Step 3:** Bandeau `#hint` fixe en bas (au-dessus de `env(safe-area-inset-bottom)`), bouton ✕ qui écrit `xdj-fs-hint=1`. iPhone : texte « Plein écran : touche ⬆︎ Partager puis *Sur l'écran d'accueil* ». Android : affiché sur `beforeinstallprompt` (événement mis de côté avec `preventDefault`), texte « Installer XDJ en app plein écran » + bouton « Installer » qui appelle `prompt()` puis masque le bandeau.
- [ ] **Step 4:** Vérifier : `pytest -q` passe ; capture headless (iframe 375 px) avec UA desktop → aucun bandeau ni ⛶ ; avec `--user-agent` iPhone → bandeau iPhone visible et ligne du haut toujours sur une ligne.
