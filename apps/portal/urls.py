from django.urls import path

from . import views, views_dashboard, views_plans, views_sites

app_name = "portal"

urlpatterns = [
    path("", views_dashboard.overview, name="dashboard"),
    path("security/", views_dashboard.security, name="security"),
    path("errors/", views_dashboard.errors, name="errors"),
    path("errors/<int:pk>/fixed/", views_dashboard.error_resolve, name="error_resolve"),
    # sites
    path("sites/", views_sites.site_list, name="site_list"),
    path("sites/new/", views_sites.site_create, name="site_create"),
    path("sites/<int:pk>/", views_sites.site_detail, name="site_detail"),
    path("sites/<int:pk>/edit/", views_sites.site_edit, name="site_edit"),
    path("sites/<int:pk>/change-plan/", views_sites.site_change_plan, name="site_change_plan"),
    path("sites/<int:pk>/renew/", views_sites.site_renew, name="site_renew"),
    path("sites/<int:pk>/suspend/", views_sites.site_toggle_suspend, name="site_toggle_suspend"),
    path("sites/<int:pk>/logins/", views_sites.site_save_login, name="site_save_login"),
    path("sites/<int:pk>/developer-mode/", views_sites.site_developer_mode, name="site_developer_mode"),
    path("sites/<int:pk>/support/", views_sites.site_support_open, name="site_support_open"),
    # plans
    path("plans/", views_plans.plan_list, name="plan_list"),
    path("plans/new/", views_plans.plan_create, name="plan_create"),
    path("plans/<int:pk>/edit/", views_plans.plan_edit, name="plan_edit"),
    path("plans/<int:pk>/toggle/", views_plans.plan_toggle, name="plan_toggle"),
    path("plans/<int:pk>/delete/", views_plans.plan_delete, name="plan_delete"),
    # auth
    path("login/", views.login_view, name="login"),
    path("login/verify/", views.verify_view, name="verify"),
    path("login/verify/resend/", views.resend_view, name="resend"),
    path("logout/", views.logout_view, name="logout"),
]
