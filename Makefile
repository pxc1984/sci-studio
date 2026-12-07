# Сборка LaTeX-документов проекта. Компиляция — XeLaTeX (через Tectonic,
# если он установлен: подтягивает недостающие пакеты, делает нужное число
# проходов сам). Всё выводится в build/.

ifneq ($(shell command -v tectonic 2>/dev/null),)
  ENGINE := tectonic
else
  ENGINE := xelatex
endif

BUILD := $(abspath build)

ARTICLE_TEX := article/article.tex
ARTICLE_PDF := build/article.pdf

SLIDES_TEX := review/obzor_gtaic_top40_honey_slides.tex
SLIDES_PDF := build/obzor_gtaic_top40_honey_slides.pdf

DB := db/case_honey.db

.PHONY: all article slides db clean distclean

all: article

# документы ищут figures/ и fonts/ относительно своей директории,
# поэтому собираем из article/ и review/ с выводом в ../build
$(ARTICLE_PDF): $(ARTICLE_TEX) article/figures/markets.png article/figures/world.png
	mkdir -p build
ifeq ($(ENGINE),tectonic)
	cd article && tectonic --outdir ../build article.tex
else
	cd article && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) article.tex
	cd article && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) article.tex
endif

article: $(ARTICLE_PDF)

$(SLIDES_PDF): $(SLIDES_TEX)
	mkdir -p build
ifeq ($(ENGINE),tectonic)
	cd review && tectonic --outdir ../build obzor_gtaic_top40_honey_slides.tex
else
	cd review && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) obzor_gtaic_top40_honey_slides.tex
	cd review && xelatex -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) obzor_gtaic_top40_honey_slides.tex
endif

slides: $(SLIDES_PDF)

$(DB): data/raw/*.csv scripts/build_db.py
	python3 scripts/build_db.py

db: $(DB)

clean:
	rm -f build/*.aux build/*.log build/*.out build/*.toc build/*.fls build/*.fdb_latexmk
	rm -f article/*.aux article/*.log article/*.out article/*.toc
	rm -f review/*.aux review/*.log review/*.out review/*.toc

distclean: clean
	rm -rf build
