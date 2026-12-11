# Chinese Culinary Herbs: Kindle PDF builder
PY := .venv/bin/python

.PHONY: setup fonts pdf preview strict sketch clean

setup:            ## create venv + install Python deps (+ Pango via Homebrew)
	brew list pango >/dev/null 2>&1 || brew install pango
	python3 -m venv .venv
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r requirements.txt

fonts:            ## install Noto Serif/Sans CJK SC (sharp hanzi + pinyin tones)
	brew install --cask font-noto-serif-cjk-sc font-noto-sans-cjk-sc

pdf:              ## build Chinese_Herbs_Guide.pdf
	$(PY) build_guide.py

preview: pdf      ## build and open in Preview
	open Chinese_Herbs_Guide.pdf

strict:           ## fail on missing fields or any page overflow
	$(PY) build_guide.py --strict

# usage: make sketch PHOTO=photos/huangqi.jpg ID=huang-qi [MODE=stipple]
sketch:
	$(PY) prep_sketch.py "$(PHOTO)" $(ID) --mode $(or $(MODE),line)

clean:
	rm -f Chinese_Herbs_Guide.pdf preview.html
