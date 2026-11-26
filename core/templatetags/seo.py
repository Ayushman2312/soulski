import json

from django import template
from django.utils.safestring import mark_safe

from core.seo import page_meta

register = template.Library()

# Same escaping as Django's json_script: nothing in the data can close the <script> tag.
_ESCAPES = {ord(">"): "\\u003E", ord("<"): "\\u003C", ord("&"): "\\u0026"}


@register.inclusion_tag("partials/seo_head.html", takes_context=True)
def seo_head(context):
    """<title>, description, canonical, robots, Open Graph, Twitter card, icons and JSON-LD for the current page."""
    meta = page_meta(context.flatten())
    meta["jsonld"] = mark_safe(json.dumps(meta["jsonld"], ensure_ascii=False, separators=(",", ":")).translate(_ESCAPES))
    return {"seo": meta, "festival": context.get("festival")}
