/* @i18n settings */
/* Family site engine: the Settings page (settings.html).
 *
 * The page is drawn by the build with every control in place (build/settings_page.py); this script makes them work.
 * Each change is saved the moment it is made, with a short "Saved" that screen readers hear too. Nothing here keeps
 * anything of its own: text size, motion and highlights go through FamilyPrefs (prefs.js), the language through
 * FamilyI18n, and who the visitor is through FamilyVisitor (only on a site with visitor identity).
 */
(function () {
    'use strict';
    var doc = document, I = window.FamilyI18n, P = window.FamilyPrefs;
    var root = doc.querySelector('[data-stg-root]');
    if (!root || !P) return;
    var FLASH = 'fse-settings-flash';

    // ------------------------------------------------------------------ "Saved"
    var toastEl = doc.querySelector('[data-stg-toast]'), toastTimer = null;
    function toast(text) {
        if (!toastEl) return;
        clearTimeout(toastTimer);
        toastEl.hidden = false;
        toastEl.textContent = '';
        // a fresh node each time, so a screen reader announces a second "Saved" as well as the first
        var s = doc.createElement('span');
        s.textContent = text || I.t('settings.saved');
        toastEl.appendChild(s);
        toastEl.classList.remove('is-out');
        toastTimer = setTimeout(function () { toastEl.classList.add('is-out'); toastTimer = setTimeout(function () { toastEl.hidden = true; }, 300); }, 1800);
    }
    try { var f = sessionStorage.getItem(FLASH); if (f) { sessionStorage.removeItem(FLASH); setTimeout(function () { toast(I.t(f)); }, 80); } } catch (_) {}

    // ------------------------------------------------------------------ a group of choices
    function choices(name, current, onChange) {
        var inputs = root.querySelectorAll('input[name="' + name + '"]');
        function mark(v) { for (var i = 0; i < inputs.length; i++) inputs[i].checked = inputs[i].value === v; }
        mark(current);
        for (var i = 0; i < inputs.length; i++) inputs[i].addEventListener('change', function (e) { if (e.target.checked) onChange(e.target.value); });
        return mark;
    }

    // ------------------------------------------------------------------ appearance
    var markText = choices('textSize', P.get('textSize'), function (v) { P.set('textSize', v); toast(); });
    var markMotion = choices('motion', P.get('motion'), function (v) { P.set('motion', v); toast(); });
    // highlights on records: the same value as the Highlights button in the viewer. The row is there only on a site that draws one
    var markHl = choices('highlights', P.get('highlights'), function (v) { P.set('highlights', v); toast(); });
    P.on(function (name) { if (name === 'highlights' || name === null) markHl(P.get('highlights')); });     // changed in the viewer in another tab
    var deviceNote = root.querySelector('[data-stg-device]');
    if (deviceNote) deviceNote.hidden = !P.deviceReducesMotion();

    // ------------------------------------------------------------------ language
    var markLang = choices('lang', I.lang, function (v) {
        if (v === I.lang) return;
        try { sessionStorage.setItem(FLASH, 'settings.saved'); } catch (_) {}
        I.set(v);                    // keeps the choice and loads the page again in that language
    });

    // ------------------------------------------------------------------ who are you
    var V = window.FamilyVisitor, who = root.querySelector('[data-stg-who]');
    function el(tag, cls, text) { var n = doc.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
    function button(text, cls, fn) { var b = el('button', 'stg-btn' + (cls ? ' ' + cls : ''), text); b.type = 'button'; b.addEventListener('click', fn); return b; }
    function drawWho() {
        if (!who || !V) return;
        V.person().then(function (p) {
            who.textContent = '';
            var card = el('div', 'stg-who-card');
            if (p) {
                var src = V.photo(p);
                if (src) { var img = el('img', 'stg-face'); img.src = src; img.alt = ''; card.appendChild(img); }
                else card.appendChild(el('span', 'stg-face stg-face--none', String(p.knownAs || p.givenNames || p.displayName || '?').charAt(0).toUpperCase()));
                var t = el('div', 'stg-who-text');
                t.appendChild(el('span', 'stg-who-label', I.t('settings.whoIs')));
                t.appendChild(el('strong', 'stg-who-name', p.displayName));
                card.appendChild(t);
            } else {
                card.appendChild(el('p', 'stg-who-none', I.t(V.status() === 'skipped' ? 'settings.whoSkipped' : 'settings.whoNone')));
            }
            who.appendChild(card);
            var acts = el('div', 'stg-who-actions');
            acts.appendChild(button(I.t(p ? 'settings.whoChange' : 'settings.whoChoose'), p ? '' : 'stg-btn--main', function () { V.change(); }));
            if (V.status() !== 'none') acts.appendChild(button(I.t('settings.whoForget'), 'stg-btn--quiet', function () { V.clear(); toast(I.t('settings.whoForgotten')); }));
            who.appendChild(acts);
        });
    }
    if (V && who) { V.on(drawWho); drawWho(); }

    // ------------------------------------------------------------------ privacy and data
    var lock = root.querySelector('[data-stg-lock]');
    var access = (window.FamilySite || {}).access;
    if (lock) {
        if (!access || !access.logout) lock.parentNode.hidden = true;
        else lock.addEventListener('click', function () {
            fetch(access.logout, { method: 'POST', credentials: 'same-origin' }).then(function () { location.reload(); }, function () { location.reload(); });
        });
    }
    var reset = root.querySelector('[data-stg-reset]'), confirmBox = root.querySelector('[data-stg-confirm]');
    if (reset && confirmBox) {
        reset.setAttribute('aria-expanded', 'false');
        function ask(open) {
            confirmBox.hidden = !open;
            reset.setAttribute('aria-expanded', String(open));
            if (open) root.querySelector('[data-stg-reset-yes]').focus(); else reset.focus();
        }
        reset.addEventListener('click', function () { ask(confirmBox.hidden); });
        root.querySelector('[data-stg-reset-no]').addEventListener('click', function () { ask(false); });
        confirmBox.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.stopPropagation(); ask(false); } });
        root.querySelector('[data-stg-reset-yes]').addEventListener('click', function () {
            var reload = I.switcher && I.lang !== I.default;
            P.reset();
            if (I.switcher) I.forget();
            if (V && V.status() !== 'none') V.clear();
            markText(P.get('textSize')); markMotion(P.get('motion')); markHl(P.get('highlights')); markLang(I.default);
            ask(false);
            if (reload) { try { sessionStorage.setItem(FLASH, 'settings.resetDone'); } catch (_) {} location.reload(); return; }
            toast(I.t('settings.resetDone'));
        });
    }
})();
