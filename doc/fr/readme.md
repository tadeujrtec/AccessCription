# AccessCription

AccessCription est une extension NVDA qui utilise l'IA pour décrire les écrans et les images,
dicter à la voix, réécrire du texte et répondre à des questions sur le contenu. Elle est conçue
d'abord pour les utilisateurs aveugles et malvoyants : chaque action renvoie un résultat accessible
et peut être énoncée à voix haute au fur et à mesure que la réponse arrive.

La version 1.0.0 est la première version stable. Elle reste **locale d'abord** :
AccessCription télécharge les modèles une fois et, ensuite, Décrire, Dicter,
Traduire, Réécrire et Demander fonctionnent sans internet, à l'aide de llama.cpp et
whisper.cpp gérés par l'extension. Il n'y a aucune télémétrie et aucun WebView.

Modèles en ligne facultatifs, désactivés par défaut. En activant
**Autoriser les modèles en ligne** dans les paramètres (groupe Modèles en
ligne), chaque fonction peut s'exécuter sur cet ordinateur ou en ligne :
dictée et nettoyage de la dictée et réécriture par Groq (même clé), traduction
par Microsoft Translator (sans clé) et description et questions par Gemini. La traduction, la dictée et le nettoyage et la réécriture en ligne
fonctionnent déjà de bout en bout, tout comme la description et les
questions par Gemini, avec les champs de clé chiffrés et le bouton de
test de la clé dans les paramètres. Le modèle Gemini et le modèle Groq
pour le nettoyage et la réécriture sont fixes, choisis par AccessCription. Le nettoyage de la dictée ne fait que corriger ; le style vit dans la
réécriture, qui ouvre une fenêtre de modes (corriger, formel, décontracté,
résumé, détaillé, technique, léger ou instruction libre). Seul le contenu de la fonction
choisie quitte l'ordinateur, et seulement lorsque vous lancez la commande ;
sans internet ou en cas d'erreur en ligne, AccessCription revient de
lui-même au modèle local et le signale. Si le fournisseur est surchargé ou que la connexion tombe, l'appel en ligne est répété d'abord : le champ **Tentatives en ligne en cas d'erreur temporaire** (groupe Modèles en ligne, de 0 à 5, 2 par défaut) choisit combien de fois, avec 5 secondes d'attente entre chaque tentative.

## Configuration requise

- NVDA 2026.1 ou plus récent (Windows 10/11, 64 bits).
- **Environnement d'exécution local :** environ 3,4 Go pour l'ensemble recommandé (vision, parole et
  les deux serveurs) ou environ 2,4 Go pour l'ensemble texte uniquement. Une connexion internet
  est nécessaire pour télécharger les composants ; ensuite, aucun accès internet n'est utilisé.
- Aucun paquet Python supplémentaire n'est nécessaire dans NVDA.

## Installation

1. Téléchargez `AccessCription-1.6.0.nvda-addon` depuis la page des versions.
2. Appuyez sur Entrée sur le fichier, ou utilisez le menu NVDA → Outils → Magasin d'extensions →
   Installer depuis un fichier.
3. Redémarrez NVDA lorsque cela vous est demandé.

## Premiers pas

1. Ouvrez le menu NVDA → Outils → AccessCription → **Modèles et environnement d'exécution locaux…**,
   ou Paramètres → AccessCription → **Télécharger et gérer les modèles…**. L'interface
   suit la langue de NVDA et est disponible en portugais
   (Brésil et Portugal), anglais, espagnol, français, allemand et italien.
2. Appuyez sur **Télécharger les modèles recommandés** et attendez. Les téléchargements peuvent être annulés et
   repris ; chaque fichier est vérifié par SHA-256.
3. Fermez la boîte de dialogue. L'environnement d'exécution démarre automatiquement lors de la première action et
   peut être démarré ou arrêté manuellement dans la même boîte de dialogue.
4. Appuyez sur **NVDA+Alt+Espace** pour ouvrir la palette de commandes.

Dicter en silence annonce « Aucun audio détecté. » et n'insère rien. Décrire l'écran, une fenêtre ou le focus fonctionne avec le rideau d'écran de NVDA activé : il est levé uniquement pour la capture et rétabli immédiatement après, exactement comme il était.

L'ensemble recommandé comprend le modèle de vision Qwen2.5-VL 3B, son projecteur,
Whisper Base et les serveurs llama.cpp/whisper.cpp. Un ensemble texte uniquement (Qwen2.5 3B
Instruct et Whisper Base) est disponible pour les ordinateurs disposant de moins d'espace disque.

À chaque mise à jour, une fenêtre des nouveautés montre ce qui a changé,
avec l'historique convivial des versions récentes (à partir de la 0.4.3), de
la plus récente à la plus ancienne. On peut la relire à tout moment depuis
la palette, le menu Outils ou le bouton **Lire les nouveautés** dans les
paramètres (groupe Système), où **Afficher les nouveautés lors des mises à
jour** désactive aussi la fenêtre ; la fenêtre elle-même a la case « Ne pas
afficher les nouveautés lors des prochaines mises à jour ». Elle s'ouvre
sans bloquer, quelques secondes après le démarrage de NVDA, une fois par
version.

## Fonctionnalités

### Décrire

La palette propose une action intelligente ainsi que des portées explicites :

- contrôle focalisé ;
- fenêtre actuelle ;
- moniteur entier ;
- image ou texte du presse-papiers ;
- objet navigateur de NVDA.

AccessCription capture un PNG de la zone d'écran, ajoute un contexte d'accessibilité
limité, les informations de focus et de sélection, et demande au modèle de décrire le
résultat. La réponse est énoncée phrase par phrase et affichée dans un panneau non modal
comportant les boutons **Copier**, **Insérer**, **Répéter**, **Changer de modèle**, **Arrêter** et
**Copier le diagnostic**. `Échap` ferme le panneau.

### Traduire

Traduction locale avec le même modèle que la description, sans internet, ou en
ligne par Microsoft Translator, sans clé, si vous activez les modèles en ligne et
choisissez la traduction en ligne dans les paramètres. Sans internet ou en cas
d'erreur en ligne, elle revient d'elle-même au modèle local et le signale.
**Dicter et traduire** transcrit la parole (langue source automatique)
et fournit le texte déjà traduit et ponctué dans la langue cible
définie dans les paramètres, selon le mode de dictée. **Traduire la
sélection** et **Traduire le presse-papiers** utilisent les langues source (avec Automatique)
et cible définies dans les paramètres ; le résultat est énoncé et affiché dans le
panneau, avec Copier et Insérer. Les commandes se trouvent dans la palette et le
menu Outils et peuvent recevoir des raccourcis dans les Gestes de commandes.

**Traduire le dernier texte prononcé** traduit la dernière chose dite
par NVDA, entre les mêmes langues source et cible. Seul le dernier
texte utile est conservé, uniquement en mémoire et jamais sur le
disque ; la voix d'AccessCription et la navigation dans la palette
n'entrent jamais dans cette capture.

### Dicter

La même commande démarre et arrête l'enregistrement (Windows MCI, périphérique d'entrée par défaut). Après la transcription, le texte peut être :

- relu avant insertion (par défaut) ;
- inséré directement dans le contrôle précédemment focalisé ;
- copié dans le presse-papiers.

Les commandes vocales de ponctuation facultatives (« virgule », « point », « nouvelle ligne », etc.) sont
appliquées localement. Le nettoyage facultatif par LLM peut corriger uniquement la ponctuation, ou effectuer un léger
nettoyage complet sans changer le sens ; lorsque le nettoyage est désactivé, la dictée ne charge pas
le modèle de texte. La dictée utilise le modèle Whisper local.

### Réécrire

Réécrire utilise la sélection actuelle ; s'il n'y a pas de sélection, il utilise le
presse-papiers. Les préréglages comprennent Améliorer, Résumer, Formel, Informel, Puces,
Répondre et Traduire. Par défaut, le texte réécrit est affiché pour relecture avant de
remplacer la sélection d'origine ou de le copier.

### Demander

Demander ouvre une boîte de dialogue de conversation. Vous pouvez joindre la sélection actuelle, le texte
du presse-papiers, le contexte d'écran/d'accessibilité et/ou une image de l'écran, puis poser des questions
de suivi. Les réponses peuvent être énoncées au fur et à mesure qu'elles arrivent.

**Poser une question sur la dernière image** pose des questions de suivi sur la dernière image décrite (par exemple, la couleur d'un vêtement) sans la décrire à nouveau. La question peut être tapée ou dictée ; l'image et sa description restent uniquement en mémoire, arrêter les modèles ne les efface pas, fermer NVDA oui. La fenêtre reste ouverte après chaque réponse, avec les questions et réponses conservées dedans pour les relire ; Entrée pose la suivante, Échap ou Fermer la ferme. Entrée n'ouvre aucune fenêtre supplémentaire : NVDA dit seulement « Question en cours… » et la réponse entre dans l'historique de la même fenêtre. L'historique est une liste : la description initiale en est le premier élément, et chaque question et chaque réponse est un élément avec le texte complet, à lire avec les flèches, et Copier la conversation copie tout, description incluse. Le vocabulaire de la dictée contient déjà une courte liste initiale de noms propres ; modifiez-la dans les paramètres, groupe Dictée, séparée par des virgules.

### Historique

Lorsque l'historique est activé, les réécritures, les dictées (facultatif) et les conversations Demander
sont enregistrées localement et chiffrées avec Windows DPAPI (liées au compte
utilisateur Windows). La boîte de dialogue Historique permet de copier, insérer, renommer, épingler, exporter ou supprimer des
éléments. Elle peut être désactivée dans les paramètres.

## Environnement d'exécution local

- **Composants :** llama.cpp `b13171` (CPU, x64) pour le texte et la vision, et
  whisper.cpp `b5907` (CPU, x64) pour la parole, tous deux figés et vérifiés.
- **Modèles :** Qwen2.5-VL 3B Instruct Q4_K_M avec un projecteur de vision f16,
  Qwen2.5 3B Instruct Q4_K_M (texte uniquement), Whisper Tiny/Base/Small.
- **Stockage :** les binaires sont extraits dans `runtime/` et les modèles dans
  `models/` dans le dossier de données de l'extension. Les téléchargements vont dans `downloads/`.
- **Cycle de vie :** les serveurs démarrent à la demande sur `127.0.0.1` avec un port libre, utilisent un
  modèle à la fois par serveur et s'arrêtent après 10 minutes d'inactivité
  (valeur par défaut intégrée).
- **Paramètres :** une seule catégorie AccessCription, en groupes : modèles de dictée et de
  description, prompt de description modifiable (le niveau de détail y est demandé), langue, mode et nettoyage de la dictée, vocabulaire, énonciation des résultats
  et niveau de journalisation. Les réglages techniques
  (threads CPU automatiques, contexte, délai d'inactivité, délais des requêtes) sont intégrés
  dans le code.
- **Hors ligne par défaut :** après le téléchargement, rien n'utilise le réseau,
  sauf si vous activez les modèles en ligne et choisissez une fonction en ligne. Le
  client local ne communique qu'avec `127.0.0.1`/`localhost`.

## Raccourcis

Un seul geste est lié par l'extension : **NVDA+Alt+Espace** ouvre la palette.
Toutes les autres commandes sont disponibles dans le menu NVDA → Préférences → Gestes de commandes →
**AccessCription**, afin que vous puissiez attribuer un geste qui n'entre pas en conflit avec
votre configuration. L'extension ne lie jamais de gestes supplémentaires automatiquement.

Les commandes disponibles comprennent Décrire (focus/fenêtre/écran/presse-papiers/navigateur),
Dicter, Réécrire, Demander, Historique, Ouvrir les paramètres et Arrêter les modèles et libérer la
mémoire (arrête les modèles locaux et libère la mémoire, en annulant toute tâche
ou tout enregistrement en cours ; ils redémarrent d'eux-mêmes lors de la prochaine utilisation).

Pendant qu'une tâche est en cours, un bref bip toutes les 2 secondes indique qu'elle n'est pas bloquée
(premier bip seulement après 2 secondes, de sorte que les tâches rapides n'émettent jamais de bip ; l'enregistrement
de dictée n'émet jamais de bip). Cela peut être désactivé dans Paramètres, groupe Résultats,
« Bip pendant le travail ».

## Confidentialité

- Avec les modèles en ligne désactivés, rien ne quitte cet ordinateur : le texte,
  les images et l'audio sont traités par les serveurs locaux. Avec eux activés, seul
  le contenu de la fonction choisie comme en ligne est envoyé à son fournisseur, et
  seulement lorsque vous lancez la commande.
- Les clés Gemini et Groq se trouvent dans `secrets.dat`, chiffrées avec DPAPI et
  liées à votre compte Windows ; jamais en texte clair, jamais dans le journal.
- Les téléchargements de modèles contactent GitHub et Hugging Face uniquement lorsque vous appuyez sur un
  bouton de téléchargement ; l'extension ne vérifie jamais les mises à jour en silence.
- Les prompts, réponses, images et l'audio ne sont jamais écrits dans le journal. Les diagnostics
  sont expurgés avant d'atteindre le presse-papiers ou le fichier.
- L'historique local est chiffré avec DPAPI (lié à votre compte Windows) et peut être désactivé ou effacé.
- Il n'y a aucune télémétrie, analyse, rapport de plantage ni journalisation à distance.

## Dossier de données

Tout se trouve dans `%APPDATA%\nvda\accesscription` (ou le dossier équivalent
pour une copie portable de NVDA) :

```
accesscription/
  prompts/           vos remplacements de prompts
  history/           historique local chiffré
  logs/              journal expurgé, avec rotation
  models/            modèles locaux téléchargés
  runtime/           serveurs llama.cpp et whisper.cpp extraits
  downloads/         téléchargements partiels et vérifiés
  secrets.dat        clés en ligne chiffrées (DPAPI)
```

Si vous venez d'une version antérieure, `providers.json` n'est plus utilisé et peut
être supprimé. `secrets.dat` contient les clés en ligne chiffrées à partir de la
1.0.0.

La désinstallation demande s'il faut supprimer ce dossier. Refuser conserve vos paramètres
et vos modèles pour une future réinstallation. La mise à jour de l'extension ne le supprime jamais.

## Limitations actuelles

- Le traitement par les modèles est choisi dans les paramètres : Automatique (CPU, le plus rapide lors des
  tests sur les graphiques intégrés), CPU uniquement, ou Carte graphique. La carte
  graphique utilise l'environnement d'exécution Vulkan (un téléchargement facultatif dans le gestionnaire de
  modèles, destiné aux cartes dédiées) et revient automatiquement au CPU
  si la carte ne répond pas. whisper.cpp reste uniquement sur CPU. Sans
  GPU dédié, la description d'une image peut prendre des dizaines de secondes ; les photos et les
  images du presse-papiers sont réduites à 1024 px pour la rapidité, les captures d'écran/de fenêtre
  conservent 1568 px.
- Les téléchargements de modèles nécessitent internet une fois ; il n'y a pas de vérification de mise à jour en arrière-plan.
- Les modèles en ligne sont facultatifs et désactivés par défaut. La
  traduction (Microsoft Translator), la dictée, le nettoyage et la
  réécriture (Groq) ainsi que la description et les questions (Gemini) en
  ligne fonctionnent, avec retour automatique au modèle local et
  avertissement en cas d'erreur, de quota ou sans internet. Il n'y a aucune prise en charge de serveurs externes tels qu'Ollama ou
  LM Studio.
- Seul x64 est packagé. Les builds ARM64 ne sont pas incluses dans cette version.
- L'interface, l'aide et les fichiers de prompts sont fournis en portugais (Brésil et Portugal),
  anglais, espagnol, français, allemand et italien, en suivant la langue de NVDA.
- Le chemin de build officiel SCons est pris en charge par le modèle, mais cette machine
  peut ne pas avoir SCons/gettext/markdown installés ; `tools/build_addon.py` crée
  le paquet installable avec la bibliothèque standard.

## Développement

L'extension suit le modèle officiel d'extension NV Access et stocke les chaînes
à traduire avec gettext.

```text
addon/
  globalPlugins/accesscription/
    core/        configuration, erreurs, tâches, routeur, historique, chiffrement, texte
    providers/   client HTTP llama-server et client whisper.cpp (localhost uniquement)
    runtime/     catalogue, téléchargements vérifiés et gestion des processus
    tasks/       prompts, décrire, dicter, réécrire, demander, contexte
    audio/       enregistreur MCI et utilitaires WAV
    imaging/     capture d'écran et du presse-papiers
    ui/          palette, panneau de résultats, boîtes de dialogue, parole, paramètres
    prompts/     fichiers de prompts intégrés (pt, en, es, fr, de, it)
  locale/        manifestes traduits et chaînes d'interface (pt, en, es, fr, de, it)
  doc/           documentation utilisateur
tests/           tests unitaires qui s'exécutent en dehors de NVDA
tools/           utilitaires de packaging
```

Exécutez les tests avec :

```powershell
py -3.13 -m unittest discover -s tests -t .
```

Compilez avec SCons (chemin officiel) :

```powershell
scons
```

Ou, sans SCons installé, créez le paquet installable avec l'utilitaire :

```powershell
py -3.13 tools/build_addon.py
```

Le paquet est écrit dans `dist/`.

## Licence

AccessCription est un logiciel libre sous la GNU General Public License, version 2.
Voir `COPYING.txt`.
