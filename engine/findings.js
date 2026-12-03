/* Findings grouped by source, in the browser: the part every page that shows source cards shares (the Discovery
 * Timeline, a profile's Discoveries in the tree, and data-findings blocks in a site's own pages). The cards
 * themselves are written by the build (build/timeline_page.py, grouped by build/findings.py), so they read without
 * this script.
 *
 * What it adds: a finding's own passage. "Show the passage" opens the document in the archival viewer with that
 * finding's highlight selected and zoomed to, so two findings from one page show two different places on it. A
 * finding with a picture of its own opens that picture. Clicking anywhere on such a finding does the same. Without
 * the viewer the link opens the picture (records.js shows it large, or a new tab), with no highlight: highlights are
 * drawn only by the viewer, and only when the data has them verified.
 */
(function () {
    'use strict';
    if (window.FamilyFindings) return;
    function passage(a, opener) {
        var V = window.FamilyMediaViewer;
        if (!V) return false;
        var card = a.closest('.tl-group'), title = card && card.querySelector('.tl-src-title');
        var item = { file: a.getAttribute('href'), thumb: a.getAttribute('data-image') || undefined };
        if (title) item.title = title.textContent.trim();
        V.open([item], 0, { opener: opener || a, highlight: a.getAttribute('data-highlight') || undefined });
        return true;
    }
    // a block of findings in a site's own page comes in each language the site offers; show the visitor's
    function language() {
        var I = window.FamilyI18n;
        if (!I || !I.lang) return;
        [].forEach.call(document.querySelectorAll('template.tl-embed-lang[data-lang="' + I.lang + '"]'), function (tpl) {
            var cur = tpl.parentNode && tpl.parentNode.querySelector(':scope > .tl-embed');
            if (cur) cur.parentNode.replaceChild(tpl.content.cloneNode(true), cur);
        });
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', language); else language();
    document.addEventListener('click', function (e) {
        if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;     // a new tab: as any link
        var t = e.target;
        if (!t || !t.closest) return;
        // a source's picture, where the page has the viewer but has not handed it its pictures (a profile in the tree)
        var th = t.closest('a.tl-thumb-link');
        if (th && window.FamilyMediaViewer && !window.FamilyMediaViewer.wired) {
            var img = th.querySelector('img');
            window.FamilyMediaViewer.open([{ file: th.getAttribute('href'), thumb: img && img.getAttribute('src'), alt: img ? img.alt : '' }], 0, { opener: th });
            e.preventDefault();
            return;
        }
        var a = t.closest('a.tl-passage');
        if (!a) {
            // a click on the finding itself, not on one of its links, opens its passage too
            var row = t.closest('.tl-finding.tl-has-passage');
            if (!row || t.closest('a, button, summary, input, select, textarea')) return;
            a = row.querySelector('a.tl-passage');
            if (!a) return;
            if (!passage(a, a)) { a.click(); }
            e.preventDefault();
            return;
        }
        if (passage(a)) { e.preventDefault(); e.stopImmediatePropagation(); }
    }, true);
    window.FamilyFindings = { open: passage };
})();
