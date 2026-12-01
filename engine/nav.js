/* @i18n nav */
/* Family site engine: the navigation bar, on every page. The one place its behaviour lives.
 *
 * The bar adapts to the room it actually has, not to a fixed window width. After every change of the bar's own
 * width (a window resize, browser zoom, larger text, Stuart's drawer opening beside the page) it measures the
 * logo, the links and the controls on the right and picks the largest layout that fits:
 *
 *   full   every link in the bar
 *   more   the first links in the bar, the rest under a "More" button, the active page still marked
 *   menu   a menu button that opens a panel with every link; the controls stay in the bar
 *   tight  as menu, with the controls moved into the panel too, when the bar cannot hold them
 *
 * Nothing is ever clipped, wrapped or shrunk. The links are the real links of the page in every layout; they are
 * only moved between the bar, the More menu and the panel, so labels, languages and the lit page stay as the page
 * wrote them.
 *
 * The controls on the right (the language switcher here, "Who are you?" on a site that has it) live in one slot,
 * .nav-tools, which other scripts reach through window.FamilyNav.tools().
 */
(function () {
    'use strict';
    var I = window.FamilyI18n;
    var doc = document;

    var bar, inner, logo, links, toggle, tools, more, moreBtn, moreMenu, items = [];
    var mode = '', revealed = false, queued = 0, runs = 0;

    function el(tag, cls, attrs) {
        var n = doc.createElement(tag);
        if (cls) n.className = cls;
        for (var k in attrs || {}) n.setAttribute(k, attrs[k]);
        return n;
    }
    function px(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
    function outer(node) {
        var r = node.getBoundingClientRect(), cs = getComputedStyle(node);
        return Math.ceil(r.width + px(cs.marginLeft) + px(cs.marginRight));
    }

    // ---------------------------------------------------------------- the parts
    function build() {
        bar = doc.querySelector('.main-nav');
        inner = bar && bar.querySelector('.nav-inner');
        links = inner && inner.querySelector('.nav-links');
        if (!links) return false;
        logo = inner.querySelector('.nav-logo');
        // a bar that is not positioned (a page that gives it no position of its own) would let the page's own layers cover
        // the menus that hang from it; positioned, with the z-index nav.css gives it, they open above everything
        if (getComputedStyle(bar).position === 'static') bar.setAttribute('data-nav-flow', '');
        if (!links.id) links.id = 'navLinks';
        toggle = inner.querySelector('.nav-toggle');
        if (!toggle) {      // a page that keeps its own, older bar: give it the button
            toggle = el('button', 'nav-toggle', { type: 'button', id: 'navToggle', 'aria-expanded': 'false', 'aria-controls': links.id });
            toggle.innerHTML = '<span></span><span></span><span></span>';
            inner.appendChild(toggle);
        }
        toggle.setAttribute('aria-label', I.t('nav.openMenu'));

        tools = inner.querySelector('.nav-tools') || el('div', 'nav-tools');
        inner.insertBefore(tools, toggle);

        items = [].filter.call(links.children, function (n) { return n.tagName === 'A'; });
        more = el('div', 'nav-more');
        more.hidden = true;
        moreBtn = el('button', 'nav-more-btn', { type: 'button', 'aria-expanded': 'false', 'aria-controls': 'navMoreMenu' });
        moreBtn.innerHTML = '<span class="nav-more-label"></span><span class="nav-more-note"></span><span class="nav-caret" aria-hidden="true"></span>';
        moreMenu = el('div', 'nav-more-menu', { id: 'navMoreMenu' });
        more.appendChild(moreBtn);
        more.appendChild(moreMenu);
        links.appendChild(more);
        words();
        return true;
    }
    // the words of the controls the bar draws itself
    function words() {
        if (!moreBtn) return;
        moreBtn.querySelector('.nav-more-label').textContent = I.t('nav.more');
        moreBtn.querySelector('.nav-more-note').textContent = I.t('nav.moreCurrent');
        bar.setAttribute('aria-label', I.t('nav.site'));
        if (toggle.getAttribute('aria-expanded') !== 'true') toggle.setAttribute('aria-label', I.t('nav.openMenu'));
    }

    // ---------------------------------------------------------------- the bar's own colours
    // A site may paint its bar dark or light. The menus, the language switcher and the "Who are you?" button take the colours
    // the bar's links have, so they are always readable on the bar and on the surface the menus open on.
    function rgb(c) {
        var m = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,\s/]+([\d.]+%?))?\s*\)/.exec(c || '');
        if (!m) return null;
        var a = m[4] === undefined ? 1 : (/%$/.test(m[4]) ? parseFloat(m[4]) / 100 : parseFloat(m[4]));
        return { r: +m[1], g: +m[2], b: +m[3], a: a };
    }
    function colours() {
        var link = null;
        for (var i = 0; i < items.length && !link; i++) if (!items[i].classList.contains('active') && items[i].getAttribute('aria-current') !== 'page') link = items[i];
        var fg = rgb(getComputedStyle(link || logo || links).color);
        if (!fg) return;
        var light = (0.2126 * fg.r + 0.7152 * fg.g + 0.0722 * fg.b) / 255 < 0.5;         // dark links mean a light bar
        var bcs = getComputedStyle(bar), bg = rgb(bcs.backgroundColor), st = bar.style;
        function rgbaOf(c, a) { return 'rgba(' + Math.round(c.r) + ', ' + Math.round(c.g) + ', ' + Math.round(c.b) + ', ' + a + ')'; }
        bar.setAttribute('data-nav-tone', light ? 'light' : 'dark');
        st.setProperty('--nav-fg', rgbaOf(fg, fg.a));
        st.setProperty('--nav-fg-dim', rgbaOf(fg, +(fg.a * 0.5).toFixed(2)));
        st.setProperty('--nav-line', rgbaOf(fg, 0.18));
        st.setProperty('--nav-line-strong', rgbaOf(fg, 0.55));
        st.setProperty('--nav-hover', rgbaOf(fg, 0.08));
        // the lit link's colour is the bar's accent
        var lit = bar.querySelector('.nav-links a.active, .nav-links a[aria-current="page"]'), ac = lit && rgb(getComputedStyle(lit).color);
        if (ac) st.setProperty('--nav-accent', rgbaOf(ac, 1)); else st.removeProperty('--nav-accent');
        // the menus open on the bar's own surface; a bar with none shows the page through, so they get a plain one that suits its links
        var img = bcs.backgroundImage;
        if ((bg && bg.a >= 0.5) || (img && img !== 'none')) {
            st.setProperty('--nav-surface-color', bg && bg.a >= 0.5 ? bcs.backgroundColor : (light ? 'rgb(250, 247, 240)' : 'rgb(26, 26, 46)'));
            if (img && img !== 'none') st.setProperty('--nav-surface-image', img); else st.removeProperty('--nav-surface-image');
        } else {
            st.setProperty('--nav-surface-color', light ? 'rgb(250, 247, 240)' : 'rgb(26, 26, 46)');
            st.removeProperty('--nav-surface-image');
        }
    }

    // ---------------------------------------------------------------- choosing the layout
    function restore() {
        items.forEach(function (a) { links.insertBefore(a, more); });
        if (tools.parentNode !== inner) inner.insertBefore(tools, toggle);
    }
    function layout() {
        queued = 0;
        if (!bar || !inner.clientWidth) return;
        runs++;
        restore();
        bar.setAttribute('data-nav-mode', 'measure');       // everything in one row, out of the way, at its natural size
        more.hidden = false;
        var cs = getComputedStyle(inner), lcs = getComputedStyle(links);
        var avail = inner.clientWidth - px(cs.paddingLeft) - px(cs.paddingRight) - 1;
        var gap = px(cs.columnGap), lgap = px(lcs.columnGap);
        var logoW = logo ? outer(logo) : 0;
        var toolsW = tools.children.length ? outer(tools) : 0;
        var moreW = outer(moreBtn), toggleW = outer(toggle);
        var widths = items.map(outer);
        var n = items.length;

        function need(k) {          // the bar with k links and, when some are left over, the More button
            var count = k + (k < n ? 1 : 0), w = (k < n ? moreW : 0) + Math.max(0, count - 1) * lgap;
            for (var i = 0; i < k; i++) w += widths[i];
            return logoW + (count ? gap + w : 0) + (toolsW ? gap + toolsW : 0);
        }
        var next = 'full', shown = n, k;
        if (n && need(n) > avail) {
            next = '';
            for (k = n - 1; k >= Math.min(2, n - 1) && k >= 1; k--) if (need(k) <= avail) { next = 'more'; shown = k; break; }
            if (!next) next = logoW + (toolsW ? gap + toolsW : 0) + gap + toggleW <= avail ? 'menu' : 'tight';
        }
        colours();
        apply(next, shown);
        bar.style.setProperty('--nav-bar-bottom', Math.max(0, Math.ceil(bar.getBoundingClientRect().bottom)) + 'px');
    }
    function apply(next, shown) {
        var wasOpen = links.classList.contains('open');
        mode = next;
        bar.setAttribute('data-nav-mode', next);
        more.hidden = next !== 'more';
        shut();
        if (next === 'more') for (var i = shown; i < items.length; i++) moreMenu.appendChild(items[i]);
        if (next === 'tight') links.appendChild(tools);
        var inMore = next === 'more' && !!moreMenu.querySelector('[aria-current="page"], .active');
        moreBtn.classList.toggle('has-active', inMore);
        if (next !== 'menu' && next !== 'tight' && wasOpen) panel(false);
        if (revealed) bar.setAttribute('data-nav-ready', '');       // an attribute, not a class: a page's own script may rewrite the bar's class
    }
    function schedule() {
        if (queued) return;
        queued = window.requestAnimationFrame ? requestAnimationFrame(layout) : setTimeout(layout, 16);
    }

    // ---------------------------------------------------------------- the More menu
    function shut(focus) {
        if (!moreBtn || moreBtn.getAttribute('aria-expanded') !== 'true') return;
        moreBtn.setAttribute('aria-expanded', 'false');
        more.classList.remove('open');
        if (focus) moreBtn.focus();
    }
    function place() {
        // keep the menu inside the bar, and so inside the window, however close to an edge the button sits
        moreMenu.style.right = '0px';
        var b = bar.getBoundingClientRect(), r = moreMenu.getBoundingClientRect(), w = doc.documentElement.clientWidth;
        var lo = Math.max(b.left, 0) + 8, hi = Math.min(b.right, w) - 8, dx = 0;
        if (r.left < lo) dx = r.left - lo;              // negative: move right
        else if (r.right > hi) dx = r.right - hi;       // positive: move left
        if (dx) moreMenu.style.right = dx + 'px';
    }
    function openMore(focusFirst) {
        place();
        moreBtn.setAttribute('aria-expanded', 'true');
        more.classList.add('open');
        if (focusFirst) { var a = moreMenu.querySelector('a'); if (a) a.focus(); }
    }

    // ---------------------------------------------------------------- the panel (menu and tight layouts)
    function panel(open) {
        links.classList.toggle('open', open);
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        toggle.setAttribute('aria-label', I.t(open ? 'nav.closeMenu' : 'nav.openMenu'));
    }

    // ---------------------------------------------------------------- events
    function events() {
        // one handler for the whole site, before any other click handler, so a page that still has an older menu script
        // of its own cannot open and close the menu in the same click
        doc.addEventListener('click', function (e) {
            var t = e.target && e.target.closest ? e.target : null;
            if (!t) return;
            var btn = t.closest('.nav-toggle');
            if (btn && bar.contains(btn)) {
                e.stopImmediatePropagation();
                e.preventDefault();
                panel(!links.classList.contains('open'));
                return;
            }
            if (t.closest('.nav-more-btn')) {
                e.preventDefault();
                if (moreBtn.getAttribute('aria-expanded') === 'true') shut(); else openMore(false);
                return;
            }
            if (t.closest('.nav-links a')) { shut(); panel(false); return; }     // a link chosen closes whatever held it
            if (!t.closest('.nav-more')) shut();
            if (links.classList.contains('open') && !t.closest('.nav-links') && !t.closest('.nav-toggle') && !t.closest('.fv-menu')) panel(false);
        }, true);

        doc.addEventListener('keydown', function (e) {
            if (!bar) return;
            var k = e.key;
            if (k === 'Escape') {
                if (moreBtn.getAttribute('aria-expanded') === 'true') { shut(true); return; }
                if (links.classList.contains('open')) { panel(false); toggle.focus(); }
                return;
            }
            var inMenu = moreMenu.contains(e.target);
            if (e.target === moreBtn && (k === 'ArrowDown' || k === 'ArrowUp')) { e.preventDefault(); openMore(true); if (k === 'ArrowUp') { var all = moreMenu.querySelectorAll('a'); if (all.length) all[all.length - 1].focus(); } return; }
            if (inMenu && (k === 'ArrowDown' || k === 'ArrowUp' || k === 'Home' || k === 'End')) {
                e.preventDefault();
                var list = [].slice.call(moreMenu.querySelectorAll('a')), at = list.indexOf(doc.activeElement);
                var to = k === 'Home' ? 0 : k === 'End' ? list.length - 1 : (at + (k === 'ArrowDown' ? 1 : -1) + list.length) % list.length;
                if (list[to]) list[to].focus();
            }
        });
        // leaving the menu with Tab closes it
        bar.addEventListener('focusout', function (e) {
            if (e.relatedTarget && !more.contains(e.relatedTarget)) shut();
        });
        window.addEventListener('resize', schedule);
        window.addEventListener('orientationchange', schedule);
        if (window.ResizeObserver) {
            var ro = new ResizeObserver(schedule);
            ro.observe(bar);
            if (logo) ro.observe(logo);
            ro.observe(tools);
        }
        if (doc.fonts) {
            if (doc.fonts.addEventListener) doc.fonts.addEventListener('loadingdone', schedule);
        }
    }

    // ---------------------------------------------------------------- a site with more than one language
    // The bar says which words to use for its links (data-label-de="Stammbaum"), and the visitor's choice is kept in this browser.
    function language() {
        I.syncHtml();
        if (!I.switcher && I.default === 'en') return;
        var root = doc.querySelector('.main-nav');
        if (!root) return;
        // the site's own words in the language chosen: the logo, the links, a page's title and heading (data-label-xx, or data-html-xx for markup)
        var own = doc.querySelectorAll('[data-label-' + I.lang + ']');
        for (var i = 0; i < own.length; i++) own[i].textContent = own[i].getAttribute('data-label-' + I.lang);
        var marked = doc.querySelectorAll('[data-html-' + I.lang + ']');
        for (var m = 0; m < marked.length; m++) marked[m].innerHTML = marked[m].getAttribute('data-html-' + I.lang);
        if (!I.switcher || !tools || tools.querySelector('.lang-switch')) return;
        var box = el('div', 'lang-switch', { role: 'group', 'aria-label': I.t('nav.language') });
        I.available.forEach(function (code, n) {
            if (n) { var sep = el('span', '', { 'aria-hidden': 'true' }); sep.textContent = '|'; box.appendChild(sep); }
            var b = el('button', '', { type: 'button', lang: code, title: I.t('lang.' + code), 'aria-label': I.t('lang.' + code), 'aria-pressed': code === I.lang ? 'true' : 'false' });
            b.textContent = code.toUpperCase();
            b.addEventListener('click', function () { if (code !== I.lang) I.set(code); });
            box.appendChild(b);
        });
        tools.appendChild(box);
    }

    // ---------------------------------------------------------------- start
    if (!build()) { language(); return; }
    language();
    words();
    events();
    window.FamilyNav = {
        tools: function () { return tools; },       // the slot for the controls on the right
        refresh: schedule,                          // ask for the layout to be worked out again
        mode: function () { return mode; }
    };
    layout();
    // the links stay hidden until the page is loaded and the fonts are in, so they never jump from one layout to another
    function reveal() { revealed = true; layout(); }
    function later() { if (window.requestAnimationFrame) requestAnimationFrame(reveal); else reveal(); }
    function ready() {
        var fonts = doc.fonts && doc.fonts.ready;
        if (!fonts) return later();
        var done = false;
        function once() { if (!done) { done = true; later(); } }
        fonts.then(once, once);
        setTimeout(once, 900);
    }
    if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', ready); else ready();
})();
