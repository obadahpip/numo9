"""GIFI auto-suggest for new accounts (G-07-T03): account type + keyword rules.

``suggest(name, subtype)`` → up to three ``Suggestion`` (code, description, rule), best first:

1. **template** — the name is (case and accents aside) the name of a Canadian template row
   (C-01 ``ca_v1``) of the same type: that row's GIFI code ("Meals and entertainment" → 8523);
2. **keyword** — a word of the name starts with a keyword of a rule below (English or French:
   "Meals – clients" and "Repas d'affaires" → 8523); rules are tried in order (specific ones such
   as "bank charges" before general ones such as "bank"), and a rule only applies when its code
   fits the account's type (``TYPE_GIFI_SECTIONS``: "interest" is 8710 on an expense account and
   8094 on a revenue account);
3. **type** — the sub-type's default code (an operating expense → 9270 Other expenses).

Every suggested code is assignable (never a total line). The mapper offers the first suggestion
for every unmapped account; nothing is mapped until someone accepts it.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from numo9.ledger.models import SUBTYPE_TYPE, TYPE_GIFI_SECTIONS, Account, GifiCode
from numo9.ledger.template import get_template

#: (keywords, GIFI code) — a keyword matches the start of a word of the account name; multi-word
#: keywords match those words in that order. First rule whose code fits the account type wins.
KEYWORD_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    # expenses — specific first
    (("meal", "entertain", "repas", "divertissement", "restaurant"), "8523"),
    (("bank charge", "bank fee", "frais bancaire", "service charge"), "8715"),
    (("merchant fee", "payment processing", "stripe", "paypal"), "8715"),
    (("bad debt", "doubtful", "creances douteuses", "mauvaises creances"), "8590"),
    (("income tax", "impot sur le revenu", "impots sur le revenu"), "9990"),
    (("property tax", "taxes foncieres", "impot foncier"), "9180"),
    (("advertis", "promotion", "marketing", "publicite"), "8521"),
    (("donation", "charitable", "dons$"), "8522"),
    (("insurance", "assurance"), "8690"),
    (("legal", "lawyer", "juridique", "avocat"), "8861"),
    (("accounting", "bookkeeping", "audit", "comptab", "tenue de livres"), "8862"),
    (("consult", "conseil"), "8863"),
    (("subcontract", "sub-contract", "sous-trait"), "8360"),
    (("freight-in", "duty", "duties", "douane"), "8457"),
    (("cost of goods", "cogs", "purchases", "achats", "cout des marchandises"), "8320"),
    (("courier", "postage", "delivery", "shipping", "freight", "poste", "messagerie"), "9275"),
    (("telephone", "phone", "mobile", "cell$", "internet", "telecom"), "9225"),
    (("utilit", "electric", "hydro", "heating", "water", "chauffage", "electricite"), "9220"),
    (("travel", "airfare", "hotel", "lodging", "voyage", "deplacement"), "9200"),
    (
        (
            "vehicle",
            "car$",
            "auto$",
            "automobile",
            "fuel",
            "gasoline",
            "parking",
            "vehicule",
            "carburant",
        ),
        "9281",
    ),
    (("salar", "wage", "payroll", "salaire", "remuneration"), "9060"),
    (("benefit", "avantages sociaux"), "8620"),
    (("rent", "lease", "loyer", "location"), "8911"),
    (("software", "computer", "saas", "hosting", "logiciel", "informatique"), "9150"),
    (("office", "stationery", "supplies", "bureau", "fourniture", "papeterie"), "8811"),
    (("training", "education", "course", "seminar", "formation"), "8876"),
    (("membership", "subscription", "dues", "cotisation", "abonnement"), "8761"),
    (("licence", "license", "permit", "government fee", "permis"), "8764"),
    (("repair", "maintenance", "entretien", "reparation"), "8960"),
    (("amortization", "amortisation", "depreciation"), "8670"),
    (("interest", "interet"), "8710"),
    # revenue
    (("interest", "interet"), "8094"),
    (("rental", "rent", "loyer", "location"), "8141"),
    (("grant", "subsid", "subvention"), "8242"),
    (("foreign exchange", "exchange", "fx$", "change$"), "8231"),
    (("gain", "loss on disposal", "disposal"), "8210"),
    (("sales", "revenue", "service", "fees", "ventes", "chiffre d'affaires", "honoraires"), "8000"),
    # assets
    (("petty cash", "cash", "petite caisse", "encaisse"), "1001"),
    (("allowance", "provision"), "1063"),
    (("receivable", "debiteurs", "comptes clients"), "1062"),
    (("gst", "hst", "itc", "qst", "itr", "tps", "tvh", "tvq"), "1066"),
    (("inventory", "stock", "stocks", "inventaire"), "1121"),
    (("prepaid", "payes d'avance", "charges payees"), "1484"),
    (("deposit", "depot"), "1486"),
    (("chequing", "checking", "savings", "bank", "banque", "epargne"), "1002"),
    (("land", "terrain"), "1600"),
    (("building", "batiment", "immeuble"), "1680"),
    (("leasehold", "ameliorations locatives"), "1918"),
    (("furniture", "fixtures", "mobilier"), "1787"),
    (("computer", "ordinateur", "materiel informatique"), "1774"),
    (("vehicle", "truck", "car$", "vehicule", "camion"), "1742"),
    (("machinery", "equipment", "equipement", "machinerie"), "1740"),
    (("goodwill", "achalandage", "ecart d'acquisition"), "2012"),
    (("investment", "placement"), "2300"),
    # liabilities
    (("credit card", "carte de credit"), "2707"),
    (("line of credit", "marge de credit"), "2701"),
    (("gst", "hst", "qst", "pst", "sales tax", "tps", "tvh", "tvq", "tvp"), "2680"),
    (("income tax", "tax payable", "taxes payable", "impot"), "2680"),
    (("wages payable", "salaries payable", "salaires a payer"), "2624"),
    (("deferred", "unearned", "produits reportes"), "2770"),
    (("customer deposit", "deposits received", "depots de clients"), "2961"),
    (("shareholder", "actionnaire"), "2781"),
    (("mortgage", "hypotheque"), "3141"),
    (("bank loan", "loan", "pret", "emprunt"), "3143"),
    (("accrued", "accrual", "charges a payer"), "2620"),
    (("payable", "fournisseurs", "crediteurs"), "2621"),
    # equity
    (("preferred share", "actions privilegiees"), "3520"),
    (("common share", "share capital", "capital-actions", "actions ordinaires"), "3500"),
    (("contributed surplus", "surplus d'apport"), "3541"),
    (("dividend", "dividende"), "3700"),
    (("retained earnings", "benefices non repartis"), "3600"),
)

#: The default code per account sub-type (the last resort).
SUBTYPE_DEFAULTS: dict[str, str] = {
    "current_asset": "1480",
    "bank": "1002",
    "inventory": "1121",
    "prepayment": "1484",
    "fixed_asset": "1740",
    "accumulated_amortisation": "1741",
    "non_current_asset": "2420",
    "intangible": "2010",
    "current_liability": "2960",
    "sales_tax_control": "2680",
    "payroll_liability": "2620",
    "non_current_liability": "3320",
    "share_capital": "3500",
    "retained_earnings": "3600",
    "current_year_earnings": "3600",
    "dividends": "3700",
    "other_equity": "3541",
    "revenue": "8000",
    "other_income": "8230",
    "cost_of_sales": "8320",
    "operating_expense": "9270",
    "amortisation": "8670",
    "income_tax": "9990",
    "other_expense": "9270",
}

RULE_TEMPLATE = "template"
RULE_KEYWORD = "keyword"
RULE_TYPE = "type"
MAX_SUGGESTIONS = 3


@dataclass(frozen=True)
class Suggestion:
    code: str
    description: str
    rule: str  # template / keyword / type
    matched: str = ""  # the template name or keyword that matched


def normalise(text: str) -> str:
    """Lower case, accents removed, dashes and punctuation → spaces (apostrophes kept), padded
    with one space on each side so that " word" finds the start of a word."""
    stripped = "".join(
        char
        for char in unicodedata.normalize("NFKD", text or "")
        if not unicodedata.combining(char)
    )
    cleaned = re.sub(r"[^a-z0-9' ]+", " ", stripped.lower().replace("\u2019", "'"))
    return " " + re.sub(r"\s+", " ", cleaned).strip() + " "


def _matches(name: str, keyword: str) -> bool:
    """``keyword`` starts a word of the normalised ``name`` (a keyword ending in ``$`` must be the
    whole word: "car$" is not "card")."""
    whole = keyword.endswith("$")
    word = normalise(keyword.rstrip("$")).strip()
    return f" {word}{' ' if whole else ''}" in name


@lru_cache(maxsize=1)
def _template_names() -> dict[tuple[str, str], str]:
    return {
        (normalise(row.name), row.type): row.gifi for row in get_template().accounts if row.gifi
    }


def _codes() -> dict[str, GifiCode]:
    return {row.code: row for row in GifiCode.objects.filter(is_summary=False, retired_in="")}


def suggest(name: str, subtype: str) -> list[Suggestion]:
    """Up to three GIFI codes for an account called ``name`` of ``subtype`` (module docstring)."""
    if subtype not in SUBTYPE_TYPE:
        return []
    type_ = SUBTYPE_TYPE[subtype]
    sections = TYPE_GIFI_SECTIONS[type_]
    codes = _codes()
    text = normalise(name)
    found: list[Suggestion] = []

    def add(code: str, rule: str, matched: str = "") -> None:
        gifi = codes.get(code)
        if gifi is None or gifi.section not in sections:
            return
        if any(item.code == code for item in found):
            return
        found.append(Suggestion(code, gifi.description, rule, matched))

    template_code = _template_names().get((text, type_))
    if template_code:
        add(template_code, RULE_TEMPLATE, name.strip())
    for keywords, code in KEYWORD_RULES:
        keyword = next((word for word in keywords if _matches(text, word)), None)
        if keyword is not None:
            add(code, RULE_KEYWORD, keyword.strip())
    default = SUBTYPE_DEFAULTS.get(subtype)
    if default:
        add(default, RULE_TYPE)
    return found[:MAX_SUGGESTIONS]


def suggest_for_account(account: Account) -> list[Suggestion]:
    return suggest(account.name_in("en-ca") or account.name, account.subtype)
