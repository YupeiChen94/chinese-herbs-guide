# Notes for Claude

## Personal context (local only)
If `private/nutrition-profile.md` exists, read it before designing or
changing recipes, portions, grocery lists or batch-prep plans: it has the
user's training schedule and daily protein/carb/hydration targets. It is
git-ignored on purpose. The current week plan (grid, prep sessions, grocery
list) is `private/meal-plan-week.md`; keep it in sync when recipes change. **This repo is public:** never commit it, quote its
personal details in tracked files, commits, PRs or the published site.

## Recipes (recipes.yaml → GitHub Pages)
- Format is documented at the top of `recipes.yaml`. Tag guide herbs as
  `herb: <id>` (never plain text); the build warns otherwise.
- Every recipe gets a `photo:` block (for `make dish-prompt ID=…`).
- The user enters recipes into Cozyla by hand from the published pages (its
  URL importer was abandoned: see docs/cozyla-integration.md). Write for a
  human: ingredient amounts as recipe totals ("7 slices ginger, 2 for
  blanching…"), cups/spoons and lb/oz rather than grams, "(optional)" on
  optional items, short one-action steps.
- After pushing, wait for the Pages run and confirm the live page updated.

## Photos
- The pre-commit hook strips GPS; `make gps-check` audits. Sketch settings
  live in `sketches.yaml`; originals in `photos/` are never edited.

## Herb guide PDF
- `make strict` must pass: every herb fits one Kindle page.
- Index pages pick their own density (AZ_COLS / DISH_COLS in build_guide.py);
  don't hand-tune them when adding herbs.
- `make missing-photos` lists herbs/recipes still needing pictures.
