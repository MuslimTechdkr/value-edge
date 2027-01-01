# Deuxième modèle NBA, testé en silence

Écrit le 1er janvier 2027, avant toute prévision de ce modèle.

## Modèle
Celui de l'essai en cours, dont les notes d'équipe apprennent aussi des cotes des matchs **déjà joués**
(`nba_odds_model.py`). La cote du match à prévoir n'est jamais utilisée. Réglages choisis sur décembre 2025 à juin 2026.

## Règles
- Même prévision avant match, mêmes blessés, même gel que dans `ESSAI_NBA.md`. Rien n'est affiché sur le site.
- Une panne de ce modèle ne bloque jamais le modèle affiché. Un match sans sa prévision n'est pas ajouté après coup.
- Son empreinte est inscrite au premier passage. S'il change, il ne calcule plus rien.
- Verdict unique sur les 300 premiers matchs terminés, à partir du 1er janvier 2027, qui ont les deux prévisions.
- Réussite : les trois conditions de `EXAMEN_NBA.md`, et une perte logarithmique au plus égale à celle du modèle affiché.
- Une réussite ne change rien toute seule : le propriétaire décide.

## Limite connue
300 matchs ne suffisent pas à prouver un petit gain : il en faudrait plus de 2 000. Le rapport donne l'intervalle à 95 %.

## Source
Cotes 2025-26 : Odds-API.io, CC BY 4.0, https://odds-api.io/historical-odds-api. Cotes 2026-27 : relevés d'ESPN par SportsDataverse.
