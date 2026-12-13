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
