# French (Canada) terminology sources

X-02-T01 · Phase 6 (French Language) · used by the glossary `docs/i18n/glossary_fr-CA.csv`
(X-02-T02), the fr-CA glossary lint (`i18n/glossary_forbidden_fr-CA.toml`, X-02-T04) and every
French catalogue, email and PDF of X-02.

## How the sources are used

- **Order of authority.** For a statutory label (a tax line, a payroll deduction, a slip box, a
  form name) the publication of the authority that owns the form wins: the Canada Revenue Agency
  (CRA) for federal taxes and payroll, Revenu Québec (RQ) for QST, QPP, QPIP and the RL-1. For
  general accounting and software vocabulary: the Office québécois de la langue française (OQLF,
  *Grand dictionnaire terminologique* and *Banque de dépannage linguistique*), then TERMIUM Plus
  (Translation Bureau), then the CPA Canada Handbook French terms. The client's glossary reviewer
  (Agreement 9.1(e)) has the final say and records decisions in the glossary's `status` column.
- **No copied text.** The glossary is an original compilation: each row is a term pair with a
  definition written for Numo9; the `source` column names the publication where the French term
  is used, so a reviewer can check it. No guide text is reproduced.
- **Editions.** The edition is the one in force on the date consulted below. Government guides are
  revised yearly (payroll in January and sometimes July); the revision code printed on the cover
  of each PDF (e.g. `RC4022(F) Rév. 25`) is recorded at the review session (X-02-T03) and checked
  again before each January payroll release.

## Sources

Consulted: 2026-12 (drafting); to re-check at each review session. Links are the publishers'
canonical pages; they were not fetched from the build environment (no network) — the reviewer
confirms them with the revision codes at X-02-T03.

| # | Source (French title) | Publisher | Code / edition | Link | Used for |
|---|---|---|---|---|---|
| S1 | *Renseignements généraux sur la TPS/TVH pour les inscrits* | CRA (ARC) | RC4022(F), edition in force 2026 | https://www.canada.ca/fr/agence-revenu/services/formulaires-publications/publications/rc4022.html | TPS/TVH, inscrit, CTI, fournitures taxables / détaxées / exonérées, lignes de la déclaration (101, 103, 105, 106, 108, 109, 111, 113, 114, 115) |
| S2 | *Guide de l'employeur — Les retenues sur la paie et les versements* | CRA (ARC) | T4001(F), edition in force 2026 | https://www.canada.ca/fr/agence-revenu/services/formulaires-publications/publications/t4001.html | retenues à la source, versements, RPC, AE, avantages imposables, versement PD7A |
| S3 | *Formules de calcul des retenues sur la paie* | CRA (ARC) | T4127(F), edition effective 2026-01-01 (and July update when published) | https://www.canada.ca/fr/agence-revenu/services/formulaires-publications/retenues-paie/t4127-formules-calcul-retenues-paie.html | RPC2, gains ouvrant droit à pension, exemption de base, crédits d'impôt, impôt fédéral / provincial |
| S4 | *Guide pour les petites entreprises* (GST/HST small business) | CRA (ARC) | RC4110(F)-related small business pages, edition in force 2026 | https://www.canada.ca/fr/agence-revenu/services/formulaires-publications/publications/rc4110.html | petit fournisseur, inscription, période de déclaration |
| S5 | *Déclaration de la TPS/TVH et de la TVQ* (working copy) | Revenu Québec | FPZ-500, edition in force 2026 | https://www.revenuquebec.ca/fr/services-en-ligne/formulaires-et-publications/details-courant/fpz-500/ | TVQ, RTI, lignes 201–213 de la déclaration TVQ, inscrit au fichier de la TVQ |
| S6 | *Guide du relevé 1 — Revenus d'emploi et revenus divers* | Revenu Québec | RL-1.G, edition for the 2026 tax year | https://www.revenuquebec.ca/fr/services-en-ligne/formulaires-et-publications/details-courant/rl-1.g/ | relevé 1, cases A à W, sommaire des retenues et des cotisations de l'employeur (RLZ-1.S) |
| S7 | *Guide de l'employeur — Retenues à la source et cotisations* | Revenu Québec | TP-1015.G, edition in force 2026 | https://www.revenuquebec.ca/fr/services-en-ligne/formulaires-et-publications/details-courant/tp-1015.g/ | RRQ, RRQ2, RQAP, FSS, CNESST, impôt du Québec |
| S8 | *Déclarer les revenus d'emploi sur le feuillet T4* / *Guide T4* | CRA (ARC) | RC4120(F), edition for the 2026 tax year | https://www.canada.ca/fr/agence-revenu/services/formulaires-publications/publications/rc4120.html | feuillet T4, sommaire T4, cases 14–57 |
| S9 | *Guide T4A* / *Guide T5* | CRA (ARC) | RC4157(F), T4015(F), editions for the 2026 tax year | https://www.canada.ca/fr/agence-revenu/services/formulaires-publications/publications/rc4157.html | feuillets T4A et T5, sommaires |
| S10 | *Guide de la déduction pour amortissement* (DPA) in *Revenus d'entreprise ou de profession libérale* | CRA (ARC) | T4002(F), edition for the 2026 tax year | https://www.canada.ca/fr/agence-revenu/services/formulaires-publications/publications/t4002.html | DPA, catégorie, FNACC, règle de la demi-année, récupération, perte finale |
| S11 | *Index général des renseignements financiers (IGRF)* | CRA (ARC) | RC4088(F), edition in force 2026 | https://www.canada.ca/fr/agence-revenu/services/formulaires-publications/publications/rc4088.html | IGRF, codes de l'état des résultats et du bilan |
| S12 | *Relevé d'emploi* (RE) — guide de l'employeur | Service Canada | ROE guide, edition in force 2026 | https://www.canada.ca/fr/emploi-developpement-social/programmes/assurance-emploi/ae-liste/rapports/releve-emploi.html | relevé d'emploi, gains assurables, codes de motif |
| S13 | TERMIUM Plus® | Bureau de la traduction (Translation Bureau), Government of Canada | online database, consulted 2026-12 | https://www.btb.termiumplus.gc.ca/ | general accounting, finance, inventory, IT and SaaS terms |
| S14 | *Grand dictionnaire terminologique* (GDT) | Office québécois de la langue française | online database, consulted 2026-12 | https://vitrinelinguistique.oqlf.gouv.qc.ca/ | courriel, logiciel-service, infonuagique, soumission, tableau de bord, abonnement |
| S15 | *Banque de dépannage linguistique* (BDL) — typographie | Office québécois de la langue française | online, consulted 2026-12 | https://vitrinelinguistique.oqlf.gouv.qc.ca/index.php?id=21227 | espaces insécables (`:` `;` `?` `!` `%` `$`), guillemets « », majuscules, abréviations (n°, M., Mme) |
| S16 | *Le guide du rédacteur* | Bureau de la traduction | online edition, consulted 2026-12 | https://www.noslangues-ourlanguages.gc.ca/fr/redac-guide | typographie, dates (7 novembre 2026), heures (16 h 33), montants (1 234,56 $) |
| S17 | *Manuel de CPA Canada* — Normes canadiennes de missions de services connexes (NCSC 4200), Normes canadiennes de missions d'examen (NCME 2400) | CPA Canada | edition in force 2026 (licensed — terms only) | https://www.cpacanada.ca/fr | mission de compilation, avis au lecteur (historique), mission d'examen, NCECF |
| S18 | Charte de la langue française (as amended by Loi 96) | Gouvernement du Québec | RLRQ c. C-11, version in force 2026 | https://www.legisquebec.gouv.qc.ca/fr/document/lc/C-11 | French documents for Quebec contacts (factures, bons de commande, conditions) |

## Conventions taken from these sources

- **Amounts and numbers** (S15, S16): `1 234,56 $` — no-break space as the thousands separator
  and before `$` and `%`; negative amounts in parentheses in statements: `(1 234,56 $)`.
- **Dates and times** (S16): `2026-11-07` (numeric, ISO) or `7 novembre 2026` (long, no capital
  on the month); times `16 h 33`, `9 h`.
- **Punctuation** (S15): a no-break space (U+00A0) before `:` and inside French quotation
  marks `« »`. **No space before `;` `?` `!`**: the BDL accepts both forms, and Quebec usage
  (and Numo9's house style) is no space, as in « Des questions? ». The typographic apostrophe
  `’` is used in text. In ICU messages an ASCII `'` quotes `{` and `}`, so it is never used
  there as an apostrophe. `backend/tools/fr_qa.py` checks and fixes these rules (X-02-T47).
- **Capitals** (S15): only the first word of a title, heading or button label (*État des
  résultats*, *Nouvelle facture*), not every word as in English.
- **Statutory abbreviations** (S1–S9): TPS, TVH, TVQ, CTI, RTI, RPC, RPC2, RRQ, RRQ2, AE, RQAP,
  NE (numéro d'entreprise), DPA, FNACC, IGRF — never translated into another form, never
  expanded where the form uses the abbreviation.

## Open questions (defaults applied until the review session)

From the Phase 6 plan §1.4, to confirm with the client's reviewer at X-02-T03:

| Term | Default | Alternatives |
|---|---|---|
| organisation | *organisation* | *entreprise* |
| package | *forfait* | *offre*, *ensemble* |
| founding offer | *offre fondatrice* | *offre de lancement* |
| demo | *démo* | *démonstration* |
| quote | *soumission* (Quebec usage, GDT) | *devis* (France, OQLF accepts) |
| Quebec contacts default to French | yes (organisation toggle on) | no |
