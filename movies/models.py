from django.db import models


def normalize(value):
    """Приводит строку к виду для сравнения и поиска.

    SQLite сравнивает без учёта регистра только латиницу, поэтому
    для кириллицы используем заранее приведённые к нижнему регистру копии полей.
    """
    return " ".join(str(value).split()).casefold()


class Movie(models.Model):
    title = models.CharField("Название фильма", max_length=150)
    director = models.CharField("Режиссёр", max_length=100)
    year = models.PositiveSmallIntegerField("Год выпуска")
    genre = models.CharField("Жанр", max_length=60)

    # Служебные поля: нормализованные копии текста для поиска и проверки дубликатов.
    title_key = models.CharField(max_length=150, editable=False, db_index=True)
    director_key = models.CharField(max_length=100, editable=False, db_index=True)
    genre_key = models.CharField(max_length=60, editable=False, db_index=True)

    created_at = models.DateTimeField("Добавлен", auto_now_add=True)

    class Meta:
        ordering = ["title", "year"]
        verbose_name = "фильм"
        verbose_name_plural = "фильмы"
        constraints = [
            models.UniqueConstraint(
                fields=["title_key", "director_key", "year"],
                name="unique_movie_title_director_year",
            )
        ]

    def save(self, *args, **kwargs):
        self.title_key = normalize(self.title)
        self.director_key = normalize(self.director)
        self.genre_key = normalize(self.genre)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} ({self.year})"

    @classmethod
    def find_duplicate(cls, title, director, year, exclude_pk=None):
        """Ищет фильм с тем же названием, режиссёром и годом (без учёта регистра и лишних пробелов)."""
        qs = cls.objects.filter(
            title_key=normalize(title),
            director_key=normalize(director),
            year=year,
        )
        if exclude_pk is not None:
            qs = qs.exclude(pk=exclude_pk)
        return qs.first()

    @classmethod
    def search(cls, query):
        """Поиск по текстовым полям: название, режиссёр, жанр."""
        query = normalize(query)
        if not query:
            return cls.objects.all()
        return cls.objects.filter(
            models.Q(title_key__contains=query)
            | models.Q(director_key__contains=query)
            | models.Q(genre_key__contains=query)
        )
