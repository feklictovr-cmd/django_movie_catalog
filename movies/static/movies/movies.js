// AJAX-поиск по записям базы данных и окно подтверждения удаления.
(function () {
    "use strict";

    // --- Поиск ---
    var input = document.getElementById("search-input");
    if (input) {
        var body = document.getElementById("movies-body");
        var counter = document.getElementById("search-count");
        var spinner = document.getElementById("search-spinner");
        var form = document.getElementById("search-form");
        var timer = null;
        var lastRequest = 0;

        // Живой поиск работает через AJAX, поэтому отправку формы перехватываем.
        form.addEventListener("submit", function (event) {
            event.preventDefault();
            search();
        });

        input.addEventListener("input", function () {
            clearTimeout(timer);
            timer = setTimeout(search, 250); // небольшая задержка, чтобы не слать запрос на каждую букву
        });

        function search() {
            var requestId = ++lastRequest;
            var url = input.dataset.searchUrl + "?q=" + encodeURIComponent(input.value);
            spinner.classList.remove("d-none");

            fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" } })
                .then(function (response) {
                    if (!response.ok) { throw new Error("HTTP " + response.status); }
                    return response.json();
                })
                .then(function (data) {
                    if (requestId !== lastRequest) { return; } // пришёл устаревший ответ
                    body.innerHTML = data.html;
                    counter.textContent = data.count;
                })
                .catch(function () {
                    if (requestId !== lastRequest) { return; }
                    body.innerHTML = '<tr><td colspan="5" class="text-center text-danger py-4">' +
                        "Не удалось выполнить поиск. Попробуйте ещё раз.</td></tr>";
                })
                .finally(function () {
                    if (requestId === lastRequest) { spinner.classList.add("d-none"); }
                });
        }
    }

    // --- Удаление: одно модальное окно для всех строк (в том числе подгруженных через AJAX) ---
    var modal = document.getElementById("deleteModal");
    if (modal) {
        modal.addEventListener("show.bs.modal", function (event) {
            var button = event.relatedTarget;
            document.getElementById("delete-form").action = button.dataset.deleteUrl;
            document.getElementById("delete-title").textContent = button.dataset.title;
        });
    }

    // Поле «Формат файла» нужно только при сохранении в файл.
    var group = document.getElementById("export-format-group");
    var radios = document.querySelectorAll('input[name="storage"]');
    if (group && radios.length) {
        var toggle = function () {
            var checked = document.querySelector('input[name="storage"]:checked');
            group.classList.toggle("d-none", !!checked && checked.value === "db");
        };
        radios.forEach(function (r) { r.addEventListener("change", toggle); });
        toggle();
    }
})();
