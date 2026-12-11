#!/usr/bin/env node
// Fills in the Street View viewpoints in data/places.json from Google's Street View Image
// Metadata endpoint, which returns where the nearest panorama is and when it was taken. It
// never downloads or saves any imagery.
//
//   GOOGLE_STREETVIEW_KEY=... node path/to/engine/tools/streetview-viewpoints.mjs --site .        write data/places.json
//   GOOGLE_STREETVIEW_KEY=... node path/to/engine/tools/streetview-viewpoints.mjs --site . --dry  print what would change
//   options: --site <folder> (the site, default the current folder)   --only id,id   --radius 50 (metres)
//            --force (redo places that already have a panorama)
//
// The key comes from the environment and must never be committed. Use a key of its own,
// restricted to the Street View Static API, not the browser key in site.config.json.
//
// Every map pin (a place with lat and lng, the same test as build/validate.py) gets a streetView
// object. A pin that has none is given one from its own coordinates: targetLat and targetLng from
// the pin, panoLat, panoLng and heading null until a panorama is found, pitch 5, fov 80, and
// checked false. A place with no coordinates is left alone.
// For each pin it then records panoLat and panoLng (the panorama), captureDate (its month), and
// heading (from the panorama to the place), when Google has one within the radius. If Google has
// none, the object stays and the panorama fields stay empty: the page says nothing about the gap.
// Every viewpoint stays checked: false until someone has looked at the view and confirmed it.

import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const toRad = (d) => d * Math.PI / 180;
// initial bearing from a to b, degrees clockwise from north
function bearing(a, b) {
    const f1 = toRad(a.lat), f2 = toRad(b.lat), dl = toRad(b.lng - a.lng);
    const y = Math.sin(dl) * Math.cos(f2), x = Math.cos(f1) * Math.sin(f2) - Math.sin(f1) * Math.cos(f2) * Math.cos(dl);
    return (Math.atan2(y, x) * 180 / Math.PI + 360) % 360;
}
function metres(a, b) {
    const R = 6371008.8, f1 = toRad(a.lat), f2 = toRad(b.lat), df = toRad(b.lat - a.lat), dl = toRad(b.lng - a.lng);
    const h = Math.sin(df / 2) ** 2 + Math.cos(f1) * Math.cos(f2) * Math.sin(dl / 2) ** 2;
    return 2 * R * Math.asin(Math.sqrt(h));
}
const round = (n, d) => Math.round(n * 10 ** d) / 10 ** d;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// A place the map draws. build/validate.py (is_map_pin) uses the same test: both coordinates are numbers.
export function isMapPin(p) {
    return !!p && Number.isFinite(p.lat) && Number.isFinite(p.lng);
}

export function isStreetView(sv) {
    return !!sv && typeof sv === 'object' && !Array.isArray(sv);
}

// The object a pin gets when nobody has looked up a panorama. The pin's own coordinates are the target.
export function blankStreetView(p) {
    return {
        targetLat: p.lat,
        targetLng: p.lng,
        panoLat: null,
        panoLng: null,
        heading: null,
        pitch: 5,
        fov: 80,
        checked: false,
    };
}

// Fill streetView on each pin. lookup(lat, lng) returns the metadata JSON (status, location, date).
// dry: report only, leave places untouched. The key never comes through here: lookup already has it.
export async function fillPlaces(places, opts) {
    const lookup = opts.lookup;
    const radius = opts.radius != null ? opts.radius : 50;
    const force = !!opts.force;
    const only = opts.only || null;
    const today = opts.today || new Date().toISOString().slice(0, 10);
    const dry = !!opts.dry;
    const pause = opts.pause || 0;
    const report = { set: [], none: [], skipped: [], added: [], errors: [] };

    for (const p of places) {
        if (only && !only.has(p.id)) continue;
        const pin = isMapPin(p);
        let sv = p.streetView;
        const has = isStreetView(sv);
        if (!has && !pin) continue;
        if (!has) {
            sv = blankStreetView(p);
            report.added.push(p.id);
            if (!dry) p.streetView = sv;
        }
        if (sv.panoLat != null && !force) { report.skipped.push(p.id); continue; }
        const target = { lat: sv.targetLat ?? p.lat, lng: sv.targetLng ?? p.lng };
        let m;
        try { m = await lookup(target.lat, target.lng); } catch (e) { report.errors.push(p.id + ': ' + e.message); continue; }
        if (pause) await sleep(pause);
        if (!m || m.status !== 'OK' || !m.location) { report.none.push(`${p.id}: ${m && m.status || 'no answer'}`); continue; }
        const pano = { lat: m.location.lat, lng: m.location.lng };
        const away = metres(pano, target);
        const change = {
            panoLat: round(pano.lat, 6), panoLng: round(pano.lng, 6),
            heading: away < 3 ? null : Math.round(bearing(pano, target)),
            captureDate: m.date || null,
            checked: false,
            method: `Street View metadata, ${today}: the nearest outdoor panorama within ${radius} m, ${Math.round(away)} m from the place; heading from the panorama to the place. Not yet checked by eye.`
        };
        report.set.push(`${p.id}: panorama ${Math.round(away)} m away, ${change.captureDate || 'date unknown'}, heading ${change.heading ?? 'none'}`);
        if (!dry) Object.assign(p.streetView, change);
    }
    return report;
}

function metadataRequest(key, radius) {
    return async function metadata(lat, lng) {
        const u = new URL('https://maps.googleapis.com/maps/api/streetview/metadata');
        u.searchParams.set('location', lat + ',' + lng);
        u.searchParams.set('radius', String(radius));
        u.searchParams.set('source', 'outdoor');
        u.searchParams.set('key', key);
        const r = await fetch(u);
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
    };
}

function readArgs(argv) {
    const args = argv.slice(2);
    const siteArg = args.indexOf('--site') >= 0 ? args[args.indexOf('--site') + 1] : '.';
    const arg = (name, dflt) => { const i = args.indexOf(name); return i >= 0 && args[i + 1] ? args[i + 1] : dflt; };
    return {
        root: path.resolve(siteArg || '.'),
        dry: args.includes('--dry'),
        force: args.includes('--force'),
        only: arg('--only', '') ? new Set(arg('--only', '').split(',')) : null,
        radius: +arg('--radius', 50),
    };
}

export async function main(argv = process.argv, env = process.env) {
    const key = env.GOOGLE_STREETVIEW_KEY;
    const opt = readArgs(argv);
    if (!key) {
        console.error('Set GOOGLE_STREETVIEW_KEY to a Google key with the Street View Static API enabled. It is read from the environment and never written anywhere.');
        return 1;
    }
    const file = path.join(opt.root, 'data', 'places.json');
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    const report = await fillPlaces(data.places, {
        lookup: metadataRequest(key, opt.radius),
        radius: opt.radius,
        force: opt.force,
        only: opt.only,
        dry: opt.dry,
        pause: 120,
    });
    if (!opt.dry) fs.writeFileSync(file, JSON.stringify(data, null, 1) + '\n');
    const added = opt.dry ? 'Would add' : 'Added';
    if (report.added.length) {
        console.log(`${added} a streetView object for ${report.added.length} pin(s) that had none:`);
        report.added.forEach((l) => console.log('  ' + l));
    }
    console.log(`${opt.dry ? 'Would set' : 'Set'} ${report.set.length} viewpoint(s):`);
    report.set.forEach((l) => console.log('  ' + l));
    if (report.none.length) {
        console.log(`No panorama within ${opt.radius} m. The pin keeps a streetView object with the panorama fields empty:`);
        report.none.forEach((l) => console.log('  ' + l));
    }
    if (report.errors.length) { console.log('Errors:'); report.errors.forEach((l) => console.log('  ' + l)); }
    if (report.skipped.length) console.log(`${report.skipped.length} already had a panorama (use --force to redo them).`);
    console.log('Every viewpoint is still checked: false. Look at each one before marking it checked.');
    return 0;
}

const invoked = process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;
if (invoked) {
    main().then((code) => process.exit(code)).catch((e) => {
        console.error(e && e.message ? e.message : String(e));
        process.exit(1);
    });
}
