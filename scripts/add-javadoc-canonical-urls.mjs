// Adds <link rel="canonical"> to the Javadoc pages in the build output, so that search engines
// show the latest version of a page instead of an old one. Runs as part of `make build`.
//
// Each page points to the newest released version that still has that page. The released versions
// and their order come from hugo.yaml, so a new release needs no extra step.
//
// Usage: node scripts/add-javadoc-canonical-urls.mjs <output-dir> [--check]
//   --check  only verify the pages, without changing them

import fs from 'node:fs';
import path from 'node:path';

const BASE_URL = 'https://kafka.apache.org';
const CANONICAL = /<link\b[^>]*\brel\s*=\s*["']?canonical\b[^>]*>/gi;
const REDIRECT = /<meta\b[^>]*http-equiv\s*=\s*["']?refresh\b/i;

const args = process.argv.slice(2);
const checkOnly = args.includes('--check');
const outputDir = args.find(arg => !arg.startsWith('--'));
if (!outputDir) {
  console.error('Usage: node scripts/add-javadoc-canonical-urls.mjs <output-dir> [--check]');
  process.exit(1);
}

// Released versions that have Javadoc, newest first.
function releasedVersions() {
  const config = fs.readFileSync('hugo.yaml', 'utf8');
  const latest = config.match(/^  latest_version:\s*"(\d+)"/m)?.[1];
  const block = config.match(/^  versions:\n((?:    .*\n|\s*\n)+)/m)?.[1] ?? '';
  const listed = [...block.matchAll(/^\s+url:\s*"?\/(\d+)\//gm)].map(match => match[1]);
  if (!listed.includes(latest)) {
    throw new Error(`latest_version "${latest}" is not in the versions list of hugo.yaml`);
  }
  const versions = listed.slice(listed.indexOf(latest)).filter(version => fs.existsSync(javadocDir(version)));
  if (versions.length === 0) {
    throw new Error(`No Javadoc found in ${outputDir}`);
  }
  if (versions[0] !== latest) {
    console.warn(`Warning: no Javadoc for latest version ${latest}, using ${versions[0]}`);
  }
  return versions;
}

function javadocDir(version) {
  return path.join(outputDir, version, 'javadoc');
}

function htmlFiles(dir) {
  return fs.readdirSync(dir, { recursive: true }).filter(file => file.endsWith('.html'));
}

// latin1 keeps every byte as it is, whatever encoding the page uses.
function read(file) {
  return fs.readFileSync(file, 'latin1');
}

function splitHead(html) {
  const end = html.search(/<\/head>/i);
  return end === -1 ? ['', html] : [html.slice(0, end), html.slice(end)];
}

// Newer Javadoc only has a redirect to index.html at overview-summary.html.
function targetPage(page) {
  return page === 'overview-summary.html' ? 'index.html' : page;
}

function addCanonicals(versions) {
  const newest = new Map();
  const pages = [];
  for (const version of versions) {
    for (const page of htmlFiles(javadocDir(version))) {
      const file = path.join(javadocDir(version), page);
      if (fs.statSync(file).size === 0) {
        continue;
      }
      pages.push({ file, page });
      if (!newest.has(page)) {
        newest.set(page, version);
      }
    }
  }
  for (const { file, page } of pages) {
    const target = targetPage(page);
    const tag = `<link rel="canonical" href="${BASE_URL}/${newest.get(target)}/javadoc/${target}">`;
    const [head, rest] = splitHead(read(file));
    fs.writeFileSync(file, head.replace(CANONICAL, '').replace(/<head\b[^>]*>/i, open => open + tag) + rest, 'latin1');
  }
  console.log(`Added canonical URLs to ${pages.length} Javadoc pages, latest version ${versions[0]}`);
}

// Reads every page again and returns the problems found.
function check(versions) {
  const problems = [];
  const targets = new Map();
  let checked = 0;

  const inspectTarget = url => {
    if (!targets.has(url)) {
      const file = path.join(outputDir, url.slice(BASE_URL.length));
      const html = url.startsWith(`${BASE_URL}/`) && fs.existsSync(file) ? read(file) : '';
      targets.set(url, html === '' ? 'is missing or empty' : REDIRECT.test(splitHead(html)[0]) ? 'is a redirect' : null);
    }
    return targets.get(url);
  };

  for (const version of versions) {
    for (const page of htmlFiles(javadocDir(version))) {
      const file = path.join(javadocDir(version), page);
      const html = read(file);
      if (html === '') {
        console.warn(`Warning: skipped empty file ${file}`);
        continue;
      }
      checked++;
      const tags = html.match(CANONICAL) ?? [];
      const inHead = splitHead(html)[0].match(CANONICAL) ?? [];
      if (tags.length !== 1 || inHead.length !== 1) {
        problems.push(`${file}: expected 1 canonical in <head>, found ${inHead.length} there and ${tags.length} in total`);
        continue;
      }
      const url = tags[0].match(/\bhref\s*=\s*["']([^"']*)["']/i)?.[1] ?? '';
      const targetProblem = inspectTarget(url);
      if (targetProblem) {
        problems.push(`${file}: canonical ${url} ${targetProblem}`);
        continue;
      }
      const target = targetPage(page);
      const newest = versions.find(v => {
        const stat = fs.statSync(path.join(javadocDir(v), target), { throwIfNoEntry: false });
        return stat !== undefined && stat.size > 0;
      });
      if (url !== `${BASE_URL}/${newest}/javadoc/${target}`) {
        problems.push(`${file}: canonical ${url} is not the newest version (${newest})`);
      }
    }
  }
  console.log(`Checked canonical URLs of ${checked} Javadoc pages: ${problems.length} problems`);
  return problems;
}

const versions = releasedVersions();
if (!checkOnly) {
  addCanonicals(versions);
}
const problems = check(versions);
if (problems.length > 0) {
  problems.slice(0, 20).forEach(problem => console.error(problem));
  if (problems.length > 20) {
    console.error(`... and ${problems.length - 20} more`);
  }
  process.exit(1);
}
