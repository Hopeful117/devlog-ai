# Procédure de mesure — Story 0315, phase B

Elle reprend l'outil et les règles de la
[Story 0314](../0314-story-retrieval-measurement-and-activation/measurement-procedure.md) : clé jamais lue
par l'agent, appels comptés avant de partir, interruptions et reprises identiques. Seules les
différences sont décrites ici. Ce document n'autorise aucune commande.

## Avant de commencer (propriétaire)

1. Valider [les questions](question-set.md). L'agent passe alors le manifeste à `OWNER_VALIDATED`.
2. Remplir et signer [l'autorisation d'envoi](transmission-decision-record.md).
3. Créer un nouveau fichier de clé, lisible par soi seul (`chmod 600`), et donner son **chemin**.

## Étapes

Depuis `ai-engine/`, avec `RUN` un dossier neuf hors du dépôt :

| Ordre | Commande de `evaluations.story_retrieval_run_live` | Appels |
|---|---|---|
| 1 | `prepare --real --story 0315 --run-dir RUN` | 0 |
| 2 | `step --run-dir RUN PLAN` | 0 |
| 3 | `step --run-dir RUN INDEX,QUESTIONS --key-file CLE` | 699 |
| 4 | `step --run-dir RUN MEASURE_GAP` (moteur arrêté) | 0 |
| 5 | `verdict --run-dir RUN` | 0 |
| 6 | `clean --run-dir RUN` | 0 |

Quatre conditions sont mesurées, avec une Story au plus par question : sans recherche de Stories
(référence de latence), mots seuls, sémantique sans la règle, sémantique avec un écart minimal de 0,01.

- **Plafond :** 750 appels. La marge est de 51 appels.
- **Pas d'ADR :** seules les Stories sont indexées. Les ADR sont cherchés par mots dans les quatre conditions.
- **Pas d'étape `REPLAY` :** la règle est rejouée sur les résultats de la Story 0314 par le test
  `StoryDistanceGapReplayTest`.

## Répétition sans fournisseur

```bash
.venv/bin/python -m evaluations.story_retrieval_run_live rehearse --story 0315 --run-dir RUN
```

Les vecteurs simulés ne comptent que des mots : les résultats de recherche de la répétition ne veulent
rien dire et ne sont pas publiés.
