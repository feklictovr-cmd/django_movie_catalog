import json
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.db import IntegrityError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import STORAGE_DB, MovieEditForm, MovieForm, MovieUploadForm
from .models import Movie
from .validators import InvalidMovieFile, parse_movie_file, validate_movie

DATA_DIR = Path(settings.MOVIE_FILES_DIR)

def safe_filename(extension):
    # Имя генерируется сервером: имя пользователя никогда не используется как путь.
    return f"{uuid.uuid4().hex}.{extension}"

def write_movie_file(movie, extension="json"):
    filename = safe_filename("json")
    destination = DATA_DIR / filename
    destination.write_text(
        json.dumps(movie, ensure_ascii=False, indent=4),
        encoding="utf-8"
    )
    return filename

SOURCE_FILE = "file"
SOURCE_DB = "db"


def index_url(source):
    return f"{reverse('index')}?source={source}"


def read_files():
    """Читает все JSON-файлы из папки данных."""
    movies, file_errors, file_names = [], [], []
    files = sorted(
        [p for p in DATA_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".json"],
        key=lambda p: p.name
    )
    for path in files:
        file_names.append(path.name)
        try:
            movies.extend(parse_movie_file(path))
        except (InvalidMovieFile, OSError) as exc:
            file_errors.append(f"{path.name}: {exc}")
    return movies, file_names, file_errors


def index(request):
    # Источник вывода выбирается параметром ?source=file|db
    source = request.GET.get("source", SOURCE_FILE)
    if source not in (SOURCE_FILE, SOURCE_DB):
        source = SOURCE_FILE

    if request.method == "POST":
        form = MovieForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            movie = {
                "title": data["title"],
                "director": data["director"],
                "year": data["year"],
                "genre": data["genre"],
            }
            if data["storage"] == STORAGE_DB:
                try:
                    Movie.objects.create(**movie)
                except IntegrityError:
                    # Подстраховка на случай одновременного добавления такой же записи.
                    messages.warning(request, "Такой фильм уже есть в базе данных. Запись не добавлена.")
                else:
                    messages.success(request, f"Фильм «{movie['title']}» сохранён в базу данных.")
                return redirect(index_url(SOURCE_DB))
            filename = write_movie_file(movie)
            messages.success(request, f"Фильм сохранён в файл {filename}.")
            return redirect(index_url(SOURCE_FILE))
        # Форма с ошибками (в том числе «дубликат») показывается на странице.
        if request.POST.get("storage") == STORAGE_DB:
            source = SOURCE_DB
    else:
        form = MovieForm()

    context = {
        "form": form,
        "upload_form": MovieUploadForm(),
        "source": source,
    }
    if source == SOURCE_DB:
        query = request.GET.get("q", "").strip()
        db_movies = Movie.search(query)
        context.update({"db_movies": db_movies, "query": query})
    else:
        movies, file_names, file_errors = read_files()
        context.update({
            "movies": movies,
            "file_names": file_names,
            "file_errors": file_errors,
            "files_exist": bool(file_names),
        })
    return render(request, "movies/index.html", context)


@require_GET
def movie_search(request):
    """AJAX-поиск по текстовым полям (название, режиссёр, жанр) записей в БД."""
    query = request.GET.get("q", "").strip()
    movies = Movie.search(query)
    html = render_to_string(
        "movies/_db_rows.html", {"db_movies": movies, "query": query}, request=request
    )
    return JsonResponse({"html": html, "count": len(movies)})


def movie_edit(request, pk):
    movie = get_object_or_404(Movie, pk=pk)
    if request.method == "POST":
        form = MovieEditForm(request.POST, instance=movie)
        if form.is_valid():
            form.save()
            messages.success(request, f"Запись «{movie.title}» обновлена.")
            return redirect(index_url(SOURCE_DB))
    else:
        form = MovieEditForm(instance=movie)
    return render(request, "movies/movie_edit.html", {"form": form, "movie": movie})


@require_POST
def movie_delete(request, pk):
    movie = get_object_or_404(Movie, pk=pk)
    title = movie.title
    movie.delete()
    messages.success(request, f"Запись «{title}» удалена из базы данных.")
    return redirect(index_url(SOURCE_DB))


@require_http_methods(["POST"])
def upload_movie_file(request):
    form = MovieUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        for error in form.errors.get("file", []):
            messages.error(request, error)
        return redirect(index_url(SOURCE_FILE))

    uploaded = form.cleaned_data["file"]
    destination = DATA_DIR / safe_filename("json")
    try:
        raw = uploaded.read()
        # Сначала проверяем содержимое, до сохранения на диск.
        from .validators import parse_json
        parse_json(raw)
        destination.write_bytes(raw)
    except (InvalidMovieFile, OSError) as exc:
        # Если файл успел появиться, удаляем его при любой ошибке.
        try:
            destination.unlink(missing_ok=True)
        except OSError:
            pass
        messages.error(request, f"Файл не загружен: {exc}")
    else:
        messages.success(request, "Файл проверен и успешно загружен.")
    return redirect(index_url(SOURCE_FILE))

def download_example(request, extension):
    if extension != "json":
        return redirect("index")
    movie = {
        "title": "Интерстеллар",
        "director": "Кристофер Нолан",
        "year": 2014,
        "genre": "Фантастика",
    }
    content = json.dumps(movie, ensure_ascii=False, indent=4)
    response = HttpResponse(content, content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="example.json"'
    return response
