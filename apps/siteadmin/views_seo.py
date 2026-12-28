"""SEO for the whole site: search engines, AI assistants, business details, and a checklist."""
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.sitebuilder.forms import SeoSettingsForm
from apps.sitebuilder.models import Page, SeoSettings
from apps.sitebuilder.seo import audit, page_description, page_image, page_title, site_icon

CRAWLER_FILES = [("sitemap.xml", "every page and post, for search engines"),
                 ("robots.txt", "what crawlers may read"),
                 ("llms.txt", "your site, summarised for AI")]

from .views import _ctx, _domains, site_login_required


def _share_preview(home, cfg):
    """The picture the home page sends when shared: its own, else the site's share image, else the logo."""
    if home is not None:
        img = page_image(home, cfg)
        return img.url if img is not None else ""
    f = cfg.share_image or cfg.logo
    return f.url if f is not None else ""


@never_cache
@site_login_required
@require_http_methods(["GET", "POST"])
def seo_settings(request):
    obj = SeoSettings.load()
    if not obj.site_name and request.method == "GET":
        obj.site_name = request.tenant.name  # a sensible start, saved when they press Save
    form = SeoSettingsForm(request.POST or None, instance=obj)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "SEO settings saved. They're live now.")
            return redirect("siteadmin:seo")
        messages.error(request, "Please fix the highlighted fields.")
    domains = _domains(request)
    site_url = domains[0]["url"] if domains else ""
    cfg = SeoSettings.load()
    checks = audit(cfg)
    home = Page.objects.filter(path="/").first()
    return render(request, "sites/admin/seo/settings.html", _ctx(
        request, nav="seo", form=form, site_url=site_url, checks=checks, crawler_files=CRAWLER_FILES,
        home_title=page_title(home, cfg)[0] if home else cfg.site_name,
        home_description=page_description(home, cfg) if home else cfg.description,
        favicon=site_icon(cfg)[0],
        share_preview=_share_preview(home, cfg),
        site_domain=site_url.split("://", 1)[-1],
        fixes=sum(1 for c in checks if c[0] == "fix"), tips=sum(1 for c in checks if c[0] == "tip")))
