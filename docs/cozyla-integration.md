> **Status (Dec 2026): URL import abandoned.** Cozyla's importer runs each
> recipe through its own interpretation: it merged same-meaning ingredients
> (light + dark soy sauce, scallion + scallion pancake), dropped notes after
> commas, showed 2½ as "21/2", converted grams to odd ounces, split long
> steps, and remapped names on save (lily bulb → fennel). Recipes are now
> entered by hand from the published pages. Notes below are kept for history.

# Cozyla recipe integration: research notes

Context handoff, researched 2026-12-11. The goal is to add and update recipes on
the family's Cozyla calendar (Meals app) from code, using the recipes and herbs
managed in this repo.

## Findings

- **Cozyla has no public API.** I found no developer docs, API, or official
  integration for creating or updating recipes, either on Cozyla's support site
  or anywhere else on the web.
- **The only way in is "Import Recipe" from a URL in the Meals app.** It works on
  Calendar+, Calendar+ 2, SE and Go. Steps: Recipe section → Import Recipe →
  paste URL → Import. The recipe then appears under "My Meals".
  - https://support.cozyla.com/hc/en-us/articles/40748196254619
  - https://support.cozyla.com/hc/en-us/articles/41586115650203 (troubleshooting: "Recipes Do Not Import")
  - https://support.cozyla.com/hc/en-us/articles/40429208413595
- **Unknown:** which page formats or sites the importer supports, and whether it
  brings in photos. Cozyla doesn't document this.

## Tested 2026-12-11 (results)

- **The importer runs on Cozyla's servers, not on the device.** A page served
  only on the home network was never requested (the import failed with "We're
  sorry but we couldn't import that URL"), even from the Cozyla Mac app on the
  same machine. Pages must be publicly reachable.
- **schema.org Recipe JSON-LD works.** Imported from a public URL, Cozyla
  picked up the title, all 8 ingredients and all 6 steps. No picture came
  through because the recipe had none.
- **Which source each field comes from** (diagnostic page whose JSON-LD and
  visible HTML differed): the **title and steps come from the JSON-LD**,
  **ingredients from the visible HTML** (parsed into name + quantity). So
  grouped ingredients carry their group in the line itself: "… (for dipping
  sauce)". Cozyla sometimes splits long steps into several.
- **Cozyla caches each URL it imports.** Re-importing a URL after the page
  changed returned the old content. Adding a query string (`?v=2`) fetched
  fresh content. So the build gives every recipe an import link with
  `?v=<hash of the page>`, which changes whenever the recipe (or a herb it
  uses) changes. The recipe list page and `make recipes` show the current link.
- **Only the title, picture, ingredients and steps are imported.** The
  description, notes and anything else on the page are dropped. So the build
  adds two extra final steps to the imported version: "Notes: …" and "Herb
  notes: …" (each tagged herb's `health.caution_short`). No link: Cozyla
  shows URLs as plain, unclickable text.
- **Re-importing does not update.** Importing the same URL again is refused
  with "This recipe is already in your collection." To pick up an edit, delete
  the recipe in Cozyla, then import the URL again. (This test used the same
  URL and title both times, so it's unknown whether Cozyla matches on the URL
  or the name. Keep both stable.)
- Hosting: GitHub Pages, published by `.github/workflows/pages.yml` on every
  push to `main`.
  Recipe URLs: `https://yupeichen94.github.io/chinese-herbs-guide/recipes/<id>.html`

## Recommended approach: publish recipe pages and import them by URL

1. Keep the recipes as structured data in this repo, for example a
   `recipes.yaml` next to `herbs.yaml`, or recipe entries that reference herb ids.
2. Write a script, ideally a new build target alongside `build_guide.py` and its
   Jinja2 templates, that renders one static HTML page per recipe. Each page
   embeds **schema.org `Recipe` JSON-LD** (`name`, `recipeIngredient`,
   `recipeInstructions`, `image`, `recipeYield`, `totalTime`, ...). That
   markup is what most recipe importers read.
3. Host the pages somewhere public, such as GitHub Pages, and import each URL
   in the Cozyla Meals app.
4. **Test with one page first** to confirm Cozyla's importer reads JSON-LD.

### Limitations

- **Adding recipes works, updating doesn't.** The import is almost certainly a
  one-time copy. To pick up an edit, delete the recipe in Cozyla and import the
  URL again. Keep each recipe's URL stable so re-importing stays simple.
- Every import is a manual tap in the app. There's no way to bulk-push.

## Options I considered and didn't recommend

- **Copying the Cozyla phone app's private API calls** (capturing its traffic
  with mitmproxy or Proxyman). This would allow real create and update, but
  the endpoints are undocumented and fragile, and using them may break
  Cozyla's terms of service. Only worth trying for personal use, and only if
  re-importing by URL becomes too painful.
- **Asking Cozyla support** whether an API or partner program exists. Worth
  doing; it costs nothing.
