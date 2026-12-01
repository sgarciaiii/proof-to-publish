/* Drives a built film in headless Chrome, for what `hyperframes snapshot` cannot report: how long a frame takes.

   node tests/film_probe.cjs <film dir> '<json>'   json: {"runs": [[t, t, ...], ...], "shots": [{"t": 5, "path": "x.png"}], "hand": [t, ...]}

   Prints {runs: [[ms, ...], ...], fonts: n, boards: n, hand: [{x, y, lift, on}, ...]}. Seeks through seek(t, false), the same call the HyperFrames
   renderer makes: a bare seek(t) suppresses the onUpdate that paints (see reference_hyperframes_seek_traps). A canvas
   only records its commands until something needs the pixels, so each timing ends in a one-pixel read, which makes
   Chrome raster the frame; timing the seek alone reads about 0 ms whatever the frame costs. The film is served over
   local http because a read from a file:// page is refused. Run it through
   `npx --yes -p hyperframes@0.8.185 -c 'node tests/film_probe.cjs ...'`, which is how it finds puppeteer and Chrome. */
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { execSync } = require('node:child_process');

function findPuppeteer() {
  const bin = fs.realpathSync(execSync('command -v hyperframes', { encoding: 'utf8' }).trim());
  const modules = path.resolve(path.dirname(bin), '..', '..');
  return require(path.join(modules, 'puppeteer-core'));
}

function findChrome() {
  const root = path.join(os.homedir(), '.cache', 'hyperframes', 'chrome', 'chrome-headless-shell');
  const versions = fs.existsSync(root) ? fs.readdirSync(root).sort() : [];
  for (const v of versions.reverse()) {
    for (const sub of fs.readdirSync(path.join(root, v))) {
      const exe = path.join(root, v, sub, 'chrome-headless-shell');
      if (fs.existsSync(exe)) return exe;
    }
  }
  throw new Error(`no chrome-headless-shell under ${root}. Fix: run \`npx hyperframes@0.8.185 browser ensure\`.`);
}

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.png': 'image/png', '.svg': 'image/svg+xml' };

function serve(dir) {
  const server = http.createServer((req, res) => {
    const file = path.join(dir, decodeURIComponent(new URL(req.url, 'http://x').pathname));
    if (!file.startsWith(dir) || !fs.existsSync(file)) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream' });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((ok) => server.listen(0, '127.0.0.1', () => ok(server)));
}

(async () => {
  const [film, json] = process.argv.slice(2);
  const plan = JSON.parse(json);
  const data = fs.readFileSync(path.join(film, 'assets', 'film-data.js'), 'utf8');
  const frame = JSON.parse(data.slice(data.indexOf('{'), data.lastIndexOf('}') + 1)).frame;
  const puppeteer = findPuppeteer();
  const server = await serve(path.resolve(film));
  const browser = await puppeteer.launch({ executablePath: findChrome(), headless: true });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width: frame.w, height: frame.h, deviceScaleFactor: 1 });
    await page.goto(`http://127.0.0.1:${server.address().port}/index.html`, { waitUntil: 'load', timeout: 120000 });
    await page.evaluate(() => window.WB.ready);
    const out = { runs: [], fonts: await page.evaluate(() => document.fonts.size), boards: await page.evaluate(() => window.WB.boards.length) };
    for (const times of plan.runs || []) {
      out.runs.push(await page.evaluate((ts) => {
        const stage = document.getElementById('stage').getContext('2d');
        return ts.map((t) => {
          const t0 = performance.now();
          window.__timelines.main.seek(t, false);
          stage.getImageData(0, 0, 1, 1);
          return performance.now() - t0;
        });
      }, times));
    }
    out.hand = await page.evaluate((ts) => ts.map((t) => window.WB.handAt(t)), plan.hand || []);
    for (const shot of plan.shots || []) {
      await page.evaluate((t) => { window.__timelines.main.seek(t, false); }, shot.t);
      await page.screenshot({ path: shot.path });
    }
    process.stdout.write(JSON.stringify(out));
  } finally {
    await browser.close();
    server.close();
  }
})().catch((e) => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
