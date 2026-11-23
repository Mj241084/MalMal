from django.urls import path

from apps.articles import views

app_name = "articles"

urlpatterns = [
    path("articles/", views.article_list, name="list"),
    path("articles/<int:pk>/<str:slug>/", views.article_detail, name="detail"),
]
