# Chinese Culinary Herbs: Kindle PDF builder
PY := .venv/bin/python

.PHONY: setup fonts pdf preview strict sketch sketches clean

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

# Convert every photo named after a herb id: photos/huang-qi.heic → images/huang-qi.png
# Per-herb style: name the file <id>.stipple.jpg to use stipple instead of line.
sketches:
	@ls photos/* >/dev/null 2>&1 || { echo "No photos in photos/ (name them <herb-id>.jpg/.heic)"; exit 1; }
	@for f in photos/*; do \
	  base=$$(basename "$$f"); stem=$${base%.*}; id=$${stem%.stipple}; \
	  mode=line; [ "$$id" != "$$stem" ] && mode=stipple; \
	  $(PY) prep_sketch.py "$$f" "$$id" --mode $$mode || exit 1; \
	done
	$(PY) build_guide.py

clean:
	rm -f Chinese_Herbs_Guide.pdf preview.html
