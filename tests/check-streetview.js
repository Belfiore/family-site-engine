/* Every map pin has Street View data.
 *
 *   node tests/check-streetview.js
 *
 * build/validate.py stops a build when a place with coordinates has no streetView object.
 * tools/streetview-viewpoints.mjs gives that pin an object from its own coordinates, then
 * fills the panorama when a lookup says there is one. No imagery is saved, and the key
 * stays in the environment: these checks never call Google.
 *
 * Needs Node only. The places are made up here.
 */
const fs = require('fs'), path = require('path'), os = require('os'), cp = require('child_process');
const { ROOT, check, section, state } = require('./helpers');

const SECRET = 'sv-test-key-not-a-real-key';

function pin(id, extra) {
    return Object.assign({ id: id, name: id, lat: 51.5, lng: -0.1, streetView: null, events: [] }, extra);
}

function blank(p) {
    return { targetLat: p.lat, targetLng: p.lng, panoLat: null, panoLng: null, heading: null, pitch: 5, fov: 80, checked: false };
}

(async () => {
    const tool = await import(pathToFile(path.join(ROOT, 'tools', 'streetview-viewpoints.mjs')));

    section('A pin is a place with both coordinates, in the tool and in the build');
    const cases = [
        { lat: 1, lng: 2 },
        { lat: 0, lng: 0 },
        { lat: 1.5, lng: -0.1 },
        { lat: null, lng: 1 },
        { lat: 1, lng: null },
        { lat: 1 },
        {},
        { lat: '51', lng: 0 },
        { lat: true, lng: 1 },
    ];
    const py = cp.spawnSync('python3', ['-c', [
        'import json, sys',
        'sys.path.insert(0, "build")',
        'import validate',
        'cases = json.load(sys.stdin)',
        'json.dump([validate.is_map_pin(c) for c in cases], sys.stdout)',
    ].join('\n')], { input: JSON.stringify(cases), encoding: 'utf8', cwd: ROOT });
    check(py.status === 0, 'the build\'s pin test ran', py.stderr);
    const fromPy = JSON.parse(py.stdout || 'null');
    const fromJs = cases.map(tool.isMapPin);
    check(JSON.stringify(fromPy) === JSON.stringify(fromJs), 'the build and the tool agree on what a pin is', JSON.stringify({ fromPy, fromJs }));
    check(fromJs.filter(Boolean).length === 3, 'only the three places with numeric coordinates are pins');

    section('A pin with no streetView object is given one');
    const places = [pin('soho'), pin('leeds', { streetView: undefined }), pin('nowhere', { lat: null, lng: null }), pin('already', {
        streetView: { targetLat: 51.5, targetLng: -0.1, panoLat: 51.5001, panoLng: -0.1002, heading: 12, pitch: 10, fov: 80, checked: true, caption: 'The street' },
    })];
    delete places[1].streetView;
    let looked = [];
    const none = async (lat, lng) => { looked.push([lat, lng]); return { status: 'ZERO_RESULTS' }; };
    const dry = await tool.fillPlaces(places.map(p => JSON.parse(JSON.stringify(p))), { lookup: none, dry: true, today: '2026-12-11' });
    check(dry.added.slice().sort().join() === 'leeds,soho', 'a dry run would add an object for each pin that has none', dry.added.join(','));
    check(places[0].streetView === null && places[1].streetView === undefined, 'a dry run does not write the object');
    check(looked.length === 2, 'a dry run still asks where the panorama is, and skips a pin that already has one', String(looked.length));

    looked = [];
    const report = await tool.fillPlaces(places, { lookup: none, today: '2026-12-11' });
    check(JSON.stringify(places[0].streetView) === JSON.stringify(blank(places[0])), 'no panorama: the object is the pin, with the panorama fields empty', JSON.stringify(places[0].streetView));
    check(JSON.stringify(places[1].streetView) === JSON.stringify(blank(places[1])), 'a missing streetView is the same as null', JSON.stringify(places[1].streetView));
    check(places[2].streetView === null, 'a place with no coordinates is left alone');
    check(places[3].streetView.checked === true && places[3].streetView.caption === 'The street' && places[3].streetView.panoLat === 51.5001, 'a pin that already has a panorama is not redone');
    check(report.none.length === 2 && report.skipped.length === 1 && report.set.length === 0, 'the report names the gap and the skip', JSON.stringify(report));
    check(!JSON.stringify(places).includes(SECRET), 'the written places do not contain a key');

    section('A panorama is recorded on the object, and the view stays unchecked');
    const open = [pin('soho')];
    const found = await tool.fillPlaces(open, {
        lookup: async () => ({ status: 'OK', location: { lat: 51.5004, lng: -0.0995 }, date: '2024-06' }),
        today: '2026-12-11', radius: 50,
    });
    const sv = open[0].streetView;
    check(sv.targetLat === 51.5 && sv.targetLng === -0.1 && sv.pitch === 5 && sv.fov === 80, 'the target stays the pin, with pitch 5 and fov 80', JSON.stringify(sv));
    check(sv.panoLat === 51.5004 && sv.panoLng === -0.0995 && sv.captureDate === '2024-06' && sv.checked === false, 'the panorama is stored and not marked checked', JSON.stringify(sv));
    check(typeof sv.heading === 'number' && sv.method.includes('2026-12-11') && sv.method.includes('50 m') && !sv.method.includes('\u2014'), 'the heading and the note come from the metadata', sv.method);
    check(found.set.length === 1 && found.added.length === 1, 'adding the object and setting the viewpoint are both reported');

    const close = [pin('door', { lat: 51.5, lng: -0.1 })];
    await tool.fillPlaces(close, { lookup: async () => ({ status: 'OK', location: { lat: 51.5, lng: -0.1 }, date: '2020-01' }), today: '2026-12-11' });
    check(close[0].streetView.heading === null && close[0].streetView.panoLat === 51.5, 'a panorama on the pin itself has no heading');

    const kept = [pin('shop', { streetView: { targetLat: 51.5, targetLng: -0.12, panoLat: null, panoLng: null, heading: null, pitch: 10, fov: 80, checked: false, caption: 'The shop', subject: 'site only' } })];
    await tool.fillPlaces(kept, { lookup: async () => ({ status: 'OK', location: { lat: 51.5002, lng: -0.119 }, date: '2019-05' }), today: '2026-12-11' });
    check(kept[0].streetView.caption === 'The shop' && kept[0].streetView.subject === 'site only' && kept[0].streetView.pitch === 10, 'an existing note and pitch stay', JSON.stringify(kept[0].streetView));
    check(kept[0].streetView.panoLat === 51.5002 && kept[0].streetView.checked === false, 'the panorama is filled in on the object that was already there');

    const only = [pin('soho'), pin('leeds')];
    await tool.fillPlaces(only, { lookup: none, only: new Set(['leeds']) });
    check(only[0].streetView === null && only[1].streetView && only[1].streetView.pitch === 5, '--only leaves the other pins untouched');

    section('The key stays out of the command\'s output and out of the file');
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'sv-'));
    const site = path.join(tmp, 'site');
    fs.mkdirSync(path.join(site, 'data'), { recursive: true });
    const file = path.join(site, 'data', 'places.json');
    const before = JSON.stringify({ places: [pin('soho')] }, null, 1) + '\n';
    fs.writeFileSync(file, before);
    const noKey = cp.spawnSync(process.execPath, [path.join(ROOT, 'tools', 'streetview-viewpoints.mjs'), '--site', site], { encoding: 'utf8' });
    check(noKey.status === 1 && /GOOGLE_STREETVIEW_KEY/.test(noKey.stderr), 'without a key the command stops and says to set one');
    check(fs.readFileSync(file, 'utf8') === before, 'without a key the file is not written');

    const missing = cp.spawnSync(process.execPath, [path.join(ROOT, 'tools', 'streetview-viewpoints.mjs'), '--site', path.join(tmp, 'missing')], {
        encoding: 'utf8', env: Object.assign({}, process.env, { GOOGLE_STREETVIEW_KEY: SECRET }),
    });
    const leaked = (missing.stdout + missing.stderr).includes(SECRET);
    check(missing.status === 1 && !leaked, 'a failed run does not print the key');
    check(!fs.existsSync(path.join(tmp, 'missing', 'data', 'places.json')), 'a failed run does not create a places file');

    console.log(state.failures ? `\n${state.failures} failed` : '\nall passed');
    process.exit(state.failures ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });

function pathToFile(p) { return require('url').pathToFileURL(p).href; }
