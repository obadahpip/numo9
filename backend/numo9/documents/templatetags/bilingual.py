"""Bilingual document labels (X-02-T39): ``{% load bilingual %}`` after ``{% load i18n %}``.

The library redefines ``{% translate %}`` (and ``{% trans %}``). When the document has a
second language (``secondary_locale`` in the context: the contact chose « bilingual », or a
bilingual rendition, X-02-T23/T24), a label prints in both languages. The document's language
comes first, then the other one, in a lighter style::

    <span class="bi"><span class="bi-p">Facture</span>
    <span class="bi-s" lang="en-CA">Invoice</span></span>

``documents/base.html`` styles it as « Facture / Invoice » in body text. Table headers stack
the two lines, so columns stay narrow and 20 lines still fit on a Letter page.

Everything else is unchanged:

- with no second language, the output is exactly ``{% translate %}``'s;
- ``{% translate … as var %}`` keeps the document's language only (use it in ``<title>``,
  attributes and CSS);
- ``{% blocktranslate %}`` sentences stay in the document's language;
- a label that reads the same in both languages ("Description", "Total") prints once.

Because the tag is still spelled ``translate``, ``makemessages`` extracts it as before.
"""

from __future__ import annotations

from typing import Any

from django import template
from django.templatetags.i18n import do_translate
from django.utils import translation
from django.utils.html import format_html

from numo9.i18n.locale import normalise_locale

register = template.Library()


class BilingualTranslateNode(template.Node):
    def __init__(self, node: Any) -> None:
        self.node = node

    def render(self, context: template.Context) -> str:
        secondary = normalise_locale(str(context.get("secondary_locale") or ""))
        primary_text: str = self.node.render(context)
        if self.node.asvar or not secondary:
            return primary_text
        if secondary == normalise_locale(translation.get_language()):
            return primary_text
        with translation.override(secondary):
            secondary_text: str = self.node.render(context)
        if secondary_text == primary_text:
            return primary_text
        from numo9.documents.pdf import language_tag

        return format_html(
            '<span class="bi"><span class="bi-p">{}</span>'
            '<span class="bi-s" lang="{}">{}</span></span>',
            primary_text,
            language_tag(secondary),
            secondary_text,
        )


@register.tag("translate")
@register.tag("trans")
def bilingual_translate(parser: Any, token: Any) -> BilingualTranslateNode:
    return BilingualTranslateNode(do_translate(parser, token))
