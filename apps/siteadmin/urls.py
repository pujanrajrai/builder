from django.urls import path, re_path, register_converter


class KindConverter:
    regex = "page|component|dpage|dcomponent"

    def to_python(self, v):
        return v

    def to_url(self, v):
        return v


register_converter(KindConverter, "kind")

from . import views, views_algorithms as al, views_builder as b, views_forms as fm, views_history as h, views_seo as seo, views_secrets as sec, views_errors as err, views_support as sup, views_dashboard, views_dash as dash

app_name = "siteadmin"

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("dashboard/design/", views_dashboard.dashboard_design, name="dashboard_design"),
    # Dashboard builder: the site's own dashboard, built like the website (views_dash.py)
    path("d/", dash.dash_view, name="dash_view_home"),
    path("d/<path:path>", dash.dash_view, name="dash_view"),
    path("s/<slug:slug>/", dash.old_screen, name="old_screen"),
    path("dashboard-builder/", dash.overview, name="dash_builder"),
    path("dashboard-builder/safe-mode/", dash.safe_mode_toggle, name="safe_mode"),
    path("dashboard-builder/preview/", dash.preview, name="dash_preview"),
    path("dashboard-builder/pages/", dash.page_list, name="dash_pages"),
    path("dashboard-builder/pages/new/", dash.page_edit, name="dash_page_new"),
    path("dashboard-builder/pages/<int:pk>/", dash.page_edit, name="dash_page_edit"),
    path("dashboard-builder/pages/<int:pk>/delete/", dash.page_delete, name="dash_page_delete"),
    path("dashboard-builder/pages/<int:pk>/toggle/", dash.page_toggle, name="dash_page_toggle"),
    path("dashboard-builder/pages/<int:pk>/duplicate/", dash.page_duplicate, name="dash_page_duplicate"),
    path("dashboard-builder/pages/trash/", dash.page_trash, name="dash_trash"),
    path("dashboard-builder/pages/trash/empty/", dash.trash_empty, name="dash_trash_empty"),
    path("dashboard-builder/pages/<int:pk>/restore/", dash.page_restore, name="dash_page_restore"),
    path("dashboard-builder/pages/<int:pk>/delete-forever/", dash.page_purge, name="dash_page_purge"),
    path("dashboard-builder/components/", dash.component_list, name="dash_components"),
    path("dashboard-builder/components/new/", dash.component_edit, name="dash_component_new"),
    path("dashboard-builder/components/<int:pk>/", dash.component_edit, name="dash_component_edit"),
    path("dashboard-builder/components/<int:pk>/delete/", dash.component_delete, name="dash_component_delete"),
    path("api/data/", dash.api_data, name="api_data"),
    path("api/upload/", dash.api_upload, name="api_upload"),
    re_path(r"^private/(?P<file_id>[0-9a-f]{32})/$", dash.private_file, name="private_file"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("account/password/", views.password_view, name="password"),
    path("account/support/", sup.support_access, name="support_access"),
    path("support/<str:token>/", sup.support_enter, name="support_enter"),
    # Website
    path("pages/", b.page_list, name="pages"),
    path("pages/new/", b.page_edit, name="page_new"),
    path("pages/<int:pk>/", b.page_edit, name="page_edit"),
    path("pages/<int:pk>/delete/", b.page_delete, name="page_delete"),
    path("pages/<int:pk>/toggle/", b.page_toggle, name="page_toggle"),
    path("pages/live/", b.site_mode, name="site_mode"),
    path("pages/trash/", b.page_trash, name="page_trash"),
    path("pages/trash/empty/", b.trash_empty, name="trash_empty"),
    path("pages/<int:pk>/duplicate/", b.page_duplicate, name="page_duplicate"),
    path("pages/<int:pk>/restore/", b.page_restore, name="page_restore"),
    path("pages/<int:pk>/delete-forever/", b.page_purge, name="page_purge"),
    path("components/", b.component_list, name="components"),
    path("components/new/", b.component_edit, name="component_new"),
    path("components/<int:pk>/", b.component_edit, name="component_edit"),
    path("components/<int:pk>/delete/", b.component_delete, name="component_delete"),
    path("<kind:kind>/<int:pk>/publish/", b.publish, name="publish"),
    path("<kind:kind>/<int:pk>/discard/", b.discard, name="discard"),
    path("<kind:kind>/<int:pk>/restore/<int:rev>/", b.restore, name="restore"),
    path("<kind:kind>/<int:pk>/preview/", b.preview, name="preview"),
    path("ai-prompt/", b.ai_prompt, name="ai_prompt"),
    path("data/", fm.data_home, name="data"),
    path("forms/", fm.form_list, name="forms"),
    path("forms/new/", fm.form_edit, name="form_new"),
    path("forms/<int:pk>/", fm.form_edit, name="form_edit"),
    path("forms/<int:pk>/delete/", fm.form_delete, name="form_delete"),
    path("forms/<int:pk>/entries/", fm.entry_list, name="entries"),
    path("forms/<int:pk>/entries/new/", fm.entry_edit, name="entry_new"),
    path("forms/<int:pk>/entries/export.csv", fm.entry_export, name="entry_export"),
    path("forms/<int:pk>/entries/bulk/", fm.entry_bulk, name="entry_bulk"),
    path("forms/<int:pk>/entries/<int:entry>/", fm.entry_view, name="entry_view"),
    path("forms/<int:pk>/entries/<int:entry>/edit/", fm.entry_edit, name="entry_edit"),
    path("forms/<int:pk>/entries/<int:entry>/<str:action>/", fm.entry_action, name="entry_action"),
    path("errors/", err.error_list, name="errors"),
    path("errors/fixed/", err.error_resolve, name="errors_resolve_all"),
    path("errors/<int:pk>/fixed/", err.error_resolve, name="error_resolve"),
    path("history/", h.history_list, name="history"),
    path("history/<int:pk>/", h.history_detail, name="history_detail"),
    path("history/<int:pk>/undo/", h.history_undo, name="history_undo"),
    path("algorithms/", al.algorithm_list, name="algorithms"),
    path("algorithms/new/", al.algorithm_edit, name="algorithm_new"),
    path("algorithms/<int:pk>/", al.algorithm_edit, name="algorithm_edit"),
    path("algorithms/<int:pk>/delete/", al.algorithm_delete, name="algorithm_delete"),
    path("algorithms/<int:pk>/test/", al.algorithm_test, name="algorithm_test"),
    path("seo/", seo.seo_settings, name="seo"),
    path("secrets/", sec.secret_list, name="secrets"),
    path("secrets/new/", sec.secret_edit, name="secret_new"),
    path("secrets/<int:pk>/", sec.secret_edit, name="secret_edit"),
    path("secrets/<int:pk>/delete/", sec.secret_delete, name="secret_delete"),
    path("files/", b.file_list, name="files"),
    path("files/library.json", b.file_library, name="file_library"),
    path("files/library/upload/", b.file_library_upload, name="file_library_upload"),
    path("files/<int:pk>/", b.file_edit, name="file_edit"),
    path("files/<int:pk>/delete/", b.file_delete, name="file_delete"),
]
