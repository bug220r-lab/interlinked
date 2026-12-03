// Pure validation against the installed StarNet importer. Never import/save/run.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const [installedRoot, recipeFile, catalogFile, outputFile] = process.argv.slice(2);
if (!installedRoot || !recipeFile) throw new Error('Usage: node validate_recipe.js <StarNet root> <recipe.json> [catalog.json output.txt]');
const recipes = require(path.join(path.resolve(installedRoot), 'frontend', 'app', 'recipes.js'));
const parsed = JSON.parse(fs.readFileSync(recipeFile, 'utf8'));
const validation = recipes.validateImport(parsed);
if (!validation.ok) throw new Error(validation.error);
if (validation.recipe.name !== parsed.name || validation.recipe.cadence != null) throw new Error('Recipe name/cadence was changed by importer');
if (catalogFile || outputFile) {
  if (!catalogFile || !outputFile) throw new Error('Both catalog and new output file are required');
  const data = fs.readFileSync(catalogFile, 'utf8');
  const catalog = JSON.parse(data);
  if (catalog.format !== 'interlinked-starnet-catalog-data-v1') throw new Error('Expected reviewed catalog data');
  const prompt = recipes.fillTask(validation.recipe, { catalog_snapshot: data });
  if (!prompt.includes(catalog.observedAt) || prompt.includes('{catalog_snapshot}')) throw new Error('Recipe substitution failed');
  fs.writeFileSync(outputFile, prompt, { flag: 'wx', encoding: 'utf8' });
}
process.stdout.write(JSON.stringify({ valid: true, name: validation.recipe.name,
  parameters: validation.recipe.params.map(p => p.key), saved: false, launched: false }) + '\n');
