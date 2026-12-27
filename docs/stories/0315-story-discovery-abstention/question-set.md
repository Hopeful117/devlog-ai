# Questions de mesure — Story 0315

**Statut : `OWNER_VALIDATED` — validé par le propriétaire du projet le 2026-12-27, avant tout appel réel.**
Les questions sont figées. Toute modification impose une nouvelle version.

- **Révision des documents :** `a53625db`, comme pour les Stories 0311 et 0314.
- **Construction :** écrites après avoir fixé la règle et sa valeur (0,01), en lisant les Stories et par
  recherche de texte simple. Aucune recherche classée n'a été lancée sur ces questions.
- **Contenu :** 40 questions, dont 12 en français. Aucune n'attend une Story déjà attendue dans les jeux 0311 et 0314.
- **Biais connu :** l'agent a écrit les questions et le système. Votre validation est le seul regard indépendant.
- **Transcription :** `ai-engine/evaluations/scenarios/story-0315-story-abstention-v1/manifest.json`.

## Sans réponse, proches du projet (12)

Pour chacune, l'agent a cherché ces mots dans toutes les Stories de la révision, sans tenir compte des
majuscules. Aucune Story ne traite le sujet ; les rares occurrences parlent d'autre chose.

| ID | Question | Mots cherchés |
|---|---|---|
| A01 | How do I export the project memory to a Notion workspace? | Notion |
| A02 | Can DevLog analyse a Subversion or Mercurial repository instead of Git? | Subversion, Mercurial, svn |
| A03 | Which mobile app lets me approve proposals from my phone? | phone, mobile app, smartphone |
| A04 | Comment fusionner deux projets DevLog en un seul ? | merge projects, fusion de projets |
| A05 | Which Jira fields are copied when an Engineering Story is registered? | Jira, Trello, Linear |
| A06 | Comment changer la langue de l'interface web ? | i18n, internationalization, multilingual, translation |
| A07 | How does DevLog rank developers by productivity? | productivity, velocity, developer score |
| A08 | How does DevLog send a weekly summary to a Slack channel? | Slack, Teams |
| A09 | Où activer le thème sombre du tableau de bord ? | dark mode, dark theme, thème sombre |
| A10 | How do I download an Engineering Story as a PDF file? | PDF |
| A11 | Can I dictate a project note with my voice? | voice, vocal |
| A12 | Comment inviter un collègue par courriel à rejoindre un projet ? | invit*, courriel, e-mail |

## Sans réponse, autre sujet (8)

| ID | Question |
|---|---|
| B01 | What is the refund policy for a cancelled train ticket? |
| B02 | How much water does a tomato plant need in summer? |
| B03 | Quel est le montant de la prime de Noël des salariés ? |
| B04 | Which medical exams are required before running a marathon? |
| B05 | Comment réserver une salle de réunion au troisième étage ? |
| B06 | How are warehouse robots charged overnight? |
| B07 | Who approves travel expenses above a thousand euros? |
| B08 | Quel vin servir avec un plat de poisson ? |

## Formulées autrement que la Story (10)

| ID | Question | Story attendue |
|---|---|---|
| C01 | Why did a mistyped address used to look like a crash of the server? | [0007](../0007-standardize-api-errors/story.md) |
| C02 | Pourquoi fallait-il fabriquer soi-même un code d'identification pour approuver une suggestion ? | [0046](../0046-decouple-manual-validation-ux-from-technical-reviewer-uuid/story.md) |
| C03 | How can I retire an outdated note without leaving the upkeep screen? | [0069](../0069-stale-human-context-archive-action/story.md) |
| C04 | Why could two identical runs keep a different set of facts? | [0107](../0107-deterministic-cross-analysis-fact-ranking/story.md) |
| C05 | Puis-je utiliser l'abonnement que je paie déjà à un service de conversation au lieu d'acheter un accès séparé ? | [0160](../0160-sign-in-with-chatgpt-provider/story.md) |
| C06 | Pourquoi l'assistant recevait-il le nom des fichiers demandés sans ce qu'ils contiennent ? | [0243](../0243-requested-evidence-content-delivery/story.md) |
| C07 | Is there a version of the assistant panel for people who only work in a text console? | [0255](../0255-opencode-companion-native-tui/story.md) |
| C08 | Can the service that turns text into numbers come from another vendor than the one that writes the answers? | [0262](../0262-independent-embedding-provider-configuration/story.md) |
| C09 | What stops the program from hammering a vendor that has already said no more for today? | [0267](../0267-durable-embedding-quota-suspension/story.md) |
| C10 | What does someone with view-only permission see instead of the edit buttons? | [0310](../0310-reader-write-actions-in-web-interface/story.md) |

## Vocabulaire proche (5)

| ID | Question | Story attendue |
|---|---|---|
| D01 | How does DevLog check whether the latest Project Understanding still matches the current repository revision? | [0021](../0021-deterministic-project-freshness/story.md) |
| D02 | How does the corrective retry handle unknown supportingFactIds in Engineering Event proposals? | [0094](../0094-harden-engineering-event-grounding/story.md) |
| D03 | How does PostgreSQL full-text search improve lexical recall on Insights, Stories and Decisions? | [0201](../0201-lexical-fulltext-search/story.md) |
| D04 | How are abstention correctness and confidence calibration evaluated? | [0222](../0222-abstention-confidence-calibration/story.md) |
| D05 | Comment récupérer le runtime MCP local après une défaillance de son processus enfant ? | [0281](../0281-mcp-runtime-recovery/story.md) |

## Plusieurs Stories semblables (5)

Quand deux Stories répondent, l'une ou l'autre est acceptée.

| ID | Question | Story attendue | Voisines |
|---|---|---|---|
| E01 | Which preparation and approval steps come before a bounded live evaluation started through MCP? | [0228](../0228-mcp-live-evaluation-preparation/story.md), [0229](../0229-mcp-live-evaluation-authorization/story.md) | 0221, 0236 |
| E02 | How did Core learn to resolve an authorized Story document so that an investigation can cite it? | [0230](../0230-core-citable-evidence-resolution-for-investigation/story.md), [0231](../0231-core-search-evidence-resolution-for-investigation/story.md) | 0184, 0257 |
| E03 | Who could read the artifacts, milestones and freshness of a project they had no access to? | [0308](../0308-project-content-read-access/story.md) | 0305, 0306, 0307, 0309 |
| E04 | Comment voir chaque appel d'outil MCP sur une seule ligne, avec son état et sa durée ? | [0185](../0185-mcp-activity-operation-lifecycle-view/story.md) | 0172, 0187 |
| E05 | How does the OpenCode side panel list the DevLog operations already visible in the current session? | [0253](../0253-opencode-companion-operation-history/story.md) | 0251, 0252 |

## Ce que le propriétaire a validé

1. Les 20 questions sans réponse n'ont vraiment pas de réponse dans les Stories.
2. Les Stories attendues sont les bonnes.
3. Les questions ressemblent à de vraies questions.
