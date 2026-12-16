# L'application Numo9 pour les propriétaires

Y-02-T54 · [English version](owner-guide.md)

L'application Numo9 pour iPhone et Android met votre entreprise dans votre poche : les soldes
bancaires du jour, ce qui est à traiter, les factures et leurs révisions, les reçus à saisir, les
factures fournisseurs et les notes de frais à approuver, et ce que vous devez en taxes. C'est le
même Numo9 que le site Web — mêmes organisations, mêmes chiffres, mêmes statuts — et l'application
affiche ce que comprend votre forfait et ce que votre rôle permet. Ce guide s'adresse aux
**propriétaires d'organisation, aux administrateurs et aux rôles Ventes et Achats**. Les employés
ont leur propre guide : [L'application Numo9 pour les employés](employee-guide.fr.md).

!!! info "Captures d'écran"
    Les encadrés **Capture d'écran à prendre** énumèrent les images à ajouter avant la publication
    (prises sur un simulateur iPhone, organisation de démonstration, en anglais et en français).
    Ce sont des espaces réservés.

## L'application a besoin d'une connexion

Numo9 affiche toujours les chiffres **les plus récents** de votre organisation; l'application
fonctionne donc quand votre téléphone est en ligne. Quand la connexion tombe :

- chaque onglet affiche **Vous êtes hors ligne**, avec le nombre d'éléments en attente d'envoi et
  **Réessayer**;
- les derniers chiffres consultés restent à l'écran avec « Mis à jour à 10 h 42 », pour que vous
  sachiez de quand ils datent;
- les photos de reçus, les téléversements et les brouillons déjà soumis sont **gardés sur le
  téléphone** et envoyés une seule fois, d'eux-mêmes, au retour de la connexion (Saisie ›
  Téléversements › **Tout voir** ouvre **En attente d'envoi**, où vous pouvez relancer ou
  supprimer un élément);
- tout ce qui modifie vos livres — **approuver, envoyer, inscrire un paiement, enregistrer une
  révision** — attend une connexion : ces boutons indiquent **Connexion requise** et rien n'est
  mis en file d'attente.

Un PDF enregistré sur le téléphone s'ouvre quand même sans connexion.

!!! note "Capture d'écran à prendre — O-01 Vous êtes hors ligne"
    Onglet Accueil en mode Avion : l'écran « Vous êtes hors ligne » avec « 2 éléments en
    attente d'envoi » et **Réessayer**.

## Se connecter et déverrouiller

1. Ouvrez Numo9 et connectez-vous avec **le courriel et le mot de passe que vous utilisez sur
   numo9.ca**.
2. Si l'authentification à deux facteurs est activée, entrez le code à 6 chiffres de votre
   application d'authentification (il se remplit seul quand le téléphone le propose), ou touchez
   **Utiliser plutôt un code de récupération**.
3. La première fois, Numo9 demande **Utiliser Face ID la prochaine fois?** (empreinte digitale ou
   reconnaissance faciale sur Android). Choisissez **Utiliser Face ID** pour déverrouiller
   l'application avec votre visage ou votre doigt, ou **Plus tard**.

Avec le déverrouillage biométrique, Numo9 se verrouille à l'ouverture et après 5 minutes en
arrière-plan (réglable à 1 ou 15 minutes dans Plus › Paramètres › **Verrouillage de
l'application**). Pour déverrouiller, regardez le téléphone ou touchez le capteur; **Utiliser votre
mot de passe** est toujours offert. Si vous ajoutez ou retirez un visage ou une empreinte sur le
téléphone, Numo9 demande une fois votre mot de passe Numo9, puis propose de nouveau la biométrie.

Mot de passe oublié? **Mot de passe oublié?** ouvre numo9.ca dans votre navigateur.

!!! note "Capture d'écran à prendre — O-02 Connexion, O-03 Utiliser Face ID la prochaine fois?, O-04 Numo9 est verrouillé"

## Vos organisations

Le nom en haut de chaque onglet est l'organisation dans laquelle vous travaillez. Touchez-le pour
**Changer d'organisation** : chacune affiche votre rôle et, s'il y a lieu, une étiquette —
**Démo**, **Essai**, **Fondatrice**, **Paiement en retard**, **Lecture seule**. Au-delà de sept
organisations, une zone de recherche apparaît. **Se déconnecter** se trouve au bas de la liste.

Changer d'organisation vous amène à son Accueil. Rien de l'organisation précédente ne reste à
l'écran. Un lien ou une notification visant une autre organisation demande d'abord **Passer à
<organisation>?**

Si vous êtes à la fois propriétaire et employé de l'organisation, l'en-tête offre aussi un
**sélecteur de rôle** : **Vue propriétaire** (Accueil, Ventes, Saisie, Approbations, Plus) ou
**Vue employé** (Accueil, Paie, Demandes, Temps). Numo9 retient votre choix pour chaque
organisation.

!!! note "Capture d'écran à prendre — O-05 Changer d'organisation (trois organisations, dont une en lecture seule)"

## Accueil et À traiter

L'Accueil résume votre entreprise :

| Carte | Contenu |
|---|---|
| **Soldes bancaires** | Chaque compte bancaire, d'encaisse et de carte avec son solde du jour, et l'encaisse totale. Un compte sous zéro est marqué **Négatif** — touchez-le pour savoir pourquoi |
| **À traiter** | Ce qui vous attend maintenant : factures fournisseurs et notes de frais à approuver, taxes bientôt dues, factures révisées, reçus à vérifier. **Voir les …** ouvre la liste complète |
| **Entrées et sorties d'argent** | Six mois d'entrées et de sorties; touchez un mois pour ses chiffres |
| **Factures à recevoir** | Ce que vos clients vous doivent, et la part en retard |
| **Factures fournisseurs à payer** | Ce que vous devez aux fournisseurs, par date d'échéance |
| **Taxes à payer** | Le prochain paiement de TPS/TVH, de TVQ, de retenues à la source ou d'acompte, avec son compte à rebours |
| **Prêts** | Les soldes et le prochain paiement |
| **Meilleurs articles par marge** | Vos meilleurs articles de la période (avec Stocks) |

Glissez vers le bas pour actualiser. Une carte que votre forfait ne comprend pas indique le
produit auquel elle appartient.

Dans **À traiter**, balayez une ligne **vers la droite** pour agir (facture fournisseur ou note de
frais : l'ouvrir pour l'approuver) et **vers la gauche** pour **Reporter d'un jour**. Les
utilisateurs d'un lecteur d'écran trouvent les deux mêmes choix dans les actions de la ligne.

!!! note "Capture d'écran à prendre — O-06 Accueil (haut), O-07 Liste À traiter avec un balayage en cours"

## Banque : soldes, dépenses et encaissements

À l'Accueil, **Tous les comptes** sur la carte Soldes bancaires ouvre **Banque** : vos comptes.
Touchez-en un pour ses opérations, de la plus récente à la plus ancienne; touchez une opération
pour son détail (contact, taxes, écriture comptabilisée, rapprochement).

Pour inscrire de l'argent sorti d'un compte ou reçu dans un compte sans flux bancaire :

1. Onglet Saisie › **Dépenser de l'argent** ou **Recevoir de l'argent** (aussi à l'écran Banque).
2. Choisissez le **compte bancaire ou d'encaisse**, le **compte** visé (charges ou produits), le
   contact, et entrez le **montant, taxes comprises**.
3. Numo9 suggère la **taxe** pour ce compte et ce contact — changez-la si elle ne s'applique pas.
4. Ajoutez les photos des reçus si vous les avez, puis **Inscrire** et confirmez. L'opération est
   comptabilisée immédiatement; vous pourrez l'annuler plus tard sur le Web.

Si le paiement fait passer un compte sous zéro, Numo9 vous le dit avant l'inscription. L'encaisse
ne peut pas être négative : inscrivez qui l'a financée, ou choisissez un autre compte. Pour les
autres comptes, une raison pourrait vous être demandée; elle est conservée avec l'opération.
Voir [Why Numo9 stops negative cash](../user-guide/negative-cash.md) (en anglais).

!!! note "Capture d'écran à prendre — O-08 Comptes bancaires avec un compte Négatif, O-09 Dépenser de l'argent avec la taxe suggérée"

## Ventes : factures, soumissions et clients

L'onglet **Ventes** compte trois parties : **Factures**, **Soumissions** et **Clients**.

### La liste des factures

Les filtres **Toutes, Brouillons, En attente de paiement, En retard, Payées, Révisées** affichent
les mêmes nombres que le site Web. Cherchez par numéro (101 ou 101-1), client, référence ou
montant. Une facture révisée affiche **Révisée · 101-1**.

### Une facture

La facture affiche son numéro, son statut, le client, les dates, les lignes, les taxes, le total,
le montant dû, les paiements et l'activité. Les actions au bas de l'écran sont **Envoyer**,
**Modifier** et **Plus** (Voir le PDF, Partager le lien de paiement, Envoyer un rappel).

- **Révisions.** Modifier une facture approuvée ne l'écrase jamais : **Modifier** crée la révision
  suivante (101-1, 101-2…). Indiquez le **motif du changement**; Numo9 affiche l'effet sur les
  comptes clients et les taxes avant que vous touchiez **Enregistrer 101-1**. L'original reste
  consultable, marqué comme remplacé. **Historique des révisions** énumère chaque révision et ce
  qui a changé. Un lien ou une notification visant une révision antérieure ouvre la révision en
  vigueur avec « Mise à jour : 101-2 ». Voir [Revising an invoice](../user-guide/revising-invoices.md)
  (en anglais).
- **Envoyer.** Pour un brouillon, **Approuver et envoyer la facture** l'approuve (elle reçoit son
  numéro) et envoie par courriel le PDF de la révision en vigueur avec un lien pour la consulter et
  la payer. Choisissez la langue du courriel.
- **Lien de paiement.** **Partager le lien de paiement** affiche le lien et son code QR; il ouvre
  toujours la révision en vigueur. Les paiements en ligne doivent d'abord être configurés sur le
  Web. Voir [Pay links on invoices](../user-guide/pay-links-on-invoices.md) (en anglais).
- **Rappel.** **Envoyer un rappel** présente d'abord un aperçu du courriel; Numo9 indique pourquoi
  quand un rappel ne peut pas partir (suspendu, facture contestée, rien à payer).
- **PDF.** **Voir le PDF** › **Enregistrer sur ce téléphone**, puis **Ouvrir le PDF** ou
  **Partager le PDF**. Un PDF enregistré s'ouvre sans connexion. Le PDF d'une révision remplacée
  porte le filigrane « Remplacée ».

### Nouvelle facture

**Nouvelle facture** : choisissez le client (ou ajoutez-en un — sa province détermine la TPS/TVH),
ajoutez les lignes (description ou article, quantité, prix, taxe) et suivez les totaux calculés
par le serveur. **Enregistrer le brouillon** l'enregistre; sans connexion, le brouillon est gardé
sur le téléphone et envoyé dès le retour de la connexion.

### Soumissions et clients

**Soumissions** énumère vos soumissions avec les statuts du site Web (consultation seulement sur
le téléphone). **Clients** : cherchez par nom, numéro, courriel ou numéro d'entreprise; la fiche
d'un client affiche le solde dû et la part en retard (les mêmes que le rapport chronologique des
comptes clients), les coordonnées, **Nouvelle facture** et **Partager le relevé**.

!!! note "Capture d'écran à prendre — O-10 Liste des factures (filtre Révisées), O-11 Facture 101-1 avec l'historique des révisions, O-12 Réviser la facture avec le motif, O-13 Lien de paiement avec code QR, O-14 Totaux d'une nouvelle facture"

## Saisie : reçus et factures fournisseurs

L'onglet **Saisie** est au milieu de la barre d'onglets, à une touche de partout :

- **Photo** — l'appareil photo détecte les bords du reçu; **Prendre la photo**, puis utilisez-la
  ou **Reprendre**.
- **Importer un PDF ou une image** — depuis Fichiers, une pièce jointe de courriel ou vos photos
  (PDF et images de 25 Mo ou moins). Vous pouvez aussi partager un fichier vers Numo9 depuis une
  autre application.
- **Dépenser de l'argent** / **Recevoir de l'argent** — voir Banque ci-dessus.

Les téléversements affichent leur progression : **Téléversement en cours**, **Téléversé — lecture
en cours**, **Téléversement impossible** avec la raison et **Réessayer**. Numo9 lit le fournisseur,
la date, le total et les taxes. Ouvrez une saisie pour la **vérifier** : les champs dont Numo9 est
moins sûr sont mis en évidence avec leur niveau de confiance — comparez chacun avec le reçu,
corrigez-le ou confirmez-le avec **C'est exact**. Puis **Créer la facture fournisseur en
brouillon**, **Créer la note de frais en brouillon**, ou **Joindre le reçu** à une facture
fournisseur existante. Rien n'est comptabilisé : Numo9 crée un brouillon avec le reçu joint. Si le
reçu ressemble à un reçu déjà envoyé, Numo9 vous le signale avant de créer quoi que ce soit. Voir
[Receipt and bill capture](../user-guide/receipt-and-bill-capture.md) (en anglais).

!!! note "Capture d'écran à prendre — O-15 Saisie avec un téléversement en cours, O-16 Appareil photo avec bords détectés, O-17 Vérification avec deux champs à faible confiance"

## Approbations

L'onglet **Approbations** énumère les **Factures fournisseurs** et les **Notes de frais** qui vous
attendent, chacune avec son montant, son échéance et des étiquettes : **Dans votre limite de
5 000,00 $**, **Au-delà de votre limite**, **BC 1042 : concorde / écart**, **Doublon possible**,
nombre de reçus.

Ouvrez-en une pour voir ses lignes, ses comptes, ses taxes, le rapprochement avec le bon de
commande, les pièces jointes (les photos s'affichent en plein écran et se zooment) et
l'historique. Ensuite :

- **Approuver** — la confirmation rappelle le fournisseur (ou l'employé) et le montant. Approuver
  une facture fournisseur la comptabilise et elle passe à « En attente de paiement »; approuver
  une note de frais crée le remboursement dû à l'employé.
- **Refuser** — indiquez pourquoi; une facture fournisseur retourne en brouillon à la personne qui
  l'a saisie, et l'employé voit votre motif et peut corriger et soumettre de nouveau sa note de
  frais.

Numo9 vous dit quand vous ne pouvez pas approuver : au-delà de votre limite d'approbation (et qui
le peut), votre propre facture ou note de frais (quelqu'un d'autre doit l'approuver), acheminée
vers d'autres approbateurs. L'approbation exige une connexion pour que tout le monde voie les
mêmes chiffres.

!!! note "Capture d'écran à prendre — O-18 Onglet Approbations (Factures fournisseurs), O-19 Facture fournisseur avec rapprochement du BC et confirmation d'approbation"

## Taxes

Plus › **Paiements fiscaux** affiche ce que vous devez par inscription (TPS/TVH, TVQ, retenues à
la source, acomptes d'impôt des sociétés), chacun avec sa période, son montant et **Échéance dans
5 jours** ou **En retard de 3 jours**. Onglets : **À payer**, **Planifiés**, **En cours**,
**Payés**. Un paiement affiche son statut, son numéro de confirmation et son historique.

Le paiement se fait sur le site Web : **Payer sur le Web** ouvre la révision du paiement sur
numo9.ca, où les paiements sont confirmés. Voir [Pay your taxes from Numo9](../user-guide/pay-your-taxes.md)
(en anglais).

!!! note "Capture d'écran à prendre — O-20 Paiements fiscaux (À payer), O-21 Un paiement confirmé avec son numéro de confirmation"

## Abonnement

Plus › **Abonnement** affiche votre forfait, ses produits, la date de renouvellement (ou de fin
d'essai), un changement à venir et l'insigne **Membre fondateur** s'il y a lieu. **Ce que comprend
mon forfait** énumère chaque fonctionnalité, produit par produit, avec une marque là où votre
forfait la comprend; cherchez-y par mot (« rappel », « approuver », « paie »).

Votre abonnement est géré par le propriétaire de votre organisation **sur le site Web de Numo9**;
l'application ne vend ni ne change de forfait. Quand une fonctionnalité n'est pas comprise dans
votre forfait, l'application nomme le produit qui la comprend.

Si un paiement a échoué, une bannière indique le nombre de jours qui restent avant que
l'organisation passe en lecture seule. Une organisation en **lecture seule** reste entièrement
consultable; les boutons qui la modifieraient sont désactivés.

!!! note "Capture d'écran à prendre — O-22 Abonnement, O-23 Ce que comprend mon forfait"

## Prêts

Plus › **Prêts** : chaque prêt avec son solde (le même que le compte du prêt dans vos livres), son
taux, le prochain paiement, les intérêts de l'exercice et la part du capital remboursée. Ouvrez un
prêt pour son **tableau d'amortissement** — chaque paiement réparti entre capital et intérêts, avec
le solde après — et les intérêts totaux sur la durée. Une marge de crédit n'a pas de tableau. Voir
[Loans](../user-guide/loans.md) (en anglais).

!!! note "Capture d'écran à prendre — O-24 Carte d'un prêt et tableau d'amortissement"

## Stocks

Avec le produit Stocks :

- Plus › **Meilleurs vendeurs** classe vos articles par **quantité, revenus ou marge** pour une
  période (ce mois-ci, ce trimestre, 12 derniers mois…), avec le mouvement depuis la période
  précédente et la tendance sur 12 mois. Voir
  [Which products make money?](../user-guide/which-products-make-money.md) (en anglais).
- Plus › **Suggestions de réapprovisionnement** énumère, par fournisseur, les articles à leur point
  de commande ou en deçà, avec la quantité à commander. **Créer un bon de commande brouillon** crée
  un bon de commande brouillon par fournisseur; rien n'est envoyé au fournisseur — révisez-le et
  envoyez-le sur le site Web. Voir
  [Reorder points and suggestions](../user-guide/reorder-and-stock-takes.md) (en anglais).

!!! note "Capture d'écran à prendre — O-25 Meilleurs vendeurs par marge, O-26 Suggestions de réapprovisionnement"

## Notifications

La cloche en haut indique le nombre de notifications non lues. Touchez-en une pour ouvrir ce
qu'elle concerne — dans l'application quand elle a cet écran, sinon sur le site Web. **Tout
marquer comme lu** remet le compte à zéro.

Numo9 demande l'autorisation d'envoyer des notifications après votre première approbation ou
saisie, jamais au premier lancement. Plus › Paramètres › **Types de notifications** active ou
désactive les notifications poussées par type sur ce téléphone (les notifications de sécurité
restent toujours actives). **Afficher les montants sur l'écran verrouillé** est désactivé par
défaut : les notifications affichent ••• au lieu des montants quand le téléphone est verrouillé.

!!! note "Capture d'écran à prendre — O-27 Liste des notifications, O-28 Types de notifications"

## Recherche

La loupe en haut cherche dans toute l'organisation : écritures par libellé, comptes par code,
contacts, factures (101 ou 101-1), factures fournisseurs, paramètres. Les résultats sont groupés;
vos recherches récentes sont gardées sur ce téléphone. Un résultat que votre forfait ne comprend
pas l'indique. La recherche nécessite une connexion.

!!! note "Capture d'écran à prendre — O-29 Résultats de recherche pour « cedar »"

## Paramètres

Plus › **Paramètres** :

| Paramètre | Effet |
|---|---|
| **Langue** | Anglais ou français; s'applique aussi à vos courriels et au site Web |
| **Verrouillage de l'application** | Déverrouillage biométrique activé ou non, et après combien de temps Numo9 le redemande (1, 5 ou 15 minutes) |
| **Mode confidentialité** | Masque les montants sur tous les écrans; touchez un montant longuement pour l'afficher quelques secondes |
| **Afficher les montants sur l'écran verrouillé** | Montants dans les notifications quand le téléphone est verrouillé |
| **Types de notifications** | Notifications poussées par type |
| **Joindre le soutien**, **Politique de confidentialité** | S'ouvrent dans votre navigateur |
| **Se déconnecter** | Déconnecte ce téléphone et en retire les données de Numo9 |
| **Se déconnecter de tous les appareils** | Met fin à vos sessions de l'application Numo9 sur tous les téléphones et tablettes |
| **Supprimer mon compte** | Demande au soutien de Numo9 de supprimer votre compte; les dossiers qu'une organisation doit conserver selon la loi restent dans celle-ci |

Numo9 masque son écran dans le sélecteur d'applications et bloque les captures d'écran des écrans
sensibles.

!!! note "Capture d'écran à prendre — O-30 Paramètres"

## Accessibilité

Numo9 fonctionne avec VoiceOver et TalkBack, suit la taille du texte de votre téléphone jusqu'à
200 %, lit les montants en toutes lettres et arrête les animations quand votre téléphone demande de
réduire les animations. Chaque balayage a un bouton ou une action de lecteur d'écran qui fait la
même chose.
