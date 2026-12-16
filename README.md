# Научная студия: Поиск экспортных рынков

Итоговый проект команды: **экспортный потенциал российского натурального мёда
(HS2017 040900)**. Курс ЦУ «Научная студия. Поиск экспортных рынков», осень 2026.

Команда: Юлия Сапунова, Игорь Мамаев, Богдан Маковский, Ирина Чеглова,
Виктория Белявцева. Научный руководитель: Михаил Фролов.

## Структура

```
article/            Итоговая научная статья по гайду LMS (LaTeX, XeLaTeX)
  article.tex       главный документ, собирается в build/article.pdf
  figures/          графики расчётов из ноутбука
  fonts/            CMU Unicode (cm-unicode), нужны XeLaTeX'у
presentation/       Beamer-презентация по шаблону «Пример_Презентации»:
                    final_presentation.tex — титул, оглавление, 4 смысловых раздела;
                    appendix.tex — 23 слайда приложения; notes_content.tex — заметки;
                    Honey_v10.pptx — исходник контента; v9/ — прежняя LaTeX-версия
review/             Обзор отчёта GTAIC Top-40 по импортёрам мёда (Beamer)
analysis/           Воспроизводимый ноутбук final_project.ipynb и таблицы
scripts/            Расчётный конвейер reproduce_analysis.py, сборка ноутбука и экспорт заметок из pptx
pdf/                Скомпилированные PDF для просмотра прямо на GitHub
build/              Артефакты сборки LaTeX (PDF хранятся в git)
data/raw/           Исходные CSV-выгрузки OEC
db/case_honey.db    Единая SQLite-база кейса
homework/           ДЗ по неделям (hw03, hw04, hw05, hw06, hw08, hw11)
seminars/           Семинарские блокноты и лонгриды
literature/         Статьи и рыночные обзоры, использованные в работе
Makefile            Сборка статьи, презентаций, PDF и базы
```

## Готовые документы

- [Статья (PDF)](pdf/article.pdf) - итоговый отчёт по гайду LMS, 29 с.
- [Презентация (PDF)](pdf/final_presentation.pdf) — Beamer по шаблону: титул, оглавление, 5 смысловых разделов, 18 основных слайдов и 23 слайда приложения.
- [Презентация (PPTX)](presentation/Honey_v10.pptx) — исходник Honey_v10 с заметками докладчика.
- [Заметки докладчика (PDF)](pdf/speaker_notes.pdf) — текст выступления по 18 основным слайдам.
- [Обзор отчёта GTAIC (PDF)](pdf/obzor_gtaic_top40_honey_slides.pdf) - сопоставление GTAIC с расчётами BACI.
- [Ноутбук с расчётами](analysis/final_project.ipynb) - данные OEC/BACI и World Bank WDI, кластеризация, гравитационная и панельная модели, стоимость доступа.

## Сборка

```bash
make            # статья, обзор GTAIC, презентация и заметки в build/
make pdf        # собрать документы и скопировать PDF в pdf/
make article    # только статью -> build/article.pdf
make slides     # только обзор GTAIC -> build/obzor_gtaic_top40_honey_slides.pdf
make presentation # Beamer -> build/final_presentation.pdf; нужен XeLaTeX, на nxs сборка уходит на home
make notes      # заметки докладчика -> build/speaker_notes.pdf
make pptx       # PDF-экспорт Honey_v10.pptx через LibreOffice Impress
make presentation-v9 # прежняя LaTeX-презентация -> build/final_presentation_v9.pdf
make notes-v9   # заметки прежней LaTeX-версии -> build/speaker_notes_v9.pdf
make db         # добавить новые CSV из data/raw/ в базу
make clean      # убрать временные файлы LaTeX
```

Для воспроизведения расчётов и пересборки ноутбука (требуется Python 3.11+ и пакеты из `requirements.txt`):

```bash
pip install -r requirements.txt
python3 scripts/build_notebook.py   # пересобрать и выполнить analysis/final_project.ipynb
```

## База данных

Единый источник - `db/case_honey.db` (SQLite, закоммичена в git).
Скрипт `scripts/build_db.py` идемпотентен: существующие таблицы не трогает,
новые CSV из `data/raw/` превращает в новые таблицы (имя таблицы равно имени файла).

Пересоздать таблицу с нуля: `python3 scripts/build_db.py --force`.

Основные таблицы (OEC / CEPII BACI, HS 040900, 2024):

- `trade_balance_honey_2024` - экспорт, импорт, баланс по странам, ECI, RCA
- `honey_export_matrix_ranking_2023/2024` - место мёда в экспортной матрице стран
- `russia_exported_products_2024` - товарная структура экспорта РФ (HS4)
- `russia_export_visualization_2024` - RCA, relatedness, PCI по HS4

Панель BACI за 2018-2024 годы и показатели World Bank WDI подтягиваются из API
в `scripts/reproduce_analysis.py`; ответы кэшируются в `data/cache/` (в git не попадает).
