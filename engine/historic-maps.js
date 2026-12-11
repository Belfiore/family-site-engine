/* Which vintage sheet, if any, covers a place. The family map asks this before it offers Then.
 *
 * Three sheets, chosen from the place, and nothing else:
 *   Great Britain: the National Library of Scotland's Ordnance Survey, through MapTiler, the edition
 *     chosen by year (the same editions the map has always used).
 *   Ireland: Bartholomew's quarter-inch map of 1940, also from the National Library of Scotland
 *     through MapTiler (uk-baire250k1940). The box is that layer's own bounds.
 *   United States: USGS historical topographic maps. A sheet from 1890 to 1910 is preferred, the one
 *     closest to 1900. When that window has none, the oldest historical sheet is used and its year
 *     is named. The browser still asks the service: a place with no historical sheet at all is not covered.
 *
 * Italy and Canada have no free, stable vintage tile service that returns a real old map over the
 * towns the families come from, so a place there is not covered. A modern map is never used as Then.
 *
 * No key is written here. The Ordnance Survey and Bartholomew layers need the site's MapTiler key.
 * The USGS service does not.
 */
(function (root, factory) {
    var api = factory();
    if (typeof module === 'object' && module.exports) module.exports = api;
    root.FamilyHistoricMaps = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';

    // Ordnance Survey editions, in the order the map has always tried them. A London sheet is used
    // only inside London; every other year takes the national sheet of that date.
    var GB_EDITIONS = [
        { id: 'uk-osgb63k1885', nameKey: 'map.ed.osgb63k1885', from: 0, to: 1887, noteKey: 'map.ed.earliest' },
        { id: 'uk-oslondon1k1893', nameKey: 'map.ed.oslondon1k1893', from: 1888, to: 1905, london: true },
        { id: 'uk-osgb10k1888', nameKey: 'map.ed.osgb10k1888', from: 1888, to: 1918 },
        { id: 'uk-osgb1919', nameKey: 'map.ed.osgb1919', from: 1919, to: 1936 },
        { id: 'uk-osgb25k1937', nameKey: 'map.ed.osgb25k1937', from: 1937, to: 1954 },
        { id: 'uk-osgb63k1955', nameKey: 'map.ed.osgb63k1955', from: 1955, to: 3000 }
    ];
    // Bartholomew quarter-inch Ireland, 1940. Bounds are the layer's own, west south east north.
    var IRELAND_BOX = [-10.670794, 51.312374, -5.358557, 55.451952];
    // Ordnance Survey service bounds (uk-osgb1919). Wider than the land, so a place is only offered
    // the sheet when it also falls on Great Britain itself.
    var OS_BOX = [-9.257287, 49.849456, 2.127704, 60.89107];
    var IRELAND = { id: 'uk-baire250k1940', nameKey: 'map.ed.baire1940', kind: 'nls', credit: 'nls', needsCheck: false, from: 0, to: 3000 };
    // The mosaic that prefers a sheet from about 1900. A later year uses its own mosaic, built in mosaicFor.
    var USGS_WHERE = 'Year>=1890 AND Year<=1910';
    var USGS_MOSAIC = '{"mosaicMethod":"esriMosaicAttribute","sortField":"Year","sortValue":"1900","where":"' + USGS_WHERE + '"}';
    var USGS_BASE = 'https://historical1.arcgis.com/arcgis/rest/services/USGS_Historical_Topographic_Maps/ImageServer';
    // needsCheck: the browser asks which sheet, if any, covers the point. The name and the year are filled in after that.
    var USGS = { id: 'usgs-1900', nameKey: 'map.ed.usgs1900', kind: 'usgs', credit: 'usgs', needsCheck: true, from: 1890, to: 1910 };
    var MERCATOR = 20037508.342789244;

    var COUNTRY = {
        'united states': 'US', 'united states of america': 'US', 'usa': 'US', 'us': 'US',
        'canada': 'CA', 'ca': 'CA',
        'italy': 'IT', 'italia': 'IT', 'it': 'IT',
        'ireland': 'IE', 'republic of ireland': 'IE', 'eire': 'IE', 'ie': 'IE',
        'northern ireland': 'NI',
        'england': 'GB', 'scotland': 'GB', 'wales': 'GB', 'great britain': 'GB', 'britain': 'GB', 'isle of man': 'GB',
        'united kingdom': 'UK', 'uk': 'UK', 'gb': 'UK'
    };

    function num(v) {
        var n = +v;
        return v == null || v === '' || !isFinite(n) ? null : n;
    }
    function countryOf(value) {
        if (value == null || String(value).trim() === '') return '';
        var k = String(value).trim().toLowerCase().replace(/\./g, '').replace(/\s+/g, ' ');
        return COUNTRY[k] || 'OTHER';
    }
    function inside(box, lng, lat) {
        return lng >= box[0] && lat >= box[1] && lng <= box[2] && lat <= box[3];
    }
    function inIreland(lat, lng) { return inside(IRELAND_BOX, lng, lat); }
    function inOsService(lat, lng) { return inside(OS_BOX, lng, lat); }
    // Great Britain and the Isle of Man. The Ireland sheet's box takes in a corner of western
    // Scotland (Kintyre); that corner stays with the Ordnance Survey.
    function onGreatBritain(lat, lng) {
        if (inIreland(lat, lng)) return lat >= 55.35 && lng >= -6.3 && inOsService(lat, lng);
        return lat >= 49.85 && lat <= 60.92 && lng >= -8.65 && lng <= 1.82;
    }
    // A wide box around the United States, including Alaska and Hawaii. Canada and Mexico overlap
    // the edges. needsCheck is what keeps Then off where the service has no historical sheet.
    function inUnitedStates(lat, lng) {
        if (lat >= 54 && lat <= 71.5 && lng >= -170 && lng <= -130) return true;
        if (lat >= 18.8 && lat <= 22.3 && lng >= -160.3 && lng <= -154.7) return true;
        return lat >= 24.5 && lat <= 49.4 && lng >= -125 && lng <= -66.9;
    }
    function gbEdition(year, lng, lat) {
        var y = year || 1900;
        var inLondon = lng != null && lat != null && lng > -0.55 && lng < 0.35 && lat > 51.3 && lat < 51.7;
        var found = null;
        for (var i = 0; i < GB_EDITIONS.length; i++) {
            var e = GB_EDITIONS[i];
            if (e.london && !inLondon) continue;
            if (y >= e.from && y <= e.to) { found = e; break; }
        }
        if (!found) found = GB_EDITIONS[GB_EDITIONS.length - 1];
        return {
            id: found.id, nameKey: found.nameKey, noteKey: found.noteKey || null, london: !!found.london,
            from: found.from, to: found.to, kind: 'nls', credit: 'nls', needsCheck: false
        };
    }
    function copy(ed) {
        return {
            id: ed.id, nameKey: ed.nameKey, noteKey: ed.noteKey || null, london: !!ed.london,
            from: ed.from, to: ed.to, kind: ed.kind, credit: ed.credit, needsCheck: ed.needsCheck
        };
    }

    // The sheet for this place, or null when no vintage map covers it.
    // With no coordinates at all, the answer is the Ordnance Survey edition for the year and no
    // particular town (what the map used before it knew where it was looking).
    function sheet(place, year) {
        place = place || {};
        var lat = num(place.lat), lng = num(place.lng);
        if (lat == null || lng == null) return gbEdition(year, null, null);
        var c = countryOf(place.country);
        if (c === 'IE' || c === 'NI') return inIreland(lat, lng) ? copy(IRELAND) : null;
        if (c === 'GB' || c === 'UK') {
            if (onGreatBritain(lat, lng)) return gbEdition(year, lng, lat);
            if (c === 'UK' && inIreland(lat, lng)) return copy(IRELAND);
            return null;
        }
        if (c === 'US') return copy(USGS);
        if (c) return null;
        if (onGreatBritain(lat, lng)) return gbEdition(year, lng, lat);
        if (inIreland(lat, lng)) return copy(IRELAND);
        if (inUnitedStates(lat, lng)) return copy(USGS);
        return null;
    }

    // Every sheet year at this point. Ordered by year, so the oldest is first. A point's sheets fit in
    // one answer (the service returns a thousand at most, and a town has a few dozen).
    function usgsCoverageUrl(lat, lng) {
        return USGS_BASE + '/query?geometry=' + encodeURIComponent(lng + ',' + lat) +
            '&geometryType=esriGeometryPoint&inSR=4326&spatialRel=esriSpatialRelIntersects' +
            '&outFields=Year&orderByFields=Year&returnGeometry=false&f=json';
    }
    function yearNum(value) {
        var n = +value;
        if (value == null || value === '' || !isFinite(n)) return null;
        n = Math.round(n);
        return n >= 1000 && n <= 9999 ? n : null;
    }
    // The sheet to show, from the coverage answer. A year inside 1890 to 1910 wins, and the mosaic
    // then picks the one closest to 1900. Otherwise the oldest year. Nothing when the service has no sheet.
    function usgsPick(answer) {
        var list = null;
        if (Array.isArray(answer)) list = answer;
        else if (answer && Array.isArray(answer.features)) {
            list = answer.features.map(function (f) {
                var a = f && f.attributes;
                return a && (a.Year != null ? a.Year : a.year);
            });
        }
        if (!list) return null;
        var oldest = null, inWindow = false;
        for (var i = 0; i < list.length; i++) {
            var y = yearNum(list[i]);
            if (y == null) continue;
            if (y >= 1890 && y <= 1910) inWindow = true;
            if (oldest == null || y < oldest) oldest = y;
        }
        if (inWindow) return { id: 'usgs-1900', year: 1900, about: true, mode: 'near1900' };
        if (oldest == null) return null;
        return { id: 'usgs-' + oldest, year: oldest, about: false, mode: String(oldest) };
    }
    // near1900 keeps the 1890 to 1910 mosaic. Any other mode must be a four-digit year, or it is refused.
    function mosaicFor(mode) {
        if (mode == null || mode === 'near1900') return USGS_MOSAIC;
        var y = String(mode);
        if (!/^[0-9]{4}$/.test(y)) return USGS_MOSAIC;
        return '{"mosaicMethod":"esriMosaicAttribute","sortField":"Year","sortValue":"' + y + '","where":"Year=' + y + '"}';
    }
    function usgsTileUrl(z, x, y, mode) {
        var n = Math.pow(2, z);
        var span = (2 * MERCATOR) / n;
        var west = -MERCATOR + x * span;
        var east = west + span;
        var north = MERCATOR - y * span;
        var south = north - span;
        var bbox = [west, south, east, north].map(function (v) { return v.toFixed(3); }).join(',');
        return USGS_BASE + '/exportImage?bbox=' + bbox +
            '&bboxSR=3857&imageSR=3857&size=512,512&format=png&f=image&interpolation=RSP_BilinearInterpolation&mosaicRule=' +
            encodeURIComponent(mosaicFor(mode));
    }

    return {
        sheet: sheet,
        usgsPick: usgsPick,
        usgsCoverageUrl: usgsCoverageUrl,
        usgsTileUrl: usgsTileUrl,
        USGS_WHERE: USGS_WHERE,
        USGS_MOSAIC: USGS_MOSAIC
    };
});
