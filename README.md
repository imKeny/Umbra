# Umbra — Dead by Daylight

![Umbra](capture.png)

Umbra débloque **tout le contenu** de Dead by Daylight via un simple **proxy local**.
Aucune injection, aucun pilote, aucun mod de mémoire : le jeu reste intact.

## Ce qu'il débloque

- Tous les **personnages** (survivants et tueurs).
- Le **prestige** de chaque personnage (0 à 100).
- L'**héritage** (prestige legacy, 0 à 3).
- Le **bloodweb** au maximum (niveau 50).
- Les **objets** d'inventaire (quantité réglable).

Tout est réglable **par l'interface** ou **par fichier** (`ma_base.json`).

## Utilisation

1. Lancez `umbra.exe`.
2. L'application démarre un proxy local et débloque le contenu.
3. Cliquez sur **« Lancer DBD »** (le jeu passe par Steam).
4. Pour fermer : cliquez sur la croix — le proxy s'arrête proprement, le reste
   de votre ordinateur n'est pas affecté (seul le jeu traverse le proxy).

## Notes

- Le proxy ne touche **que** le jeu : les autres applications (navigateur,
  Claude Code, etc.) passent en connexion directe.
- Le jeu doit être lancé via Steam.
- Vérification de mise à jour : l'application peut signaler une version plus
  récente sur ce dépôt.
