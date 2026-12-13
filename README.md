# Image Stylizer

Application Windows pour styliser des images avec différents effets et visualiser le résultat avant l'export.

## Lancer le projet

Installer les dépendances Python :

```powershell
python -m pip install -r requirements_build.txt
python main.py
```

## Créer l'exécutable Windows

Lancer `CONSTRUIRE_EXE_UNIQUE.bat` depuis la racine du projet.
Le fichier obtenu se trouve dans `dist_unique/`.

Les presets et préférences restent enregistrés localement sur le PC.

## Postérisation et correction des couleurs

- **RGB classique** conserve le traitement historique.
- **Palette personnalisée** part exactement du même rendu. Les 8 sommets du cube RGB sont modifiables ; leurs nuances intermédiaires sont interpolées automatiquement. Les niveaux de postérisation gardent la même signification que dans le mode classique.
- **Modifier la palette…** permet aussi d'importer une image déjà stylisée. Le logiciel extrait jusqu'à 256 couleurs réellement présentes, en regroupant les valeurs proches pour les images compressées. Il ne génère pas de nouvelles nuances. Le résultat est ramené aux couleurs de référence après les effets, ce qui peut réduire le bruit ou les dégradés.
- Les couleurs de référence sont modifiables individuellement. Retirer la référence permet de revenir à la correction RGB seule. Réinitialiser les 8 couleurs ramène au rendu classique si aucune référence n'est active.
- Enregistrer un preset permet de réutiliser les mêmes corrections sur toutes les images d'un lot. Les anciens presets RGB et les presets de la première palette dynamique restent compatibles.
- Les groupes repliés tiennent sur une seule ligne et leur état est enregistré dans les préférences locales, indépendamment des presets.

Tests du moteur : `python -m unittest test_palette`.

## Harmonisation spatiale (expérimentale)

- Déplier **Harmonisation spatiale**, activer l'effet et choisir une référence déjà stylisée de la même scène, avec un cadrage et un rapport largeur/hauteur proches.
- **Intensité** règle la force des corrections (75 par défaut) ; **Lumière** à 0 conserve la luminosité source dans Lab autant que le gamut RGB le permet. À 100, elle rapproche également la luminosité locale de la référence.
- Le moteur compare les positions et contours, tente de compenser les petits décalages de translation, puis apprend des corrections locales tenant compte de la couleur source. Il ne copie pas les pixels ni la géométrie de référence.
- Les objets déplacés et les zones sans détails peuvent créer de mauvaises correspondances. Le mode peut également introduire des nuances intermédiaires ; il ne force pas une palette exacte.
- Le chemin de la référence est enregistré avec les paramètres dans un preset local : conserver le fichier à cet emplacement. Une référence manquante doit être resélectionnée ou l'effet désactivé.
- L'effet est désactivé par défaut. **Avant postérisation** corrige après le flou et le bloom, puis laisse la postérisation recréer les aplats. **Après stylisation** corrige le rendu final comme auparavant. Les anciens presets avec harmonisation active conservent leur emplacement historique.
- Le mode avant postérisation est expérimental : une référence non stylisée de même cadrage peut être préférable, car une référence déjà stylisée peut recevoir une seconde fois les effets chromatiques.
- Le dernier dossier de référence est mémorisé localement et partagé entre les sélecteurs de palette et d'harmonisation, indépendamment du preset.

Tests du moteur spatial : `python -m unittest test_spatial_harmony`.
