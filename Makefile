# Сборка LaTeX-документов проекта. Компиляция: XeLaTeX (2 прохода).
# Готовые PDF копируются в pdf/ для просмотра прямо на GitHub.

ENGINE := xelatex
BUILD := $(abspath build)
PDF_DIR := pdf

ARTICLE_TEX := article/article.tex
ARTICLE_PDF := build/article.pdf

SLIDES_TEX := review/obzor_gtaic_top40_honey_slides.tex
SLIDES_PDF := build/obzor_gtaic_top40_honey_slides.pdf

PRES_TEX := presentation/final_presentation.tex
PRES_PDF := build/final_presentation.pdf

DB := db/case_honey.db

.PHONY: all article slides presentation pdf clean distclean

all: article slides presentation

article: $(ARTICLE_PDF)
slides: $(SLIDES_PDF)
presentation: $(PRES_PDF)

# документы ищут figures/ и fonts/ относительно своей директории,
# поэтому собираем из article/, review/ и presentation/ с выводом в ../build
$(ARTICLE_PDF): $(ARTICLE_TEX) $(wildcard article/figures/*.png)
	mkdir -p build
	cd article && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) article.tex
	cd article && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) article.tex

$(SLIDES_PDF): $(SLIDES_TEX) $(wildcard article/figures/*.png)
	mkdir -p build
	cd review && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) obzor_gtaic_top40_honey_slides.tex
	cd review && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) obzor_gtaic_top40_honey_slides.tex

$(PRES_PDF): $(PRES_TEX) $(wildcard article/figures/*.png)
	mkdir -p build
	cd presentation && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) final_presentation.tex
	cd presentation && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) final_presentation.tex

pdf: all
	mkdir -p $(PDF_DIR)
	cp $(ARTICLE_PDF) $(SLIDES_PDF) $(PRES_PDF) $(PDF_DIR)/

$(DB): data/raw/*.csv scripts/build_db.py
	python3 scripts/build_db.py

db: $(DB)

clean:
	rm -f build/*.aux build/*.log build/*.out build/*.toc build/*.fls build/*.fdb_latexmk build/*.nav build/*.snm build/*.vrb
	rm -f article/*.aux article/*.log article/*.out article/*.toc
	rm -f review/*.aux review/*.log review/*.out review/*.toc review/*.nav review/*.snm review/*.vrb
	rm -f presentation/*.aux presentation/*.log presentation/*.out presentation/*.toc presentation/*.nav presentation/*.snm presentation/*.vrb

distclean: clean
	rm -rf build
