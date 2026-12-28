# Story 0315 — Autorisation d'envoi des Stories au fournisseur

**Statut : UTILISÉ le 2026-12-28.** Signé le 2026-12-27 par le propriétaire du projet, pour une seule
mesure locale (phase B), maintenant terminée.
Réponses, signature et date transcrites par l'agent après sa confirmation explicite (« Je confirme et
signe »). Exécution autorisée le 2026-12-28 (« Oui, lance la mesure »). L'autorisation de la Story 0314
est épuisée et ne couvre pas cette mesure.

## Ce qui serait envoyé (phase B)

| Contenu | Révision | Quantité |
|---|---|---|
| Texte entier des `docs/stories/NNNN-*/story.md` | `a53625db` | 290 documents, 659 appels |
| Questions de mesure | [jeu figé](question-set.md) | 40 appels |

- **Destinataire :** Google, API Gemini, modèle `gemini-embedding-2`, palier gratuit.
- **Plafond à signer :** 750 appels, reprises comprises. Le plan en prévoit 699.
- **Non envoyé :** les ADR, le code source, la base DevLog et les vraies questions d'utilisateur.
- **Déjà envoyé :** ces mêmes Stories l'ont été les 26 et 27 décembre 2026, pour la Story 0314.

## Conditions du fournisseur

Lues le 2026-12-26 sur la [page publique](https://aistudio.google.com/docs/terms), en vigueur depuis le
2026-03-23. Relues le 2026-12-27, jour de la signature, et le 2026-12-28, jour de l'exécution : même version.

- Sur le palier gratuit, Google peut utiliser les contenus pour améliorer ses produits.
- Des personnes peuvent les lire. Google indique les détacher d'abord du compte, de la clé et du projet.
- Google demande de ne pas y envoyer d'informations sensibles, confidentielles ou personnelles.
- Pour l'Espace économique européen, la Suisse et le Royaume-Uni, la page contient deux règles :
  les conditions d'usage des données du palier payant s'appliquent aussi au palier gratuit ; et seuls
  les services payants sont permis pour mettre un « API Client » à disposition d'utilisateurs de ces
  régions. L'interprétation revient au propriétaire ; l'agent ne donne pas d'avis juridique.

Un envoi ne peut pas être annulé. Le dépôt GitHub est public et contient déjà ces Stories.

## Réponses du propriétaire

**Q1 — Facturation**

- [x] Aucun compte de facturation n'est lié au projet Google de la clé. Vérifié le : 2026-12-27
- [x] Le projet est toujours sur le palier gratuit.

**Q2 — Contenu**

- [x] J'accepte un nouvel envoi du texte entier des Stories dans ces conditions.
- [x] J'accepte l'envoi des 40 questions de mesure.
- [x] À ma connaissance, ces textes ne contiennent ni secret, ni donnée personnelle, ni information
      confidentielle d'un tiers.

**Q3 — Clause régionale**

- [x] L'usage reste interne, comme pour la Story 0314, et j'assume cette interprétation.

**Q4 — Quota**

- [x] Environ 1 000 appels par jour ont été acceptés pour la Story 0314. J'accepte que la mesure
      s'étale sur deux jours au plus si la limite est atteinte.

## Portée

- Cette signature vaut pour **une seule mesure locale** (phase B).
- Elle ne couvre ni l'indexation sur l'installation, ni aucun envoi ultérieur.
- L'exécution demande en plus un accord explicite le jour même.

## Signature

- Signé par : Ludovic Brot
- Date : 2026-12-27

## Utilisation

Autorisation **épuisée le 2026-12-28** : la mesure est terminée, avec 701 appels sur 750
([rapport](measurement-report.md)). Tout nouvel envoi demande une nouvelle autorisation :
l'outil de mesure refuse désormais ce document.

## Autorisation d'exécution

- Donnée par : Ludovic Brot
- Date : 2026-12-28
