/* Family site engine: the visitor's own settings, read before the page is drawn.
 *
 * Loaded in the head of every page of a site with the Settings page (settings.html). It does two things at once:
 * puts the text size, the motion setting and the highlights choice on <html> (data-fse-text, class fse-reduce-motion,
 * class fse-hl-off; the rules are in nav.css, and media-viewer.css and occupations.css for the highlights), and gives
 * the other scripts one place to read and change them:
 *
 *   FamilyPrefs.get('textSize')      'standard', 'large' or 'larger'
 *   FamilyPrefs.get('motion')        'device' (follow the device) or 'reduce'
 *   FamilyPrefs.get('highlights')    'on' or 'off': the boxes drawn over a record to mark what the site cites
 *                                    (FamilyHighlights in media-viewer.js reads and writes this one)
 *   FamilyPrefs.set(name, value)     save and apply at once
 *   FamilyPrefs.reduceMotion()       true when the device asks for less motion, or the visitor chose it here
 *   FamilyPrefs.reset()              forget every setting this script keeps
 *   FamilyPrefs.root                 the path of the site, which every key in this browser's storage is scoped to
 *   FamilyPrefs.on(fn)               fn(name, value) after a change
 *
 * Kept in localStorage under fse-prefs.v1:<path of the site>, so two sites at one address keep their own. Nothing is
 * sent anywhere. A browser that refuses storage still gets the change for as long as the page is open.
 */
(function () {
    'use strict';
    var doc = document, html = doc.documentElement;
    var ROOT = '/';
    try { var me = doc.currentScript; if (me && me.src) ROOT = new URL('../../', me.src).pathname; } catch (_) {}
    var KEY = 'fse-prefs.v1:' + ROOT;
    var ALLOWED = { textSize: ['standard', 'large', 'larger'], motion: ['device', 'reduce'], highlights: ['on', 'off'] };
    var DEFAULTS = { textSize: 'standard', motion: 'device', highlights: 'on' };
    var subs = [];

    function read() {
        try {
            var r = JSON.parse(localStorage.getItem(KEY) || 'null');
            if (r && r.v === 1) return r;
        } catch (_) {}
        return { v: 1 };
    }
    var state = read();
    function get(name) {
        var v = state[name];
        return ALLOWED[name] && ALLOWED[name].indexOf(v) >= 0 ? v : DEFAULTS[name];
    }
    function apply() {
        var t = get('textSize');
        if (t === 'standard') html.removeAttribute('data-fse-text'); else html.setAttribute('data-fse-text', t);
        html.classList.toggle('fse-reduce-motion', get('motion') === 'reduce');
        html.classList.toggle('fse-hl-off', get('highlights') === 'off');
    }
    function save() {
        try {
            var keep = { v: 1 }, any = false;
            for (var k in DEFAULTS) if (state[k] !== undefined && state[k] !== DEFAULTS[k]) { keep[k] = state[k]; any = true; }
            if (any) localStorage.setItem(KEY, JSON.stringify(keep)); else localStorage.removeItem(KEY);
        } catch (_) {}
    }
    var device = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;

    window.FamilyPrefs = {
        root: ROOT,
        get: get,
        set: function (name, value) {
            if (!ALLOWED[name] || ALLOWED[name].indexOf(value) < 0) return false;
            state[name] = value;
            save();
            apply();
            subs.slice().forEach(function (f) { try { f(name, value); } catch (_) {} });
            return true;
        },
        reduceMotion: function () { return get('motion') === 'reduce' || !!(device && device.matches); },
        deviceReducesMotion: function () { return !!(device && device.matches); },
        reset: function () {
            state = { v: 1 };
            save();
            apply();
            subs.slice().forEach(function (f) { try { f(null, null); } catch (_) {} });
        },
        on: function (f) { if (typeof f === 'function') subs.push(f); }
    };
    apply();
    // a change made in another tab of the same site
    window.addEventListener('storage', function (e) {
        if (e.key !== KEY) return;
        state = read(); apply();
        subs.slice().forEach(function (f) { try { f(null, null); } catch (_) {} });
    });
})();
