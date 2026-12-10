from datetime import date
from django import forms

from .models import Movie

STORAGE_FILE = "file"
STORAGE_DB = "db"
STORAGE_CHOICES = (
    (STORAGE_FILE, "Файл"),
    (STORAGE_DB, "База данных (SQLite)"),
)


class BaseMovieForm(forms.Form):
    """Общие поля и проверки для добавления и редактирования фильма."""

    title = forms.CharField(
        label="Название фильма", max_length=150,
        widget=forms.TextInput(attrs={"placeholder": "Например, Интерстеллар"})
    )
    director = forms.CharField(
        label="Режиссёр", max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "Имя режиссёра"})
    )
    year = forms.IntegerField(
        label="Год выпуска", min_value=1888, max_value=date.today().year + 5,
        widget=forms.NumberInput(attrs={"placeholder": "Например, 2014"})
    )
    genre = forms.CharField(
        label="Жанр", max_length=60,
        widget=forms.TextInput(attrs={"placeholder": "Фантастика"})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Классы Bootstrap для полей ввода (переключатели отрисовываются в шаблоне).
        for field in self.fields.values():
            if isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            elif not isinstance(field.widget, forms.RadioSelect):
                field.widget.attrs["class"] = "form-control"

    def clean_title(self):
        value = self.cleaned_data["title"].strip()
        if not value:
            raise forms.ValidationError("Укажите название фильма.")
        return value

    def clean_director(self):
        value = self.cleaned_data["director"].strip()
        if not value:
            raise forms.ValidationError("Укажите режиссёра.")
        return value

    def clean_genre(self):
        value = self.cleaned_data["genre"].strip()
        if not value:
            raise forms.ValidationError("Укажите жанр.")
        return value

    def check_duplicate(self, exclude_pk=None):
        data = self.cleaned_data
        if not all(k in data for k in ("title", "director", "year")):
            return  # у какого-то поля уже есть ошибка, дубликат не проверяем
        duplicate = Movie.find_duplicate(
            data["title"], data["director"], data["year"], exclude_pk=exclude_pk
        )
        if duplicate:
            raise forms.ValidationError(
                "Такой фильм уже есть в базе данных: «%(title)s», %(director)s, %(year)s. "
                "Запись не добавлена.",
                params={
                    "title": duplicate.title,
                    "director": duplicate.director,
                    "year": duplicate.year,
                },
            )


class MovieForm(BaseMovieForm):
    """Форма добавления: пользователь выбирает, куда сохранить данные."""

    storage = forms.ChoiceField(
        label="Куда сохранить", choices=STORAGE_CHOICES, initial=STORAGE_FILE,
        widget=forms.RadioSelect
    )
    export_format = forms.ChoiceField(
        label="Формат файла",
        choices=(("json", "JSON"),),
        required=False,
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("storage") == STORAGE_DB:
            self.check_duplicate()
        return cleaned


class MovieEditForm(BaseMovieForm):
    """Форма редактирования записи из БД (с проверкой значений и дубликатов)."""

    def __init__(self, *args, instance, **kwargs):
        self.instance = instance
        initial = kwargs.setdefault("initial", {})
        initial.update(
            title=instance.title, director=instance.director,
            year=instance.year, genre=instance.genre,
        )
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        self.check_duplicate(exclude_pk=self.instance.pk)
        return cleaned

    def save(self):
        for field in ("title", "director", "year", "genre"):
            setattr(self.instance, field, self.cleaned_data[field])
        self.instance.save()
        return self.instance


class MovieUploadForm(forms.Form):
    file = forms.FileField(
        label="Файл JSON",
        widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".json"}),
    )

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        if uploaded.size > 2 * 1024 * 1024:
            raise forms.ValidationError("Размер файла не должен превышать 2 МБ.")
        name = uploaded.name.lower()
        if not name.endswith(".json"):
            raise forms.ValidationError("Разрешены только файлы .json.")
        return uploaded
