"""The owner's own admin dashboard: a list of widgets, stored on SiteSettings.dashboard.

Every widget is a dict {"type", "size", "title", ...settings}. clean() validates whatever
the browser sends (unknown keys dropped, values clamped), and data() works out what each
widget shows. Widgets only read this site's own data. The "html" widget is the owner's
own code: it runs in a sandboxed frame with no access to the admin (like page previews).
"""
from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

MAX_WIDGETS = 30
SIZES = {"third": "lg:col-span-2", "half": "lg:col-span-3", "two_thirds": "lg:col-span-4", "full": "lg:col-span-6"}
COLORS = ("indigo", "emerald", "amber", "rose", "sky", "stone")
PERIODS = {"today": "Today", "7d": "Last 7 days", "30d": "Last 30 days", "all": "All time"}
FILTERS = {"all": "All entries", "unread": "Unread", "website": "Sent from the website", "public": "Public"}
CHART_DAYS = (7, 14, 30, 90)

# type: (name in the editor, one-line description, default size)
TYPES = {
    "stat": ("Number", "A count of entries, like new messages this week", "third"),
    "chart": ("Chart", "Entries per day, as bars", "half"),
    "recent": ("Recent entries", "The latest entries of a form, with links", "half"),
    "links": ("Quick links", "Buttons to the things you do often", "third"),
    "note": ("Note", "Text for you and your team", "third"),
    "html": ("Your own HTML", "Anything you design yourself, in a safe frame", "full"),
    "website": ("Website", "Online status and a live preview", "two_thirds"),
    "pages": ("Pages", "How many pages are live, hidden or waiting to be published", "third"),
    "plan": ("Plan", "Your plan and days left", "third"),
    "domains": ("Addresses", "Your site's domains", "two_thirds"),
    "start": ("Getting started", "The setup checklist", "third"),
}


def _text(v, n):
    return str(v or "").strip()[:n]


def _choice(v, allowed, default):
    return v if v in allowed else default


def _int(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _form(v, form_slugs):
    v = str(v or "")
    return v if v == "all" or v in form_slugs else "all"


def _safe_url(u):
    """Links stay on this site's admin/pages, or go to http(s) addresses. Never javascript: etc."""
    u = str(u or "").strip()[:300]
    if u.startswith("/") and not u.startswith("//"):
        return u
    if u.lower().startswith(("https://", "http://")):
        return u
    return ""


def clean(raw, form_slugs):
    """The widget list from the editor, made safe. Raises ValueError with a message for the owner."""
    if not isinstance(raw, list):
        raise ValueError("The dashboard couldn't be read. Reload the page and try again.")
    if len(raw) > MAX_WIDGETS:
        raise ValueError(f"A dashboard can have at most {MAX_WIDGETS} widgets.")
    out = []
    for w in raw:
        if not isinstance(w, dict) or w.get("type") not in TYPES:
            continue
        t = w["type"]
        item = {"type": t, "size": _choice(w.get("size"), SIZES, TYPES[t][2]), "title": _text(w.get("title"), 80)}
        if t == "stat":
            item.update(form=_form(w.get("form"), form_slugs), period=_choice(w.get("period"), PERIODS, "7d"),
                        filter=_choice(w.get("filter"), FILTERS, "all"), color=_choice(w.get("color"), COLORS, "indigo"))
        elif t == "chart":
            item.update(form=_form(w.get("form"), form_slugs), days=_int(w.get("days"), 7, 90, 30),
                        color=_choice(w.get("color"), COLORS, "indigo"))
            if item["days"] not in CHART_DAYS:
                item["days"] = 30
        elif t == "recent":
            item.update(form=_form(w.get("form"), form_slugs), limit=_int(w.get("limit"), 3, 20, 5))
        elif t == "links":
            links = []
            for x in (w.get("links") or [])[:12]:
                if isinstance(x, dict) and _text(x.get("label"), 40) and _safe_url(x.get("url")):
                    links.append({"label": _text(x.get("label"), 40), "url": _safe_url(x.get("url"))})
            item["links"] = links
        elif t == "note":
            item.update(text=_text(w.get("text"), 2000), color=_choice(w.get("color"), COLORS, "amber"))
        elif t == "html":
            code = str(w.get("html") or "")
            if len(code) > 50_000:
                raise ValueError(f"“{item['title'] or 'Your own HTML'}”: at most 50,000 characters of code.")
            item.update(html=code, height=_int(w.get("height"), 80, 1200, 320))
        out.append(item)
    return out


def preset(name, form_slugs):
    """Starting points for the editor."""
    first = form_slugs[0] if form_slugs else "all"
    if name == "default":
        return clean([{"type": "website"}, {"type": "plan"}, {"type": "domains"}, {"type": "start"}], form_slugs)
    if name == "data":
        return clean([
            {"type": "stat", "title": "New this week", "form": "all", "period": "7d", "color": "indigo"},
            {"type": "stat", "title": "Unread", "form": "all", "filter": "unread", "period": "all", "color": "amber"},
            {"type": "stat", "title": "Today", "form": "all", "period": "today", "color": "emerald"},
            {"type": "chart", "title": "Entries, last 30 days", "form": "all", "days": 30, "size": "two_thirds"},
            {"type": "links", "title": "Shortcuts", "links": [
                {"label": "See all data", "url": "/admin/data/"}, {"label": "Edit pages", "url": "/admin/pages/"},
                {"label": "SEO", "url": "/admin/seo/"}]},
            {"type": "recent", "title": "Latest entries", "form": first, "limit": 6, "size": "full"},
        ], form_slugs)
    return []


# ---------------------------------------------------------------- what each widget shows
def _entries(form_slug):
    from .models import FormEntry

    qs = FormEntry.objects.all()
    return qs if form_slug == "all" else qs.filter(form__slug=form_slug)


def _since(period, now):
    start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    return {"today": start, "7d": now - timedelta(days=7), "30d": now - timedelta(days=30)}.get(period)


def _filtered(qs, f):
    return {"unread": qs.filter(is_read=False), "website": qs.filter(source="website"),
            "public": qs.filter(is_published=True)}.get(f, qs)


def data(widgets, forms):
    """[(widget, context)] for the template. `forms` is {slug: SiteForm}."""
    from .formbuilder import Lookup, ftype

    now = timezone.now()
    lookup = Lookup()
    out = []
    for w in widgets:
        t, ctx = w["type"], {}
        form = forms.get(w.get("form"))
        ctx["form"] = form
        if t == "stat":
            qs = _filtered(_entries(w["form"]), w["filter"])
            since = _since(w["period"], now)
            ctx["value"] = (qs.filter(created_at__gte=since) if since else qs).count()
            if since and w["period"] != "today":
                span = now - since
                before = qs.filter(created_at__gte=since - span, created_at__lt=since).count()
                ctx["change"] = ctx["value"] - before
            ctx["caption"] = " · ".join(x for x in (form.name if form else "All forms",
                                                    FILTERS[w["filter"]] if w["filter"] != "all" else "",
                                                    PERIODS[w["period"]]) if x)
            ctx["link"] = f"/admin/forms/{form.pk}/entries/" if form else "/admin/data/"
        elif t == "chart":
            days = w["days"]
            start = timezone.localdate(now) - timedelta(days=days - 1)  # days in the site's time zone
            rows = (_entries(w["form"]).filter(created_at__date__gte=start).annotate(day=TruncDate("created_at"))
                    .order_by().values("day").annotate(n=Count("id")))
            counts = {r["day"]: r["n"] for r in rows}
            series = [(start + timedelta(days=i), counts.get(start + timedelta(days=i), 0)) for i in range(days)]
            top = max([n for _, n in series] + [1])
            ctx["bars"] = [{"day": d, "n": n, "pct": round(100 * n / top)} for d, n in series]
            ctx["total"] = sum(n for _, n in series)
            ctx["top"] = top
            ctx["caption"] = f"{form.name if form else 'All forms'} · last {days} days"
        elif t == "recent":
            qs = _entries(w["form"]).select_related("form").order_by("-created_at")[:w["limit"]]
            items = []
            for e in qs:
                named = next((f for f in e.form.active_fields if ftype(f) not in ("richtext", "image", "file", "links")), None)
                label = lookup.show(named, e.data.get(named["key"])) if named else ""
                items.append({"e": e, "label": (label or f"#{e.pk}")[:120], "form": e.form,
                              "url": f"/admin/forms/{e.form_id}/entries/{e.pk}/"})
            ctx["items"] = items
            ctx["caption"] = form.name if form else "All forms"
            ctx["link"] = f"/admin/forms/{form.pk}/entries/" if form else "/admin/data/"
        elif t == "pages":
            from .models import Page

            pages = list(Page.objects.exclude(role__in=["home", "coming_soon"]))
            ctx["live"] = sum(1 for p in pages if p.ever_published and p.is_published)
            ctx["hidden"] = sum(1 for p in pages if p.ever_published and not p.is_published)
            ctx["drafts"] = sum(1 for p in pages if not p.ever_published)
            ctx["changes"] = sum(1 for p in pages if p.ever_published and p.is_published and p.has_changes)
            ctx["total"] = len(pages)
        elif t == "html":
            from .adminui import BRIDGE_CLIENT

            # the same `admin` bridge as admin screens (answered by static/js/adminbridge.js, limits in adminapi.py)
            ctx["doc"] = ('<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" '
                          'content="width=device-width, initial-scale=1"><script>' + BRIDGE_CLIENT + '</script>'
                          '<style>body{margin:0;font:14px/1.5 system-ui,sans-serif;color:#1c1917}</style></head><body>'
                          + w["html"] + "</body></html>")
        out.append((w, ctx))
    return out
