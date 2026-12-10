import json
import tempfile
from pathlib import Path
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from . import views
from .models import Movie


def payload(**overrides):
    data = {
        "title": "Интерстеллар", "director": "Кристофер Нолан",
        "year": 2014, "genre": "Фантастика", "storage": "db", "export_format": "json",
    }
    data.update(overrides)
    return data


class SaveTests(TestCase):
    def test_save_to_db(self):
        response = self.client.post(reverse("index"), payload())
        self.assertRedirects(response, "/?source=db")
        self.assertEqual(Movie.objects.count(), 1)

    def test_duplicate_is_not_saved_and_message_shown(self):
        self.client.post(reverse("index"), payload())
        # другой регистр и лишние пробелы — всё равно дубликат
        response = self.client.post(
            reverse("index"), payload(title="  ИНТЕРСТЕЛЛАР ", director="кристофер  нолан")
        )
        self.assertEqual(Movie.objects.count(), 1)
        self.assertContains(response, "Такой фильм уже есть в базе данных")

    def test_same_title_other_year_is_allowed(self):
        self.client.post(reverse("index"), payload())
        self.client.post(reverse("index"), payload(year=2015))
        self.assertEqual(Movie.objects.count(), 2)

    def test_save_to_file(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(views, "DATA_DIR", Path(tmp)):
            response = self.client.post(reverse("index"), payload(storage="file"))
            self.assertRedirects(response, "/?source=file")
            files = list(Path(tmp).glob("*.json"))
            self.assertEqual(len(files), 1)
            self.assertEqual(json.loads(files[0].read_text(encoding="utf-8"))["year"], 2014)
        self.assertEqual(Movie.objects.count(), 0)

    def test_file_save_does_not_check_db(self):
        Movie.objects.create(title="Интерстеллар", director="Кристофер Нолан", year=2014, genre="Фантастика")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(views, "DATA_DIR", Path(tmp)):
            self.client.post(reverse("index"), payload(storage="file"))
            self.assertEqual(len(list(Path(tmp).glob("*.json"))), 1)

    def test_invalid_year_rejected(self):
        self.client.post(reverse("index"), payload(year=1500))
        self.assertEqual(Movie.objects.count(), 0)


class DisplayTests(TestCase):
    def test_db_source(self):
        Movie.objects.create(title="Начало", director="Нолан", year=2010, genre="Фантастика")
        response = self.client.get(reverse("index"), {"source": "db"})
        self.assertContains(response, "Начало")

    def test_file_source(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(views, "DATA_DIR", Path(tmp)):
            (Path(tmp) / "a.json").write_text(
                json.dumps({"title": "Из файла", "director": "Я", "year": 2000, "genre": "Драма"}),
                encoding="utf-8",
            )
            Movie.objects.create(title="Только-в-БД", director="Я", year=2001, genre="Драма")
            response = self.client.get(reverse("index"), {"source": "file"})
            self.assertContains(response, "Из файла")
            self.assertNotContains(response, "Только-в-БД")


class SearchTests(TestCase):
    def setUp(self):
        Movie.objects.create(title="Интерстеллар", director="Кристофер Нолан", year=2014, genre="Фантастика")
        Movie.objects.create(title="Брат", director="Алексей Балабанов", year=1997, genre="Драма")

    def search(self, q):
        response = self.client.get(reverse("movie_search"), {"q": q})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_case_insensitive_cyrillic(self):
        data = self.search("ИНТЕР")
        self.assertEqual(data["count"], 1)
        self.assertIn("Интерстеллар", data["html"])

    def test_search_by_director_and_genre(self):
        self.assertEqual(self.search("балабанов")["count"], 1)
        self.assertEqual(self.search("драма")["count"], 1)

    def test_empty_query_returns_all(self):
        self.assertEqual(self.search("")["count"], 2)

    def test_no_results(self):
        data = self.search("нет такого")
        self.assertEqual(data["count"], 0)
        self.assertIn("ничего не найдено", data["html"])

    def test_html_is_escaped(self):
        Movie.objects.create(title="<script>x</script>", director="A", year=2000, genre="B")
        self.assertNotIn("<script>x", self.search("script")["html"])


class EditDeleteTests(TestCase):
    def setUp(self):
        self.movie = Movie.objects.create(title="Брат", director="Алексей Балабанов", year=1997, genre="Драма")
        self.other = Movie.objects.create(title="Груз 200", director="Алексей Балабанов", year=2007, genre="Драма")

    def edit(self, **overrides):
        data = {"title": "Брат", "director": "Алексей Балабанов", "year": 1997, "genre": "Драма"}
        data.update(overrides)
        return self.client.post(reverse("movie_edit", args=[self.movie.pk]), data)

    def test_edit_page_opens(self):
        self.assertContains(self.client.get(reverse("movie_edit", args=[self.movie.pk])), "Брат")

    def test_edit_ok(self):
        response = self.edit(title="Брат 2", year=2000)
        self.assertRedirects(response, "/?source=db")
        self.movie.refresh_from_db()
        self.assertEqual((self.movie.title, self.movie.year), ("Брат 2", 2000))
        self.assertEqual(self.movie.title_key, "брат 2")  # ключ поиска обновился

    def test_edit_validation(self):
        for bad in ({"year": 1700}, {"year": "abc"}, {"title": "   "}, {"genre": ""}, {"director": "x" * 101}):
            with self.subTest(bad=bad):
                response = self.edit(**bad)
                self.assertEqual(response.status_code, 200)  # осталась форма с ошибками
                self.movie.refresh_from_db()
                self.assertEqual(self.movie.title, "Брат")

    def test_edit_into_duplicate_rejected(self):
        response = self.edit(title="груз 200", year=2007)
        self.assertContains(response, "Такой фильм уже есть")
        self.movie.refresh_from_db()
        self.assertEqual(self.movie.title, "Брат")

    def test_edit_without_changes_is_not_duplicate(self):
        self.assertRedirects(self.edit(), "/?source=db")

    def test_delete(self):
        response = self.client.post(reverse("movie_delete", args=[self.movie.pk]))
        self.assertRedirects(response, "/?source=db")
        self.assertFalse(Movie.objects.filter(pk=self.movie.pk).exists())

    def test_delete_requires_post(self):
        self.assertEqual(self.client.get(reverse("movie_delete", args=[self.movie.pk])).status_code, 405)
        self.assertTrue(Movie.objects.filter(pk=self.movie.pk).exists())

    def test_missing_record_404(self):
        self.assertEqual(self.client.get(reverse("movie_edit", args=[9999])).status_code, 404)
