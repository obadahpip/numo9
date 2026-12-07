# ruff: noqa: E501 — the wording is prose: one paragraph per line, as stored.
"""Numo9's own French engagement report wording (X-02-T38): version 1, **pending client review**.

These are French versions of Numo9's English wording (``numo9.packs.wording``), written for Numo9.
No sentence comes from the French edition of the CPA Canada Handbook's illustrative reports or
from any other publisher's template. The standards are named as facts: NCSC 4200 (CSRS 4200) and
NCME 2400 (CSRE 2400). Terms follow the glossary (docs/i18n/glossary_fr-CA.csv: *mission de
compilation*, *mission d'examen*, *avis au lecteur*). Typography follows the house rules: a
no-break space before ":", none before ";", "?" and "!".

Same placeholders as the English texts. The signing CPA reviews them in the glossary and documents
review session (X-02-T48). Until then they stay ``pending_client_review``, like the English v1.
The migration ``packs.0005_numo9_fr_wording`` publishes them as the fr-ca Numo9 v1.
"""

from __future__ import annotations

COMPILATION = """## Rapport de mission de compilation

À la direction de {{ legal_name }}

## Ce qu’on nous a demandé

À la demande de la direction, {{ practice_name }} a assemblé l’information financière ci-jointe de {{ legal_name }} pour la période du {{ period_start }} au {{ period_end }}. Ce travail a été effectué dans le cadre d’une mission de compilation, conformément à la Norme canadienne de services connexes (NCSC) 4200, Missions de compilation.

## Comment l’information financière a été établie

Nous avons établi l’information financière à partir des registres, des documents et des explications que la direction nous a fournis, selon la méthode comptable que la direction a retenue et qui est décrite à la note 1. Ce choix relève de la direction, tout comme l’exactitude et l’exhaustivité de ce qu’elle nous a remis et l’information financière elle-même.

## Ce que la compilation ne comprend pas

Une compilation n’est ni un audit ni un examen. Nous n’avons ni vérifié ni contrôlé les éléments fournis par la direction, et nous n’avons pas évalué si l’information financière respecte un référentiel comptable. Nous n’exprimons donc ni opinion d’audit, ni conclusion d’examen, ni aucune autre forme d’assurance à son égard.

## À l’intention des utilisateurs

L’information financière repose sur la méthode décrite à la note 1, que la direction a choisie pour ses propres besoins. Elle pourrait ne pas convenir à d’autres utilisateurs. Toute personne qui s’y fie devrait tenir compte de cette méthode et de ses limites.

{{ practice_name }}
{{ signing_accountant }}
{{ report_date }}"""

NTR = """## Avis au lecteur

Pour les états financiers des périodes terminées avant le 14 décembre 2021 (avant l’application de la NCSC 4200).

{{ practice_name }} a préparé les états financiers de {{ legal_name }} pour la période terminée le {{ period_end }} à partir des renseignements fournis par la direction. Ces états n’ont fait l’objet ni d’un audit ni d’un examen, et nous n’avons pris aucune autre mesure pour confirmer l’exactitude ou l’exhaustivité de ces renseignements.

Ces états pourraient ne pas convenir à toutes les fins.

{{ practice_name }}
{{ signing_accountant }}
{{ report_date }}"""

REVIEW = """## Rapport de mission d’examen du professionnel en exercice indépendant

Aux actionnaires de {{ legal_name }}

## Ce que nous avons examiné

{{ practice_name }} a examiné les états financiers ci-joints de {{ legal_name }}, soit le bilan au {{ period_end }}, les états des résultats, des bénéfices non répartis et des flux de trésorerie pour la période du {{ period_start }} au {{ period_end }}, ainsi que les notes, y compris le résumé des principales méthodes comptables.

## Responsabilités de la direction

La direction prépare ces états financiers et répond de leur présentation fidèle conformément aux {{ framework }}. Elle répond également du contrôle interne qu’elle juge nécessaire pour que les états financiers soient exempts d’anomalies significatives, que celles-ci résultent de fraudes ou d’erreurs.

## Nos responsabilités

Il nous incombe de formuler une conclusion sur les états financiers en nous fondant sur notre examen. Nous avons effectué l’examen selon les normes d’examen généralement reconnues du Canada (NCME 2400), qui exigent que nous nous conformions aux règles de déontologie pertinentes.

Un examen consiste surtout à poser des questions à la direction et à d’autres personnes au sein de l’entité, à mettre en œuvre des procédures analytiques et à apprécier les éléments probants obtenus. Il demande beaucoup moins de travail qu’un audit réalisé selon les normes d’audit généralement reconnues du Canada et procure un niveau d’assurance moindre. Par conséquent, nous n’exprimons pas d’opinion d’audit sur ces états financiers.

## Notre conclusion

Au terme de notre examen, nous n’avons relevé aucun élément indiquant que ces états financiers ne donnent pas, dans tous leurs aspects significatifs, une image fidèle de la situation financière de {{ legal_name }} au {{ period_end }}, ainsi que des résultats de ses activités et de ses flux de trésorerie pour la période close à cette date, conformément aux {{ framework }}.

{{ practice_name }}
{{ signing_accountant }}
{{ report_date }}"""

#: (type, name, body) of the French Numo9 v1.
NUMO9_V1_FR: tuple[tuple[str, str, str], ...] = (
    ("compilation", "Rapport de mission de compilation (NCSC 4200)", COMPILATION),
    ("ntr", "Avis au lecteur (ancien, périodes antérieures à la NCSC 4200)", NTR),
    ("review", "Rapport de mission d’examen", REVIEW),
)

#: The default *Financial reporting framework* in French, phrased to follow "conformément aux".
DEFAULT_FRAMEWORK_FR = "Normes comptables canadiennes pour les entreprises à capital fermé"
