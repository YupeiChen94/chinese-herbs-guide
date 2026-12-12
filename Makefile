# Chinese Culinary Herbs: Kindle PDF builder
PY := .venv/bin/python

.PHONY: setup fonts pdf preview strict sketch sketches recipes serve dish-prompt dish-prompts gps-check missing-photos urls clean

setup:            ## create venv + install Python deps (+ Pango via Homebrew)
	brew list pango >/dev/null 2>&1 || brew install pango
	python3 -m venv .venv
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r requirements.txt
	git config core.hooksPath .githooks   # pre-commit: strip GPS from photos

fonts:            ## install Noto Serif/Sans CJK SC (sharp hanzi + pinyin tones)
	brew install --cask font-noto-serif-cjk-sc font-noto-sans-cjk-sc

pdf:              ## build Chinese_Herbs_Guide.pdf
	$(PY) build_guide.py

preview: pdf      ## build and open in Preview
	open Chinese_Herbs_Guide.pdf

strict:           ## fail on missing fields or any page overflow
	$(PY) build_guide.py --strict

# Regenerate every sketch from the original photos using sketches.yaml, then rebuild.
sketches:
	$(PY) prep_sketch.py
	$(PY) build_guide.py

# One herb, e.g.  make sketch ID=hong-zao   (settings come from sketches.yaml)
sketch:
	$(PY) prep_sketch.py $(ID) --preview

# Recipe web pages (for Cozyla "Import Recipe"). BASE_URL = where the site is reached.
LAN_IP := $(shell ipconfig getifaddr en0 2>/dev/null)
BASE_URL ?= http://$(LAN_IP):8000/
recipes:
	$(PY) build_recipes.py --strict --base-url "$(BASE_URL)"

# Picture prompt for a recipe, copied to the clipboard for the Gemini app.
# Save the result as photos/dishes/<id>.jpg, e.g.  make dish-prompt ID=daikon-beef-rib-soup
dish-prompt:
	$(PY) dish_prompt.py $(ID)

# Prompts for every recipe that has no dish picture yet.
dish-prompts:
	@$(PY) dish_prompt.py --missing

# Every recipe's Cozyla import link (as published on GitHub Pages), flagging
# any whose latest change isn't live yet.
urls:
	@$(PY) list_recipe_urls.py

# Herbs still missing a photo or sketch, and recipes missing a dish picture.
missing-photos:
	@$(PY) missing_photos.py

# Report any tracked photo that still carries GPS/location metadata.
gps-check:
	$(PY) strip_gps.py --check

# Local preview only. Cozyla imports from GitHub Pages (its importer runs in
# Cozyla's cloud and can't reach this Mac). Ctrl-C to stop.
serve: recipes
	@echo "Preview at http://localhost:8000/  (Ctrl-C to stop)"
	$(PY) -m http.server 8000 --bind 0.0.0.0 --directory site

clean:
	rm -rf Chinese_Herbs_Guide.pdf preview.html site
