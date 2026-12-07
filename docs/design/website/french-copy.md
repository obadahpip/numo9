# Website — French copy (X-03-T06)

The French (Canada) copy of the public website, written by GMA as **original Canadian French
marketing copy** — not a word-for-word rendering of the English — for the client's one-pass
review (card X-03, risk "client copy delays → GMA draft copy approved in one pass").

**Status: draft for client approval.** Nothing below is final until the client signs it off;
pages marked "placeholder" in English carry the same mark in French.

## Where the copy lives

| Page (French address) | Source of the copy |
|---|---|
| Accueil `/fr` | message catalogue `web.home.*` (`frontend/messages/fr-CA.json`); CMS page `home` (fr-ca) for when the home page reads the CMS |
| Produits `/fr/produits`, Comptabilité `/fr/produits/comptabilite`, Taxes `/fr/produits/taxes`, Paie `/fr/produits/paie`, Inventaire `/fr/produits/inventaire`, Finance `/fr/produits/finance` | CMS pages `products-*` (fr-ca) — catalogue fallback `web.products.*` |
| Forfaits et tarifs `/fr/tarifs` | `web.pricing.*` + CMS page `pricing` (fr-ca) and the four pricing FAQ items (fr-ca) |
| Offre fondatrice (pricing and home band) | `web.founding.*`, `web.pricing.faq.founding*` |
| Pour les comptables `/fr/comptables` | `web.accountants.*` + CMS page `for-accountants` (fr-ca) |
| Démo `/fr/demo` | `web.demo.*` |
| Essai gratuit `/fr/commencer/essai`, compte comptable `/fr/commencer/comptable` | `web.funnel.*`, `web.trial.*` |
| Ressources `/fr/ressources` | `web.resources.*` + the two seed articles in French (`frequence-declaration-tps-tvh`, `reviser-factures-plutot-qu-annuler`) |
| À propos `/fr/a-propos`, Nous joindre `/fr/contact` | `web.company.*` + CMS pages `about`, `contact` (fr-ca) |

The CMS seed (`backend/numo9/website_cms/seed/initial_pages.json`, `manage.py cms_import`) holds
the French version of every non-legal page next to its English one (same page, same internal
slug — the website shows it at the French address), published like the English one; each
French version has its own blocks (nothing is copied from English, X-03-T01).

## Wording decisions

- **Calls to action** (card): « Essai gratuit de 30 jours » (trial), « Créer un compte comptable
  gratuit » (accountants), « Essayer la démo », « Voir les forfaits ».
- **Product names**: Comptabilité, Taxes, Paie, Inventaire, Finance. **Packages**: « forfait »;
  the pricing page is « Forfaits et tarifs », main navigation « Tarifs ».
- **Canadian terms**: TPS/TVH, TVQ, ARC, Revenu Québec, RPC, AE, RRQ, RQAP, feuillets T4/T4A,
  relevés 1, courriel, témoins (cookies), chiffrier, talon de paie, auteur de versements,
  production (filing) of a return; amounts in fr-CA format (`49,00 $`).
- **Typography**: typographic apostrophe (’), « guillemets », no space before `?` `!` `;`
  (Canadian usage), a space before `:`.

## Review

Reviewer: the client's French-language reviewer (with the X-02 glossary). Changes go through
the CMS editor (pages, FAQ, articles) or the catalogue (`fr-CA.json`, via the translator
workbench / Weblate, X-01). Sign-off is recorded in the UAT sheet against X-03-T06.
