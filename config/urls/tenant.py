"""URLs served on each tenant site's domain."""
from django.conf import settings
from django.urls import include, path, re_path

from apps.core.views import health
from apps.sitebuilder.views_public import (algorithm_run, favicon_ico, favicon_svg, form_feed, form_submit, llms_txt, robots_txt, site_file,
                                          site_page, sitemap_xml)

urlpatterns = [
    path("admin/", include("apps.siteadmin.urls")),  # the client's own dashboard
    path("health/", health, name="health"),
    # for search engines and AI assistants (see apps/sitebuilder/seo.py)
    path("robots.txt", robots_txt, name="robots_txt"),
    path("favicon.ico", favicon_ico, name="favicon_ico"),
    path("favicon.svg", favicon_svg, name="favicon_svg"),
    path("sitemap.xml", sitemap_xml, name="sitemap_xml"),
    path("llms.txt", llms_txt, name="llms_txt"),
    # Permanent file links: /files/hero-banner.jpg
    # Forms placed on pages with <x-form name="…">
    path("forms/<slug:slug>/submit", form_submit, name="form_submit"),
    path("forms/<slug:slug>/entries.json", form_feed, name="form_feed"),
    path("run/<slug:slug>/", algorithm_run, name="algorithm_run"),  # owner-written algorithms
    re_path(r"^files/(?P<filename>[a-z0-9]+(?:-[a-z0-9]+)*\.[a-z0-9]{1,8})$", site_file, name="site_file"),
]

if "debug_toolbar" in settings.INSTALLED_APPS:
    urlpatterns += [path("__debug__/", include("debug_toolbar.urls"))]

# Owner-built pages: "/" and any "/about-us", "/services/web-design" ...
urlpatterns += [
    path("", site_page, name="home"),
    re_path(r"^(?P<path>[a-z0-9][a-z0-9/-]*)$", site_page, name="site_page"),
]
