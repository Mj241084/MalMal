"""Core URL patterns."""

from django.urls import path, re_path

from apps.core import views

app_name = "core"

urlpatterns = [
    path("", views.home_view, name="home"),
    re_path(r"^(?:about|about-us)/?$", views.about_redirect_view, name="about_redirect"),
    path("r/<str:code>/", views.short_link_redirect_view, name="short_link"),
    path("pages/<str:slug>/", views.static_page_view, name="static_page"),
    path("_styleguide/", views.styleguide_view, name="styleguide"),
    path("_styleguide/ping/", views.styleguide_ping_view, name="styleguide_ping"),
]
