"""The visitor's Settings page (settings.html): text size, motion, highlights on records, language, who they are, and
a reset.

Every site gets it, behind the gear at the far right of the bar. A section appears only when there is something real
to choose: "Who are you?" only on a site with visitor identity, the language only on a site with more than one,
"Highlights on records" only on a site that draws at least one (cfg['_highlights_shown'], set by the build), and
"Lock this device" only on a protected site. The page is drawn here with the controls in place; engine/settings.js
makes them work and saves each change as it is made (prefs.js, FamilyVisitor, FamilyI18n). See docs/settings.md.
"""
import html

import i18n
from stories import variants


def esc(s):
    return html.escape(str(s if s is not None else ''), quote=True)


def w(cfg, key, tag='span', cls='', **vars):
    """The engine's words for a key, in an element the browser rewrites when a visitor chooses another language."""
    text, attrs = variants(cfg, lambda l: i18n.t(l, key, **vars))
    c = ' class="%s"' % cls if cls else ''
    return '<%s%s%s>%s</%s>' % (tag, c, attrs, esc(text), tag)


def radio(cfg, name, value, label_key, extra=''):
    ident = 'stg-%s-%s' % (name, value)
    return ('<label class="stg-opt" for="%s"><input type="radio" id="%s" name="%s" value="%s"%s>%s</label>'
            % (ident, ident, name, esc(value), extra, w(cfg, label_key)))


def body(cfg):
    st = i18n.settings(cfg)
    out = ['<header class="stg-head">', w(cfg, 'settings.heading', 'h1'), w(cfg, 'settings.lead', 'p', 'stg-lead'), '</header>',
           '<noscript><p class="stg-noscript">%s</p></noscript>' % esc(i18n.t(st['default'], 'settings.noscript')),
           '<p class="stg-toast" role="status" aria-live="polite" data-stg-toast hidden></p>',
           '<div class="stg-sections" data-stg-root>']

    if cfg.get('_visitor'):
        out += ['<section class="stg-sec" id="who" aria-labelledby="who-h">',
                w(cfg, 'settings.whoHeading', 'h2', 'stg-sec-title').replace('<h2', '<h2 id="who-h"', 1),
                w(cfg, 'settings.whoDesc', 'p', 'stg-desc'),
                '<div class="stg-who" data-stg-who aria-live="polite"></div>',
                '</section>']

    if st['switcher']:
        names = ''.join(
            '<label class="stg-opt" for="stg-lang-%s" lang="%s"><input type="radio" id="stg-lang-%s" name="lang" value="%s"><span>%s</span></label>'
            % (l, l, l, l, esc(i18n.t(l, 'lang.' + l))) for l in st['available'])
        example = lambda l: i18n.t(l, 'settings.langDesc', example=i18n.date_text(l, 1891, 3, 12))
        text, attrs = variants(cfg, example)
        out += ['<section class="stg-sec" id="language" aria-labelledby="lang-h">',
                w(cfg, 'settings.langHeading', 'h2', 'stg-sec-title').replace('<h2', '<h2 id="lang-h"', 1),
                '<fieldset class="stg-field">', '<legend class="stg-legend">%s</legend>' % w(cfg, 'settings.langLegend'),
                '<div class="stg-seg" data-stg-lang>%s</div>' % names,
                '<p class="stg-desc"%s>%s</p>' % (attrs, esc(text)), '</fieldset>', '</section>']

    out += ['<section class="stg-sec" id="appearance" aria-labelledby="look-h">',
            w(cfg, 'settings.appearanceHeading', 'h2', 'stg-sec-title').replace('<h2', '<h2 id="look-h"', 1),
            '<fieldset class="stg-field">', '<legend class="stg-legend">%s</legend>' % w(cfg, 'settings.textLegend'),
            w(cfg, 'settings.textDesc', 'p', 'stg-desc'),
            '<div class="stg-seg stg-seg--text" data-stg-text>%s%s%s</div>' % (
                radio(cfg, 'textSize', 'standard', 'settings.textStandard', ' data-size="1"'),
                radio(cfg, 'textSize', 'large', 'settings.textLarge', ' data-size="2"'),
                radio(cfg, 'textSize', 'larger', 'settings.textLarger', ' data-size="3"')),
            w(cfg, 'settings.textSample', 'p', 'stg-sample'),
            '</fieldset>',
            '<fieldset class="stg-field">', '<legend class="stg-legend">%s</legend>' % w(cfg, 'settings.motionLegend'),
            w(cfg, 'settings.motionDesc', 'p', 'stg-desc'),
            '<div class="stg-seg" data-stg-motion>%s%s</div>' % (
                radio(cfg, 'motion', 'device', 'settings.motionDevice'), radio(cfg, 'motion', 'reduce', 'settings.motionReduce')),
            w(cfg, 'settings.motionDeviceOn', 'p', 'stg-note').replace('<p', '<p data-stg-device hidden', 1),
            '</fieldset>']
    shown = bool(cfg.get('_highlights_shown'))
    if shown:
        # the same value as the Highlights button in the viewer (prefs.js: highlights)
        out += ['<fieldset class="stg-field">', '<legend class="stg-legend">%s</legend>' % w(cfg, 'settings.hlLegend'),
                w(cfg, 'settings.hlDesc', 'p', 'stg-desc'),
                '<div class="stg-seg" data-stg-highlights>%s%s</div>' % (
                    radio(cfg, 'highlights', 'on', 'settings.hlOn'), radio(cfg, 'highlights', 'off', 'settings.hlOff')),
                '</fieldset>']
    out += ['</section>']

    out += ['<section class="stg-sec" id="privacy" aria-labelledby="priv-h">',
            w(cfg, 'settings.privacyHeading', 'h2', 'stg-sec-title').replace('<h2', '<h2 id="priv-h"', 1),
            w(cfg, 'settings.privacyDesc', 'p', 'stg-desc')]
    if cfg.get('_access'):
        out += ['<div class="stg-action">', '<button type="button" class="stg-btn" data-stg-lock>%s</button>' % w(cfg, 'settings.lock'),
                w(cfg, 'settings.lockDesc', 'p', 'stg-desc'), '</div>']
    out += ['<div class="stg-action" data-stg-reset-box>',
            '<button type="button" class="stg-btn stg-btn--quiet" data-stg-reset>%s</button>' % w(cfg, 'settings.reset'),
            w(cfg, 'settings.resetDescHl' if shown else 'settings.resetDesc', 'p', 'stg-desc'),
            '<div class="stg-confirm" data-stg-confirm hidden>%s<div class="stg-confirm-actions">'
            '<button type="button" class="stg-btn stg-btn--danger" data-stg-reset-yes>%s</button>'
            '<button type="button" class="stg-btn stg-btn--quiet" data-stg-reset-no>%s</button></div></div>' % (
                w(cfg, 'settings.resetConfirm', 'p', 'stg-confirm-q'), w(cfg, 'settings.resetYes'), w(cfg, 'settings.resetNo')),
            '</div>', '</section>', '</div>']
    return '\n'.join(out)
