# Сборка документов проекта.
# Статья и обзор GTAIC — XeLaTeX. Презентация Honey_v10 — pptx, PDF через LibreOffice.
# Готовые PDF копируются в pdf/ для просмотра прямо на GitHub.

ENGINE := xelatex
BUILD := $(abspath build)
PDF_DIR := pdf
SOFFICE ?= soffice

ARTICLE_TEX := article/article.tex
ARTICLE_PDF := build/article.pdf

SLIDES_TEX := review/obzor_gtaic_top40_honey_slides.tex
SLIDES_PDF := build/obzor_gtaic_top40_honey_slides.pdf

PRES_SRC := presentation/Honey_v10.pptx
PRES_PDF := build/final_presentation.pdf

NOTES_SRC := presentation/Honey_v10.pptx
NOTES_SCRIPT := scripts/export_pptx_notes.py
NOTES_PDF := build/speaker_notes.pdf

# Прежняя LaTeX-версия презентации (v9), оставлена для истории.
PRES_V9_TEX := presentation/final_presentation.tex
PRES_V9_PDF := build/final_presentation_v9.pdf
NOTES_V9_TEX := presentation/speaker_notes.tex presentation/notes_content.tex
NOTES_V9_PDF := build/speaker_notes_v9.pdf

DB := db/case_honey.db

.PHONY: all article slides presentation notes presentation-v9 notes-v9 pdf clean distclean

all: article slides presentation notes

article: $(ARTICLE_PDF)
slides: $(SLIDES_PDF)
presentation: $(PRES_PDF)
notes: $(NOTES_PDF)
presentation-v9: $(PRES_V9_PDF)
notes-v9: $(NOTES_V9_PDF)

# документы ищут figures/ и fonts/ относительно своей директории,
# поэтому собираем из article/ и review/ с выводом в ../build
$(ARTICLE_PDF): $(ARTICLE_TEX) $(wildcard article/figures/*.png)
	mkdir -p build
	cd article && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) article.tex
	cd article && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) article.tex

$(SLIDES_PDF): $(SLIDES_TEX) $(wildcard article/figures/*.png)
	mkdir -p build
	cd review && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) obzor_gtaic_top40_honey_slides.tex
	cd review && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) obzor_gtaic_top40_honey_slides.tex

$(PRES_PDF): $(PRES_SRC)
	mkdir -p build
	rm -f build/Honey_v10.pdf
	$(SOFFICE) --headless --norestore --convert-to pdf --outdir build $(PRES_SRC)
	mv build/Honey_v10.pdf $(PRES_PDF)

$(NOTES_PDF): $(NOTES_SRC) $(NOTES_SCRIPT)
	python3 $(NOTES_SCRIPT) $(NOTES_SRC) $(NOTES_PDF) --slides 16

# Прежняя LaTeX-презентация: два прохода XeLaTeX из presentation/.
# Вывод в build/v9, чтобы не перезаписать PDF текущей презентации.
$(PRES_V9_PDF): $(PRES_V9_TEX) presentation/notes_content.tex $(wildcard article/figures/*.png)
	mkdir -p $(BUILD)/v9
	cd presentation && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD)/v9 final_presentation.tex
	cd presentation && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD)/v9 final_presentation.tex
	cp $(BUILD)/v9/final_presentation.pdf $(PRES_V9_PDF)

$(NOTES_V9_PDF): $(NOTES_V9_TEX)
	mkdir -p $(BUILD)/v9
	cd presentation && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD)/v9 speaker_notes.tex
	cd presentation && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD)/v9 speaker_notes.tex
	cp $(BUILD)/v9/speaker_notes.pdf $(NOTES_V9_PDF)

pdf: all
	mkdir -p $(PDF_DIR)
	cp $(ARTICLE_PDF) $(SLIDES_PDF) $(PRES_PDF) $(NOTES_PDF) $(PDF_DIR)/

$(DB): data/raw/*.csv scripts/build_db.py
	python3 scripts/build_db.py

db: $(DB)

clean:
	rm -f build/*.aux build/*.log build/*.out build/*.toc build/*.fls build/*.fdb_latexmk build/*.nav build/*.snm build/*.vrb
	rm -rf build/v9
	rm -f article/*.aux article/*.log article/*.out article/*.toc
	rm -f review/*.aux review/*.log review/*.out review/*.toc review/*.nav review/*.snm review/*.vrb
	rm -f presentation/*.aux presentation/*.log presentation/*.out presentation/*.toc presentation/*.nav presentation/*.snm presentation/*.vrb

distclean: clean
	rm -rf build
