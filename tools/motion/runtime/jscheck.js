// Seek a built page with renderAt(t) at each time and print "t ok" or the error; page errors print as PAGEERROR.
//   node jscheck.js <chrome> <index.html> <t> [<t> ...]   (NODE_PATH must resolve puppeteer-core; collage.py sets it)
const puppeteer = require('puppeteer-core');
(async () => {
  const [exe, file, ...ts] = process.argv.slice(2);
  const b = await puppeteer.launch({ executablePath: exe, headless: true, args: ['--allow-file-access-from-files'] });
  const p = await b.newPage();
  p.on('pageerror', e => console.log('PAGEERROR', e.message));
  p.on('console', m => { if (m.type() === 'error') console.log('CONSOLE', m.text()); });
  await p.goto('file://' + file, { waitUntil: 'load' });
  for (const t of ts) {
    const r = await p.evaluate(t => { try { renderAt(+t); return 'ok'; } catch (e) { return e.message + ' @ ' + (e.stack || '').split('\n')[1]; } }, t);
    console.log(t, r);
  }
  await b.close();
})();
