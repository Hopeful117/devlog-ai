# Jeu de questions — Story 0311

**Statut : `OWNER_VALIDATED` — validé par le propriétaire du projet le 2026-12-26, avant toute
mesure. Figé.**

- **Usage :** mesurer la recherche de Stories, d'abord lexicale (Story 0311), puis hybride.
- **Contenu :** 24 questions principales et 8 questions de contrôle.
- **Révision des documents :** `a53625db`.
- **Construction :** questions écrites après lecture des Stories, sans exécuter de recherche
  classée sur elles. Les Stories 0267, 0268 et 0287, visées par le sondage de conception, sont
  exclues des réponses attendues.
- **Biais connu :** la même personne ne devrait pas écrire les questions et le système. Ici,
  l'agent a rédigé les deux ; la validation du propriétaire est le seul regard indépendant.

Les questions seront transcrites à l'identique dans un manifeste
d'évaluation. Toute modification imposera une nouvelle version.

**Réussite :** au moins un document attendu de chaque type demandé est livré avec un texte
lisible. Les Stories « proches » sont des pièges plausibles : les livrer en plus n'est pas une
erreur, les livrer à la place en est une.

## Questions principales

### Story ancienne, vocabulaire proche (6)

| ID | Question | Story attendue |
|---|---|---|
| V01 | How can the backend container reach the ESP32 device when Docker cannot resolve its mDNS .local hostname? | 0224 |
| V02 | How does TF-IDF cosine similarity improve knowledge duplicate detection over title token overlap? | 0075 |
| V03 | How does a maximum category share ceiling stop COMMIT_DIFF evidence from dominating the context budget? | 0098 |
| V04 | How does READ_EVIDENCE_RANGE return authorized lines beyond the enriched prefix of a source file? | 0257 |
| V05 | How is a Story Context analysis with entirely empty findings detected instead of being marked COMPLETED? | 0233 |
| V06 | Which conventional host ports must the default Docker Compose configuration no longer bind? | 0009 |

### Paraphrase, dont quatre questions en français (8)

| ID | Question | Story attendue |
|---|---|---|
| P01 | Why does the reviewer now handle suggestions one after another instead of picking them from a list? | 0047 |
| P02 | What stops leftover child programs from piling up after a repository command hangs? | 0147 (rédigée en français) |
| P03 | After an assistant run goes wrong, how can we later reconstruct what happened at each try? | 0126 |
| P04 | How does the search copy of our documents keep up when they change after the first bulk load? | 0205 |
| P05 | Pourquoi les connaissances validées disparaissaient-elles du contexte, noyées par l'historique des commits ? | 0095 |
| P06 | Comment garantir que deux exécutions comparées portent sur le même état du code ? | 0242 |
| P07 | Pourquoi l'application annonçait-elle des données à jour alors que l'analyse avait échoué ? | 0241 |
| P08 | Que faut-il sauvegarder pour remettre l'installation en marche après la perte du disque ? | 0295 |

### Stories aux sujets proches (3)

| ID | Question | Story attendue | Stories proches |
|---|---|---|---|
| S01 | How are MCP operations linked to the agent session that produced them? | 0186 | 0185, 0187, 0188, 0189 |
| S02 | Which component decides the retry when a 429 response carries Retry-After? | 0217 | 0211, 0212, 0213, 0216 |
| S03 | Why does the semantic channel weigh more than the lexical channel in the ADR fusion? | 0278 | 0273, 0275, 0277, 0279 |

### Story historique, potentiellement obsolète (2)

La Story doit être livrée **avec** son statut de registre et `applicability=NOT_ESTABLISHED`.

| ID | Question | Story attendue | Pourquoi elle n'est plus l'état actuel |
|---|---|---|---|
| H01 | How did the first embedding pipeline backfill existing ADRs, Insights, Stories and Decisions? | 0202 | Les ADR sont maintenant découpés et indexés autrement (0269) |
| H02 | How was the hybrid ADR composition first corrected after the initial evaluation? | 0273 | Pondération et extraits modifiés ensuite (0275 à 0279) |

### Concurrence entre Story et ADR (2)

Les deux types de documents sont attendus.

| ID | Question | Story attendue | ADR attendu |
|---|---|---|---|
| C01 | How may a client-confirmed proposal decision be recorded through MCP, as decided and as implemented? | 0304 (absente du registre) | ADR-094 |
| C02 | What are the limits of question-driven ADR discovery, in the decision and in its first implementation? | 0260 | ADR-085 |

### Aucune preuve pertinente (3)

Aucune Story n'est attendue. Toute Story livrée compte comme du bruit.

| ID | Question |
|---|---|
| N01 | How does DevLog send monthly invoices to its paying customers? |
| N02 | How are recorded video meetings transcribed into project notes? |
| N03 | Which GPU cluster trains DevLog's own language model? |

## Questions de contrôle (8)

Exécutées une seule fois, code figé, et jamais utilisées pour régler le système.

| ID | Catégorie | Question | Attendu |
|---|---|---|---|
| T01 | Vocabulaire proche | How does permanent project deletion avoid leaving orphan project-owned data? | Story 0017 |
| T02 | Vocabulaire proche | How does a human evidence attachment preserve enough state to determine what the human inspected? | Story 0140 |
| T03 | Paraphrase | How do we keep an automated client from being mistaken for the person it works for? | Story 0171 (rédigée en français) |
| T04 | Paraphrase, français | Pourquoi la mise à jour de la synthèse du projet échouait-elle faute de réponse à temps du modèle ? | Story 0045 |
| T05 | Paraphrase, français | Quel composant conserve la clé personnelle du fournisseur IA, et lequel ne doit jamais la voir ? | Story 0166 |
| T06 | Sujets proches | Why did a bearer renewal end with the MCP server stopped and no replacement started? | Story 0246 ; proches : 0174, 0212, 0281 |
| T07 | Concurrence | What must a standalone DevLog distribution provide, as decided and in its first delivery? | Story 0293 et ADR-089 |
| T08 | Aucune preuve | Comment les congés de l'équipe sont-ils validés ? | Aucune Story |

## Points d'attention

- **P04, P08, T03, T05 :** un ADR répond aussi à la question. Seule la Story est mesurée.
- **T04 :** le document non numéroté `bugfix-llm-provider-timeout` traite un sujet voisin, mais
  il est hors du corpus.
- **T05 :** Story et question sont toutes deux en français ; elle teste la reformulation, pas le
  changement de langue.
- **N01 à N03, T08 :** absence de réponse vérifiée par recherche de mots dans les Stories et les
  ADR, sans relecture intégrale du corpus.
