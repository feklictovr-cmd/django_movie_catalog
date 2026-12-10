from django.urls import path
from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("upload/", views.upload_movie_file, name="upload_movie_file"),
    path("example/<str:extension>/", views.download_example, name="download_example"),
    path("db/search/", views.movie_search, name="movie_search"),
    path("db/<int:pk>/edit/", views.movie_edit, name="movie_edit"),
    path("db/<int:pk>/delete/", views.movie_delete, name="movie_delete"),
]
