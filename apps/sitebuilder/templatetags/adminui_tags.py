"""{% admin_icon name %}: one of the dashboard builder's icons (or an emoji), as inline SVG."""
from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

from apps.sitebuilder.adminui import ICONS, icon_ok

register = template.Library()

SVG = ('<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
       'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{body}</svg>')


@register.simple_tag
def admin_icon(name, cls="size-[18px] shrink-0"):
    name = icon_ok(name)
    if name in ICONS:
        return mark_safe(SVG.format(cls=escape(cls), body=ICONS[name]))
    if name:  # an emoji
        return mark_safe(f'<span class="grid {escape(cls)} place-items-center text-[15px] leading-none" aria-hidden="true">{escape(name)}</span>')
    return mark_safe(SVG.format(cls=escape(cls), body=ICONS["grid"]))
