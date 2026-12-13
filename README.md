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

## Postérisation par palette

- Dans **Postérisation**, choisir **Palette personnalisée**. Le mode **RGB classique** reste le mode par défaut et conserve le rendu des anciens presets.
- Les niveaux déterminent le nombre de nuances par couleur principale. Le nombre de nuances distinctes peut être inférieur au produit couleurs × niveaux lorsque plusieurs nuances sont identiques.
- **Modifier la palette…** ouvre un éditeur : couleurs HEX, ajout/suppression (2 à 16), extraction depuis l'original, le résultat prêt ou une image de référence, aperçu rapide et annulation.
- Sauvegarder un preset permet de réutiliser la même palette sur un lot. Le générateur de styles conserve la palette choisie.
- En mode palette, le filtre Bleu/Jaune intervient avant la quantification. Le bruit, le contraste et le vignettage restent des effets appliqués après.
- Les sections de paramètres peuvent être repliées sans modifier le rendu. Leur état est enregistré dans les préférences locales, indépendamment des presets.

Tests du moteur : `python -m unittest test_palette`.
