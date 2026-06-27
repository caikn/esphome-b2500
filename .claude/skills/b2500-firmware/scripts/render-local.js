#!/usr/bin/env node
/**
 * Render a B2500 device.yaml from a plain JSON config — local-build path.
 *
 * scripts/render.js (the upstream one) expects an AES-encrypted config
 * blob from the web app. For local building we just want:
 *
 *     node render-local.js <config.json> [device.yaml]
 *
 * Reads {config, secrets?} OR just {config-fields...} and writes
 * device.yaml in the repo root.
 */
const fs = require('fs');
const path = require('path');

if (process.argv.length < 3) {
  console.error('usage: render-local.js <config.json> [device.yaml]');
  process.exit(1);
}

const repoRoot = path.resolve(__dirname, '..', '..', '..', '..');

// Pull nunjucks from the repo's node_modules so the script works no matter
// where it lives. If npm install hasn't been run, fail fast with a hint.
let nunjucks;
try {
  nunjucks = require(path.join(repoRoot, 'node_modules', 'nunjucks'));
} catch (e) {
  console.error(`Cannot find nunjucks in ${repoRoot}/node_modules.`);
  console.error('Run `npm install` in the repo root first.');
  process.exit(1);
}
const configPath = path.resolve(process.argv[2]);
const outPath = path.resolve(process.argv[3] || path.join(repoRoot, 'device.yaml'));

const raw = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
// Accept either {config: {...}} (web-app shape) or just {...} (flat).
const config = raw.config || raw;

const templates = {
  v1: path.join(repoRoot, 'src', 'template.jinja2'),
  v2: path.join(repoRoot, 'src', 'template_v2.jinja2'),
  'v2-minimal': path.join(repoRoot, 'src', 'template_v2_minimal.jinja2'),
};
const tplPath = templates[config.template_version];
if (!tplPath) {
  console.error(`Unknown template_version: ${config.template_version}`);
  console.error('Expected one of: v1, v2, v2-minimal');
  process.exit(1);
}

const tpl = fs.readFileSync(tplPath, 'utf-8');
nunjucks.configure({ autoescape: false })
  .addGlobal('git_sha', process.env.GITHUB_SHA || 'local')
  .addGlobal('automated_build', false);

fs.writeFileSync(outPath, nunjucks.renderString(tpl, config));
console.log(`Wrote ${outPath} (template: ${config.template_version})`);
