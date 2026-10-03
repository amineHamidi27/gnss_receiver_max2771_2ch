# Routine Git

## Première mise en ligne (une seule fois)

```bash
cd ~/Desktop/gnss_receiver_max2771
git init -b main
git add .
git status                      # vérifier qu'aucun gros fichier n'apparaît
git commit -m "chore: structure initiale du projet"
# créer le dépôt vide sur github.com (sans README), puis :
git remote add origin https://github.com/amineHamidi27/gnss_receiver_max2771.git
git push -u origin main
```

## Au quotidien

```bash
git status                      # qu'est-ce qui a changé ?
git add software/signal_processing/matlab/detect_signal.m
git commit -m "feat(matlab): acquisition FFT sur E1B"
git push
```

## Messages de commit

Format : `type(zone): description courte`

| Type | Quand |
|------|-------|
| `feat` | nouvelle fonctionnalité / nouveau script |
| `fix` | correction de bug |
| `docs` | README, rapports, notes |
| `exp` | nouvelle expérience dans `experiments/` |
| `refactor` | réorganisation sans changer le résultat |
| `chore` | configuration, `.gitignore`, outils |

Zones : `asic`, `matlab`, `python`, `acq`, `antenna`, `fx2lp`, `pocketsdr`…

Exemples :
- `exp: 261003 test L5 sur toit FEMTO-ST`
- `feat(asic): testbench IIP3 du mixer`
- `docs: résultats premier fix`

## Règles

1. **Jamais de fichier > 50 Mo** dans Git (GitHub refuse au-delà de 100 Mo). Les IQ vont dans `data/raw/`.
2. Vérifier `git status` avant chaque `git add .`.
3. Un commit = un changement logique. Mieux vaut 3 petits commits qu'un énorme.
4. Pas de PDF de livres (droits d'auteur).

## Si un gros fichier a été commité par erreur (pas encore poussé)

```bash
git rm --cached chemin/du/fichier
git commit --amend --no-edit
```
