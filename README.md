# Programme TV : sans pub, bouquet Canal+

App iPhone (SwiftUI) avec 3 onglets : **En ce moment**, **Ce soir** (vers 21h) et **2e partie** (vers 22h45).
Elle a aussi une **fiche détaillée**, une **recherche** sur les 2 prochains jours et deux **widgets** (« Ce soir » et « En ce moment »).

## Comment ça marche

```
xmltvfr.fr (guide XMLTV gratuit)
      │  toutes les 4 h, GitHub Actions
      ▼
pipeline/build_epg.py  →  garde le bouquet Canal+, calcule « ce soir » / « 2e partie »
      │
      ▼
https://crix64.github.io/programme-tv/epg.json   (GitHub Pages)
      │
      ▼
App iPhone + widgets (cache hors ligne)
```

- **Ce soir** : le premier vrai programme (40 min ou plus) qui commence entre 20h35 et 21h45. Les courts programmes comme la météo ou « C'est Canteloup » sont sautés.
- **2e partie** : le premier programme qui suit la fin du programme de soirée, pas avant 22h20.
- Après minuit, l'app affiche encore la soirée de la veille, jusqu'à 5h.

## Mise en route

### 1. Données (une seule fois)
1. Crée un dépôt GitHub **public** `crix64/programme-tv`. GitHub Pages est gratuit seulement pour les dépôts publics. Aucun secret ne se trouve dans le code.
2. Pousse tout ce dossier sur la branche `main`.
3. Dans le dépôt, va dans **Settings > Pages > Build and deployment > Source** et choisis **GitHub Actions**.
4. Va dans **Actions > Mise à jour du programme TV > Run workflow**.
5. Vérifie le résultat ici : `https://crix64.github.io/programme-tv/rapport.txt`
   Le rapport liste les chaînes trouvées, les chaînes manquantes et les chaînes de la source non utilisées.

Pour ajouter ou corriger une chaîne, modifie `pipeline/channels.txt` (format : `Nom | autre nom | …`) et pousse. Les données se mettent à jour toutes seules.

Si ton dépôt porte un autre nom, change l'URL dans `ios/Shared/Models.swift` (`Config.dataURL`).

### 2. App iPhone avec TestFlight (sans Mac)
1. Sur developer.apple.com, va dans **Identifiers** et crée deux App IDs : `fr.crix.programmetv` et `fr.crix.programmetv.widget`.
2. Sur App Store Connect, crée une nouvelle app : iOS, nom `Programme TV Crix` (le nom doit être unique sur l'App Store), Bundle ID `fr.crix.programmetv`.
3. Dans **Utilisateurs et accès > Intégrations > Clés API App Store Connect**, crée une clé avec le rôle **Admin** et télécharge le fichier `.p8`.
4. Dans le dépôt GitHub, va dans **Settings > Secrets and variables > Actions** et ajoute :
   - `ASC_KEY_ID` : l'ID de la clé
   - `ASC_ISSUER_ID` : l'Issuer ID
   - `ASC_KEY_P8_BASE64` : la sortie de `base64 -i AuthKey_XXXX.p8`
5. Va dans **Actions > Envoi sur TestFlight > Run workflow**. Le build arrive dans TestFlight environ 10 à 20 minutes plus tard.

Le workflow **Vérification de la compilation iOS** compile l'app à chaque modification de `ios/`, sans signature.

### Avec un Mac (option)
```
brew install xcodegen
cd ios && xcodegen && open ProgrammeTV.xcodeproj
```

## Tester le pipeline en local
```
cd pipeline
python3 -m unittest -v test_build_epg.py
python3 build_epg.py --input mon_guide.xml --out ../docs
```
