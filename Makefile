# Сборка документов проекта.
# Статья, обзор GTAIC и презентация — XeLaTeX. Honey_v10.pptx остаётся исходником
# контента; его PDF-экспорт собирается отдельной целью pptx через LibreOffice.
# Готовые PDF копируются в pdf/ для просмотра прямо на GitHub.

ENGINE := xelatex
BUILD := $(abspath build)
PDF_DIR := pdf
SOFFICE ?= soffice

# Если XeLaTeX нет локально (как на nxs), презентация и заметки собираются на home.
REMOTE ?= home
REMOTE_DIR ?= /tmp/sci-studio-presentation

ARTICLE_TEX := article/article.tex
ARTICLE_PDF := build/article.pdf

SLIDES_TEX := review/obzor_gtaic_top40_honey_slides.tex
SLIDES_PDF := build/obzor_gtaic_top40_honey_slides.pdf

PRES_TEX := presentation/final_presentation.tex
PRES_DEPS := $(PRES_TEX) presentation/appendix.tex presentation/concepts.tex presentation/notes_content.tex $(wildcard article/figures/*.png)
PRES_PDF := build/final_presentation.pdf

NOTES_TEX := presentation/speaker_notes.tex
NOTES_DEPS := $(NOTES_TEX) presentation/notes_content.tex
NOTES_PDF := build/speaker_notes.pdf

# PPTX-исходник и его PDF-экспорт (для сверки с исходной версией).
PRES_SRC := presentation/Honey_v10.pptx
PPTX_PDF := build/Honey_v10.pdf

# Прежняя LaTeX-версия презентации (v9), оставлена для истории.
PRES_V9_TEX := presentation/v9/final_presentation.tex
PRES_V9_PDF := build/final_presentation_v9.pdf
NOTES_V9_TEX := presentation/v9/speaker_notes.tex presentation/v9/notes_content_v9.tex
NOTES_V9_PDF := build/speaker_notes_v9.pdf

DB := db/case_honey.db

.PHONY: all article slides presentation presentation-home notes notes-home pptx \
        presentation-v9 notes-v9 pdf db clean distclean

all: article slides presentation notes

article: $(ARTICLE_PDF)
slides: $(SLIDES_PDF)
presentation: $(PRES_PDF)
notes: $(NOTES_PDF)
pptx: $(PPTX_PDF)
presentation-v9: $(PRES_V9_PDF)
notes-v9: $(NOTES_V9_PDF)

# документы ищут figures/ и fonts/ относительно своей директории,
# поэтому собираем из article/ и review/ с выводом в ../build
$(ARTICLE_PDF): $(ARTICLE_TEX) $(wildcard article/figures/*.png)
	mkdir -p build
	cd article && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) article.tex
	cd article && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) article.tex

$(SLIDES_PDF): $(SLIDES_TEX) $(wildcard article/figures/*.png)
	mkdir -p build
	cd review && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) obzor_gtaic_top40_honey_slides.tex
	cd review && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) obzor_gtaic_top40_honey_slides.tex

# Презентация: Beamer. Локально — если есть XeLaTeX, иначе на home.
$(PRES_PDF): $(PRES_DEPS)
	@if command -v $(ENGINE) >/dev/null 2>&1; then \
	  mkdir -p build; \
	  cd presentation && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) final_presentation.tex && \
	  $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) final_presentation.tex; \
	else \
	  $(MAKE) presentation-home; \
	fi

presentation-home: $(PRES_DEPS)
	ssh $(REMOTE) 'rm -rf $(REMOTE_DIR) && mkdir -p $(REMOTE_DIR)/presentation $(REMOTE_DIR)/article'
	rsync -az presentation/final_presentation.tex presentation/appendix.tex presentation/concepts.tex presentation/notes_content.tex \
	  $(REMOTE):$(REMOTE_DIR)/presentation/
	rsync -az article/figures article/fonts $(REMOTE):$(REMOTE_DIR)/article/
	ssh $(REMOTE) 'cd $(REMOTE_DIR)/presentation && \
	  $(ENGINE) -interaction=nonstopmode -halt-on-error final_presentation.tex && \
	  $(ENGINE) -interaction=nonstopmode -halt-on-error final_presentation.tex'
	mkdir -p build
	rsync -az $(REMOTE):$(REMOTE_DIR)/presentation/final_presentation.pdf $(PRES_PDF)

$(NOTES_PDF): $(NOTES_DEPS)
	@if command -v $(ENGINE) >/dev/null 2>&1; then \
	  mkdir -p build; \
	  cd presentation && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) speaker_notes.tex && \
	  $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD) speaker_notes.tex; \
	else \
	  $(MAKE) notes-home; \
	fi

notes-home: $(NOTES_DEPS)
	ssh $(REMOTE) 'mkdir -p $(REMOTE_DIR)/presentation $(REMOTE_DIR)/article'
	rsync -az presentation/speaker_notes.tex presentation/notes_content.tex $(REMOTE):$(REMOTE_DIR)/presentation/
	rsync -az article/fonts $(REMOTE):$(REMOTE_DIR)/article/
	ssh $(REMOTE) 'cd $(REMOTE_DIR)/presentation && \
	  $(ENGINE) -interaction=nonstopmode -halt-on-error speaker_notes.tex && \
	  $(ENGINE) -interaction=nonstopmode -halt-on-error speaker_notes.tex'
	mkdir -p build
	rsync -az $(REMOTE):$(REMOTE_DIR)/presentation/speaker_notes.pdf $(NOTES_PDF)

$(PPTX_PDF): $(PRES_SRC)
	mkdir -p build
	rm -f build/Honey_v10.pdf
	$(SOFFICE) --headless --norestore --convert-to pdf --outdir build $(PRES_SRC)

# Прежняя LaTeX-презентация: два прохода XeLaTeX из presentation/v9/.
# Вывод в build/v9, чтобы не перезаписать PDF текущей презентации.
$(PRES_V9_PDF): $(PRES_V9_TEX) presentation/v9/notes_content_v9.tex $(wildcard article/figures/*.png)
	mkdir -p $(BUILD)/v9
	cd presentation/v9 && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD)/v9 final_presentation.tex
	cd presentation/v9 && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD)/v9 final_presentation.tex
	cp $(BUILD)/v9/final_presentation.pdf $(PRES_V9_PDF)

$(NOTES_V9_PDF): $(NOTES_V9_TEX)
	mkdir -p $(BUILD)/v9
	cd presentation/v9 && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD)/v9 speaker_notes.tex
	cd presentation/v9 && $(ENGINE) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILD)/v9 speaker_notes.tex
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
	rm -f presentation/v9/*.aux presentation/v9/*.log presentation/v9/*.out presentation/v9/*.toc presentation/v9/*.nav presentation/v9/*.snm presentation/v9/*.vrb

distclean: clean
	rm -rf build
