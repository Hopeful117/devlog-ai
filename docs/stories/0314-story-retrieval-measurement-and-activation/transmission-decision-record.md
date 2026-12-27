# Story 0314 — Autorisation d'envoi des Stories au fournisseur

**Statut : UTILISÉ le 2026-12-27.** Signé le 2026-12-26 par le propriétaire du projet, pour une seule
mesure locale (phase B), maintenant terminée.
Réponses transcrites par l'agent : Q1 d'après sa vérification, Q2 à Q4, la signature et l'exécution
d'après sa confirmation explicite (« Je confirme tout »).

L'autorisation donnée pour les ADR (Story 0270) **ne couvre pas les Stories** (ADR-080, D20).

## Ce qui serait envoyé (phase B)

| Contenu | Révision | Quantité |
|---|---|---|
| Texte entier des `docs/stories/NNNN-*/story.md` | `a53625db` | 290 documents, 659 appels |
| Texte entier des `docs/decisions/ADR-NNN.md` | `a53625db` | 93 documents, 277 appels |
| Questions de mesure | jeux figés | 129, dont 12 nouvelles à valider en phase A |

- **Destinataire :** Google, API Gemini, modèle `gemini-embedding-2`, palier gratuit.
- **Plafond signé :** 1 100 appels, y compris les reprises.
- **Non envoyé :** code source, rapports d'implémentation, base DevLog, vraies questions d'utilisateur.

## Conditions du fournisseur

Lues le 2026-12-26 sur la [page publique](https://aistudio.google.com/docs/terms), en vigueur depuis
le 2026-03-23. Relues le jour de la signature : même version.

- Sur le palier gratuit, Google peut utiliser les contenus pour améliorer ses produits.
- Des personnes peuvent les lire.
- Google demande de ne pas y envoyer d'informations sensibles, confidentielles ou personnelles.
- Une clause particulière vise l'Espace économique européen, la Suisse et le Royaume-Uni. Son
  interprétation revient au propriétaire ; l'agent ne donne pas d'avis juridique.

Un envoi ne peut pas être annulé.

**À noter :** le dépôt GitHub est public et contient déjà ces Stories et ces ADR à cette révision
(vérifié le 2026-12-26). L'envoi ne révèle donc pas de texte resté privé. Seules les nouvelles
questions de mesure ne sont pas encore publiées.

## Réponses du propriétaire

**Q1 — Facturation**

- [x] Aucun compte de facturation n'est lié au projet Google de la clé. Vérifié le : 2026-12-26
- [x] Le projet est toujours sur le palier gratuit.

**Q2 — Contenu**

- [x] J'accepte l'envoi du texte entier des Stories dans ces conditions.
- [x] J'accepte un nouvel envoi des ADR pour cette mesure.
- [x] J'accepte l'envoi des questions de mesure.
- [x] À ma connaissance, ces textes ne contiennent ni secret, ni donnée personnelle, ni information
      confidentielle d'un tiers. Le contrôle automatique n'a rien trouvé, mais il ne reconnaît que
      quelques formats.

**Q3 — Clause régionale**

- [x] L'usage reste interne, comme pour la Story 0270, et j'assume cette interprétation.

**Q4 — Quota**

- [x] La limite journalière est inconnue. J'accepte que la mesure s'étale sur trois jours au plus.

## Portée

- Cette signature vaut pour **une seule mesure locale** (phase B).
- Elle ne couvre pas l'indexation sur l'installation (phase C), ni l'envoi automatique des Stories
  modifiées lors des imports suivants. Une autorisation complémentaire sera demandée.
- L'exécution demande en plus un accord explicite le jour même.

## Signature

- Signé par : Ludovic Brot
- Date : 2026-12-26

## Utilisation

Autorisation **épuisée le 2026-12-27** : la mesure est terminée, avec 1 066 appels sur 1 100
([rapport](measurement-report.md)). Tout nouvel envoi demande une nouvelle autorisation :
l'outil de mesure refuse désormais ce document.

## Autorisation d'exécution

- Donnée par : Ludovic Brot
- Date : 2026-12-26
