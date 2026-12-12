# Notes for Claude

## Personal context (local only)
If `private/nutrition-profile.md` exists, read it before designing or
changing recipes, portions, grocery lists or batch-prep plans: it has the
user's training schedule and daily protein/carb/hydration targets. It is
git-ignored on purpose. The current week plan (grid, prep sessions, grocery
list) is `private/meal-plan-week.md`; keep it in sync when recipes change. **This repo is public:** never commit it, quote its
personal details in tracked files, commits, PRs or the published site.

## Recipes (recipes.yaml → GitHub Pages → Cozyla)
- Format is documented at the top of `recipes.yaml`. Tag guide herbs as
  `herb: <id>` (never plain text); the build warns otherwise.
- Every recipe gets a `photo:` block (for `make dish-prompt ID=…`).
- Cozyla imports only title, picture, ingredients (from the visible page) and
  steps (from JSON-LD); notes and herb cautions travel as extra final steps.
  It caches each URL: give the user the `?v=` import link printed by
  `make urls` (matches the live site; flags links not deployed yet) after
  every change.
- After pushing, wait for the Pages run and confirm the live page updated.
- Cozyla's ingredient parser quirks (handled in build_recipes.py): nested
  parentheses leave a stray ")"; Cozyla displays any mixed amount ("2½",
  "2 1/2", even "2.5") as "21/2", so an ingredient line must START with a
  whole number or a simple fraction (prefer rounding to a whole cup/lb over
  switching units); the build fails otherwise. Mixed numbers later in the line are fine. Keep ingredient notes short and avoid
  a long comma-filled "(…)" followed by another "(…)".
- Cozyla also merges ingredient lines with the same base name (light + dark
  soy sauce → one "soy sauce"), keeping one amount. The build fails on such
  pairs: combine them into one line ("4 tbsp soy sauce, 3 light and 1 dark")
  and put per-step amounts in the steps.
- Cozyla splits a long step (past ~240 chars) into one step per sentence.
  Each step must be one sentence or ≤200 chars (STEP_LIMIT; the build fails
  otherwise). Generated Note / Herb note steps are split automatically.
- Every ingredient line starts with an amount ("1 small handful…", "3 drops…",
  "Pinch of…"); Cozyla dropped vague "(optional)" lines. Don't put a
  tsp/tbsp/cup amount in parentheses (Cozyla used "(1 tsp …)" as the
  quantity) and avoid ", or …" alternatives that could become the name.
- Cozyla merges ingredients it considers the same thing, by meaning: exact
  names, a name inside another ("scallion" / "scallion pancake") and even
  synonyms ("green onion" / "scallion pancake"). It also strips words it
  takes for adjectives ("chili crisp" → "chili", "red dates" → "dates").
- Cozyla units: oz lb g kg · tsp Tbsp cup fl oz pt qt gal ml L · each can
  jar packet cube pack box bag sack pouch bottle tub tray roll bundle sleeve
  case carton · clove head bunch sprig stalk bulb loaf root pod cluster crown
  ear · piece slice pinch dash handful drop stick scoop portion serving wedge
  strip fillet sheet patty. Use these (or a bare count) after the amount, not
  "small handful", "heaping tbsp", "round". On save Cozyla may also remap
  names to its catalog (lily bulb → fennel!), so check saved recipes.
- Lead every ingredient with the recipe TOTAL: Cozyla drops "plus 2 more for
  blanching" and "per serving" detail after the first number (build fails on
  those). Write "7 slices ginger, 2 for blanching and 5 for the braise",
  "8 cups cooked rice, 2 cups per serving".

## Photos
- The pre-commit hook strips GPS; `make gps-check` audits. Sketch settings
  live in `sketches.yaml`; originals in `photos/` are never edited.

## Herb guide PDF
- `make strict` must pass: every herb fits one Kindle page.
- Index pages pick their own density (AZ_COLS / DISH_COLS in build_guide.py);
  don't hand-tune them when adding herbs.
- `make missing-photos` lists herbs/recipes still needing pictures.
