# Procédure de mesure — Story 0314, phase B

L'agent exécute tout, sauf ce qui est marqué **propriétaire**. Aucune commande ci-dessous n'est
autorisée par ce document : la phase B demande la validation des questions, la signature de
l'autorisation et un accord explicite le jour même.

## Avant de commencer (propriétaire)

1. Valider [les questions et les passages](question-set.md). L'agent passe alors les deux fichiers
   de `story-0314-story-hybrid-v1` à `OWNER_VALIDATED`.
2. Remplir et signer [l'autorisation d'envoi](transmission-decision-record.md).
3. Vérifier qu'aucun compte de facturation n'est lié au projet Google.
4. Écrire la clé, seule, dans un fichier hors du dépôt, lisible par soi seul (`chmod 600`), et donner
   son **chemin** à l'agent. L'agent ne lit jamais ce fichier : il passe le chemin au moteur.

L'outil refuse toute mesure réelle si les questions ne sont pas validées, si l'autorisation est
incomplète, si le dépôt contient des changements non commités ou si le code change en cours de route.

## Étapes

Depuis `ai-engine/`, avec `RUN` un dossier neuf hors du dépôt :

```bash
.venv/bin/python -m evaluations.story_retrieval_run_live prepare --real --story 0314 --run-dir RUN
```

```bash
.venv/bin/python -m evaluations.story_retrieval_run_live step --run-dir RUN PLAN,REPLAY
```

```bash
.venv/bin/python -m evaluations.story_retrieval_run_live step --run-dir RUN INDEX,QUESTIONS --key-file CLE
```

```bash
.venv/bin/python -m evaluations.story_retrieval_run_live step --run-dir RUN MEASURE
```

```bash
.venv/bin/python -m evaluations.story_retrieval_run_live verdict --run-dir RUN
```

```bash
.venv/bin/python -m evaluations.story_retrieval_run_live clean --run-dir RUN
```

| Étape | Appels au fournisseur | Ce qu'elle garantit |
|---|---|---|
| `PLAN` | 0 | 93 ADR et 277 morceaux, 290 Stories et 659 morceaux, 129 questions, contrôle de contenu vide. Sinon, arrêt. |
| `REPLAY` | 0 | La recherche par mots seule redonne les résultats publiés de la Story 0311, avec deux corrections expliquées dans la Story. Sinon, arrêt avant tout envoi. |
| `INDEX` | 936 | Les deux index sont complets. |
| `QUESTIONS` | 129 | Un seul vecteur par question, gardé pour toutes les conditions. |
| `MEASURE` | 0 | Le moteur est arrêté : aucun appel n'est possible. |

**Durée :** les envois sont espacés pour rester sous 25 000 tokens par minute, comptés avec prudence.
Compter environ une heure sans suspension. `REPLAY` et `MEASURE` prennent quelques minutes.

## Interruptions

- **Suspension courte du quota :** l'étape attend, puis reprend seule.
- **Suspension de plus de 15 minutes :** l'étape s'arrête et indique l'heure de reprise. Relancer la
  même commande.
- **Reprise manuelle demandée :** relancer avec `RESUME,INDEX,QUESTIONS`. Une seule tentative est
  alors autorisée.
- **Arrêt brutal :** relancer la même commande. Seul l'appel en cours est refait.
- **Index incomplet après trois échecs :** chercher la cause, puis relancer avec `--retry-failed`. Les
  morceaux déjà indexés ne sont pas renvoyés.

Chaque appel est compté dans `calls.json` avant de partir, refus et reprises compris. À 1 100, le
moteur refuse tout nouvel appel. Le plan en prévoit 1 065 : la marge est de **35 appels**.

## Après le verdict

`clean` supprime la base, les vecteurs et la copie du dépôt, puis vérifie que le conteneur et son
volume ont disparu. Restent les résultats et les journaux, sans texte de document. Le propriétaire
supprime le fichier de clé. Les résultats publiés contiennent des identifiants, des rangs, des
distances et des nombres.

## Répétition sans fournisseur

```bash
.venv/bin/python -m evaluations.story_retrieval_run_live rehearse --story 0314 --run-dir RUN
```

Elle exécute toutes les étapes avec un fournisseur simulé, sans réseau : deux arrêts brutaux, quatre
refus de quota dont un avec reprise manuelle, contrôle du nombre d'appels, verdict et suppression.
Ses résultats de recherche ne veulent rien dire : les vecteurs simulés ne comptent que des mots.
