/* @i18n nav */
/* Family site engine: the menu button in the navigation bar, on every page.
 *
 * One handler for the whole site. It listens before any other click handler, so a page that still has an
 * older menu script of its own cannot open and close the menu in the same click.
 */
(function () {
    'use strict';
    var I = window.FamilyI18n;
    function parts(btn) {
        var id = btn.getAttribute('aria-controls') || 'navLinks';
        return { btn: btn, list: document.getElementById(id) || document.querySelector('.nav-links') };
    }
    function set(p, open) {
        if (!p.list) return;
        p.list.classList.toggle('open', open);
        // the menu's links were hidden when the bar was measured: copy their colour and type to the dropdown buttons now,
        // or a button keeps the bar's default colour (light words on a light menu)
        if (open) { var bar = p.list.closest('.main-nav'); if (bar) match(bar, p.list); }
        p.btn.setAttribute('aria-expanded', open ? 'true' : 'false');
        p.btn.setAttribute('aria-label', I.t(open ? 'nav.closeMenu' : 'nav.openMenu'));
        if (!open) closeGroups(null);
    }
    document.addEventListener('click', function (e) {
        var btn = e.target && e.target.closest ? e.target.closest('.nav-toggle') : null;
        if (btn) {
            e.stopImmediatePropagation();
            e.preventDefault();
            var p = parts(btn);
            set(p, !(p.list && p.list.classList.contains('open')));
            return;
        }
        // a link chosen from the open menu closes it
        var link = e.target && e.target.closest ? e.target.closest('.nav-links.open a') : null;
        if (link) { var t = document.querySelector('.nav-toggle'); if (t) set(parts(t), false); }
    }, true);
    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape') return;
        // an open group closes first, and the focus goes back to its button; a second Escape closes the menu
        var g = document.querySelector('.nav-group.is-open');
        if (g) { var gb = g.querySelector('.nav-group-toggle'); closeGroup(g); if (gb) { quiet = true; gb.focus(); quiet = false; } return; }
        var open = document.querySelector('.nav-links.open');
        var t = document.querySelector('.nav-toggle');
        if (open && t) { set(parts(t), false); t.focus(); }
    });

    // ---------------------------------------------------------------- groups: Research & Discoveries
    // A group is a button and a panel of links (a disclosure, not an ARIA menu). On a wide bar the panel opens when the pointer rests on it
    // or when the keyboard reaches it, and closes a moment after the pointer leaves, so crossing the gap does not lose it. In the
    // menu (the narrow bar) hover does nothing: a tap opens the group in place. The panel never leaves the bar's width.
    var HOVER_IN = 70, HOVER_OUT = 240;
    var timers = new WeakMap();
    var quiet = false;                 // true while the script itself moves the focus, so that does not open a group
    function menuMode() { var t = document.querySelector('.nav-toggle'); return !!t && window.getComputedStyle(t).display !== 'none'; }
    function toggleOf(g) { return g.querySelector('.nav-group-toggle'); }
    function panelOf(g) { return g.querySelector('.nav-panel'); }
    function clearTimer(g) { var t = timers.get(g); if (t) { clearTimeout(t); timers.delete(g); } }
    function place(g) {
        // slide the panel sideways just enough to keep it inside the bar and the window
        var panel = panelOf(g);
        if (!panel) return;
        panel.style.setProperty('--nav-panel-x', '0px');
        if (menuMode()) return;
        var bar = document.querySelector('.main-nav');
        var b = bar ? bar.getBoundingClientRect() : { left: 0, right: window.innerWidth };
        var left = Math.max(0, b.left) + 8, right = Math.min(window.innerWidth, b.right) - 8;
        var r = panel.getBoundingClientRect();
        var dx = 0;
        if (r.right > right) dx = right - r.right;
        if (r.left + dx < left) dx = left - r.left;
        panel.style.setProperty('--nav-panel-x', Math.round(dx) + 'px');
    }
    function openGroup(g, source) {
        clearTimer(g);
        closeGroups(g);
        g.setAttribute('data-source', source);
        if (!g.classList.contains('is-open')) {
            g.classList.add('is-open');
            toggleOf(g).setAttribute('aria-expanded', 'true');
            place(g);
        }
    }
    function closeGroup(g) {
        clearTimer(g);
        g.classList.remove('is-open');
        g.removeAttribute('data-source');
        var b = toggleOf(g);
        if (b) b.setAttribute('aria-expanded', 'false');
    }
    function closeGroups(except) {
        var all = document.querySelectorAll('.nav-group');
        for (var i = 0; i < all.length; i++) if (all[i] !== except) closeGroup(all[i]);
    }
    function later(g, ms, fn) { clearTimer(g); timers.set(g, setTimeout(function () { timers.delete(g); fn(); }, ms)); }
    function groupOf(node) { return node && node.closest ? node.closest('.nav-group') : null; }

    function groups() {
        var bar = document.querySelector('.main-nav');
        var all = document.querySelectorAll('.nav-group');
        if (!bar || !all.length) return;
        bar.classList.add('nav-js');
        // a click or a tap on the button: open, pin it open, or close it
        document.addEventListener('click', function (e) {
            var btn = e.target && e.target.closest ? e.target.closest('.nav-group-toggle') : null;
            var g = groupOf(btn);
            if (g) {
                e.preventDefault();
                if (!g.classList.contains('is-open')) openGroup(g, 'click');
                else if (g.getAttribute('data-source') === 'click' || menuMode()) closeGroup(g);
                else g.setAttribute('data-source', 'click');       // opened by hover or focus: the click keeps it open
                return;
            }
            // anywhere else on the page closes an open group
            if (!groupOf(e.target)) closeGroups(null);
        }, true);
        for (var i = 0; i < all.length; i++) (function (g) {
            // the pointer: only a mouse or a pen, and only on a wide bar
            g.addEventListener('pointerenter', function (e) {
                if (e.pointerType === 'touch' || menuMode()) return;
                if (g.classList.contains('is-open')) { clearTimer(g); return; }
                later(g, HOVER_IN, function () { openGroup(g, 'hover'); });
            });
            g.addEventListener('pointerleave', function (e) {
                if (e.pointerType === 'touch' || menuMode()) return;
                var src = g.getAttribute('data-source');
                if (g.classList.contains('is-open') && src === 'click') return;
                if (g.classList.contains('is-open') && src === 'focus' && g.contains(document.activeElement)) return;
                later(g, HOVER_OUT, function () { closeGroup(g); });
            });
            // the keyboard: reaching the button opens it, leaving the group closes it
            g.addEventListener('focusin', function (e) {
                if (menuMode() || quiet) return;
                var b = toggleOf(g);
                if (e.target === b && b.matches && b.matches(':focus-visible')) openGroup(g, 'focus');
                else clearTimer(g);
            });
            g.addEventListener('focusout', function (e) {
                if (g.contains(e.relatedTarget)) return;
                var src = g.getAttribute('data-source');
                if (src === 'click' && !e.relatedTarget) return;          // a click on the page closes it above
                closeGroup(g);
            });
        })(all[i]);
        // the bar changes shape or the window is resized: start again from closed
        var width = window.innerWidth, mode = menuMode();
        window.addEventListener('resize', function () {
            if (window.innerWidth === width && menuMode() === mode) return;
            width = window.innerWidth; mode = menuMode();
            closeGroups(null);
        });
        window.addEventListener('pageshow', function () { closeGroups(null); });
    }

    // ---------------------------------------------------------------- a site with more than one language
    // The bar says which words to use for its links (data-label-de="Stammbaum"); the visitor's choice is kept in this browser.
    function language() {
        I.syncHtml();
        if (!I.switcher && I.default === 'en') return;
        var bar = document.querySelector('.main-nav');
        if (!bar) return;
        // the site's own words in the language chosen: the logo, the links, a page's title and heading (data-label-xx, or data-html-xx for markup)
        var own = document.querySelectorAll('[data-label-' + I.lang + ']');
        for (var i = 0; i < own.length; i++) own[i].textContent = own[i].getAttribute('data-label-' + I.lang);
        var marked = document.querySelectorAll('[data-html-' + I.lang + ']');
        for (var m = 0; m < marked.length; m++) marked[m].innerHTML = marked[m].getAttribute('data-html-' + I.lang);
        var aria = bar.querySelectorAll('[data-aria-label-' + I.lang + ']');
        for (var a = 0; a < aria.length; a++) aria[a].setAttribute('aria-label', aria[a].getAttribute('data-aria-label-' + I.lang));
        bar.setAttribute('aria-label', I.t('nav.site'));
        var tg = bar.querySelector('.nav-toggle');
        if (tg && tg.getAttribute('aria-expanded') !== 'true') tg.setAttribute('aria-label', I.t('nav.openMenu'));
        // the choice itself is made on the Settings page (settings.js), behind the gear
    }
    // ---------------------------------------------------------------- does the bar hold its links?
    // Below 1180 pixels the bar is a menu (nav.css). Above that, long names, a wide heritage font or the visitor's larger
    // text can still be too much for one row: then the bar becomes the menu too (data-nav-fit="menu"), rather than run
    // off the side. Measured with the links laid out in a row, on load, when the fonts arrive and when the size changes.
    // ---------------------------------------------------------------- the dropdown names look like the links
    // A site styles its own links (.nav-links a), and a dropdown name is a button, which that styling does not reach. So the
    // button takes the colour and type of a plain link in the bar. On a light bar this is the difference between a readable
    // name and white text on cream.
    function match(bar, links) {
        var a = [].filter.call(links.querySelectorAll('a'), function (x) {
            return x.offsetParent && !x.classList.contains('active') && !x.classList.contains('nav-settings') && !x.closest('.nav-group');
        })[0];
        if (!a) return;
        // a style change fades the links to their new colour: read the colour they end on, not one on the way
        var was = a.style.transition;
        a.style.transition = 'none';
        var cs = window.getComputedStyle(a);
        bar.style.setProperty('--nav-link-color', cs.color);
        bar.style.setProperty('--nav-link-font', cs.fontFamily);
        bar.style.setProperty('--nav-link-spacing', cs.letterSpacing);
        bar.style.setProperty('--nav-link-size', cs.fontSize);
        a.style.transition = was;
    }
    function fit() {
        var bar = document.querySelector('.main-nav'), inner = bar && bar.querySelector('.nav-inner'), links = bar && bar.querySelector('.nav-links');
        if (!inner || !links) return;
        match(bar, links);
        var was = bar.getAttribute('data-nav-fit');
        if (was) bar.removeAttribute('data-nav-fit');
        var tight = false;
        if (!menuMode()) {
            var logo = inner.querySelector('.nav-logo');
            var cs = window.getComputedStyle(inner);
            var room = inner.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
            var need = (logo ? logo.getBoundingClientRect().width : 0) + parseFloat(cs.columnGap || cs.gap || 0) + links.scrollWidth;
            tight = need > room + 1 || inner.scrollWidth > inner.clientWidth + 1;
        }
        if (tight) bar.setAttribute('data-nav-fit', 'menu');
        if (!!was !== tight) closeGroups(null);
    }
    language();
    groups();
    fit();
    var fitWidth = window.innerWidth;
    window.addEventListener('resize', function () { if (window.innerWidth !== fitWidth) { fitWidth = window.innerWidth; fit(); } });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
    window.addEventListener('load', fit);
    if (window.FamilyPrefs) window.FamilyPrefs.on(function () { setTimeout(fit, 0); });
    // a style with wider type: its fonts are loaded before the event, so fit at once (no frame with the bar off the side), and again once it has settled
    document.addEventListener('heritage:change', function () { fit(); setTimeout(fit, 50); });
})();
