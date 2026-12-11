"""UI and UX checks for a single-page app. The rules and limits live in catalog/uiux.json.

static() reads the page source. The browser checks are a script that
scripts/check_ui.py runs inside a real phone-sized browser window.
"""
import re


def static(html, rules):
    found = []

    def add(rule, ok, detail=""):
        found.append({"rule": rule, "ok": bool(ok), "detail": detail})

    add("lang", re.search(r"<html[^>]*\blang=\"[a-z-]+\"", html))
    add("title", re.search(r"<title>[^<]{3,60}</title>", html))
    add("viewport_meta", re.search(r"<meta name=\"viewport\" content=\"[^\"]*width=device-width", html))
    add("search_meta", re.search(r"<meta name=\"claude:search\" content=\"[^\"]{80,600}\"", html))
    add("light_and_dark_theme", "prefers-color-scheme:dark" in html.replace(" ", "") and '[data-theme="dark"]' in html)
    add("reduced_motion", "prefers-reduced-motion" in html)
    add("visible_focus", ":focus-visible" in html)
    add("no_blocking_dialogs", not re.search(r"\b(alert|confirm|prompt)\s*\(|window\.print", html))
    sizes = [float(x) for x in re.findall(r"font(?:-size)?:[^;{}]*?(\d+(?:\.\d+)?)px", html)]
    small = [x for x in sizes if x < rules["min_font_px"]]
    add("font_floor", not small, f"smallest={min(sizes) if sizes else 'none'}px")
    routes = re.findall(r"href=\"#([^\"]+)\"", html)
    bad = [r for r in routes if not re.fullmatch(r"[A-Za-z0-9-]+", r) or r in rules["single_page_app"]["reserved_route_names"] or r.startswith("comment-")]
    add("route_names", routes and not bad, f"routes={','.join(dict.fromkeys(routes))}")
    hosts = set(re.findall(r"(?:src|href)=\"https://([^/\"]+)", html)) - {"www.gov.uk"}
    outside = [h for h in hosts if h not in rules["allowed_hosts"]]
    add("allowed_hosts_only", not outside, f"hosts={','.join(sorted(hosts)) or 'none'}")
    add("no_viewport_height_units", not re.search(r"\d(vh|dvh)\b", html))
    add("sample_data_labelled", re.search(r"sample data", html, re.I))
    return [f for f in found if f["rule"] in rules["static_rules"]]


BROWSER_JS = r"""
(rules) => {
  const out = {};
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && !e.closest('[hidden]') && !e.closest('.sr'); };
  const name = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : '');
  const main = document.querySelector('main');
  out.no_sideways_scroll = { ok: document.documentElement.scrollWidth <= window.innerWidth && main.scrollWidth <= main.clientWidth + 1,
    detail: 'page=' + document.documentElement.scrollWidth + ' window=' + window.innerWidth + ' main=' + main.scrollWidth + '/' + main.clientWidth };
  const targets = [...document.querySelectorAll('button, a[href], textarea, input, select')].filter(vis).filter(e => !e.disabled && !e.closest('p'));
  const small = targets.filter(e => { const r = e.getBoundingClientRect(); return r.width < rules.min_tap_target_px - 0.5 || r.height < rules.min_tap_target_px - 0.5; });
  out.tap_targets = { ok: small.length === 0, detail: 'checked=' + targets.length + ' small=' + small.length + (small[0] ? ' first=' + name(small[0]) + ' ' + Math.round(small[0].getBoundingClientRect().width) + 'x' + Math.round(small[0].getBoundingClientRect().height) : '') };
  const texts = [...document.querySelectorAll('body *')].filter(e => !(e instanceof SVGElement) && vis(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()));
  const tiny = texts.filter(e => parseFloat(getComputedStyle(e).fontSize) < rules.min_font_px);
  out.font_floor = { ok: tiny.length === 0, detail: 'checked=' + texts.length + ' small=' + tiny.length + (tiny[0] ? ' first=' + name(tiny[0]) : '') };
  const rgb = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[,\s\/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const bg = (e) => { for (let n = e; n; n = n.parentElement) { const c = rgb(getComputedStyle(n).backgroundColor); if (c && c.a > 0.99) return c; } return { r: 255, g: 255, b: 255, a: 1 }; };
  const weak = [];
  for (const e of texts) {
    if (e.closest('[disabled]')) continue;
    const s = getComputedStyle(e); const fg = rgb(s.color); if (!fg) continue; const b = bg(e);
    const l1 = lum(fg), l2 = lum(b); const ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    const px = parseFloat(s.fontSize); const large = px >= 24 || (px >= 18.66 && parseInt(s.fontWeight) >= 600);
    if (ratio < (large ? rules.min_contrast_large_text : rules.min_contrast)) weak.push(name(e) + ' ' + ratio.toFixed(2));
  }
  out.contrast = { ok: weak.length === 0, detail: 'checked=' + texts.length + ' weak=' + weak.length + (weak[0] ? ' first=' + weak[0] : '') };
  const fields = [...document.querySelectorAll('textarea, input, select')];
  const unlabelled = fields.filter(f => !f.id || !document.querySelector('label[for="' + f.id + '"]'));
  const mute = [...document.querySelectorAll('button')].filter(vis).filter(b => !b.textContent.trim() && !b.getAttribute('aria-label'));
  out.controls_labelled = { ok: unlabelled.length === 0 && mute.length === 0, detail: 'fields=' + fields.length + ' unlabelled=' + unlabelled.length + ' silent_buttons=' + mute.length };
  const charts = [...document.querySelectorAll('[role="img"]')].filter(vis);
  const blank = charts.filter(c => !(c.getAttribute('aria-label') || '').trim() && !c.querySelector('title') && !c.getAttribute('aria-labelledby'));
  out.charts_described = { ok: charts.length > 0 ? blank.length === 0 : true, detail: 'charts=' + charts.length + ' undescribed=' + blank.length };
  return out;
}
"""
