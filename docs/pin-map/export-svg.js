// export-svg.js: turn the rendered pin-map tables into standalone SVG files.
//
// Load index.html in a browser, run this file in it, then call exportSvgs().
// It returns an object mapping a file stem to SVG text, one entry for the
// legend, the 40-pin header, the three Pmod connectors and each device table.
//
// Every drawn element becomes a <rect> (background and border, plus the inset
// "in use" ring) and every rendered line of text becomes a <text> centred on
// the box the browser laid it out in. textLength pins each line to the width
// the browser measured, so a viewer without the same fonts still fits the text
// inside its cell.
(function () {
  function esc(t) {
    return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function num(v) { return Math.round(v * 100) / 100; }
  function visibleColor(c) {
    if (!c || c === "transparent") return null;
    var m = /rgba?\(([^)]+)\)/.exec(c);
    if (!m) return c;
    var p = m[1].split(",").map(parseFloat);
    return (p.length === 4 && p[3] === 0) ? null : c;
  }
  var SKIP_BOX = { TABLE: 1, TBODY: 1, THEAD: 1, TR: 1, COLGROUP: 1, COL: 1 };

  // Collect drawing items with page coordinates; each knows its bounding box.
  function walk(el, items) {
    var cs = getComputedStyle(el), r = el.getBoundingClientRect();
    if (cs.display === "none" || cs.visibility === "hidden" || r.width === 0 || r.height === 0) return;
    var bg = visibleColor(cs.backgroundColor);
    var bw = parseFloat(cs.borderTopWidth) || 0;
    var bc = bw > 0 ? visibleColor(cs.borderTopColor) : null;
    var rx = parseFloat(cs.borderTopLeftRadius) || 0;
    if (!SKIP_BOX[el.tagName] && (bg || bc)) {
      var h = bc ? bw / 2 : 0;
      items.push({ box: [r.left, r.top, r.right, r.bottom], draw: function (ox, oy) {
        return '<rect x="' + num(r.left - ox + h) + '" y="' + num(r.top - oy + h) + '" width="' + num(r.width - 2 * h)
          + '" height="' + num(r.height - 2 * h) + '" rx="' + num(rx) + '" fill="' + (bg || "none") + '"'
          + (bc ? ' stroke="' + bc + '" stroke-width="' + num(bw) + '"' : '') + '/>';
      } });
    }
    var sh = /^(rgba?\([^)]+\)) 0px 0px 0px ([\d.]+)px inset$/.exec(cs.boxShadow || "");
    if (sh) {
      var w = parseFloat(sh[2]);
      items.push({ box: [r.left, r.top, r.right, r.bottom], draw: function (ox, oy) {
        return '<rect x="' + num(r.left - ox + bw + w / 2) + '" y="' + num(r.top - oy + bw + w / 2) + '" width="' + num(r.width - 2 * bw - w)
          + '" height="' + num(r.height - 2 * bw - w) + '" rx="' + num(Math.max(0, rx - w)) + '" fill="none" stroke="' + sh[1]
          + '" stroke-width="' + num(w) + '"/>';
      } });
    }
    for (var n = el.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 3) textItem(n, cs, items);
      else if (n.nodeType === 1) walk(n, items);
    }
    var after = getComputedStyle(el, "::after");
    if (after && after.content && after.content !== "none" && after.content !== '""' && after.position === "absolute") {
      var txt = after.content.replace(/^"|"$/g, "");
      var fs = parseFloat(after.fontSize), right = parseFloat(after.right) || 0, top = parseFloat(after.top) || 0;
      items.push({ box: [r.left, r.top, r.right, r.bottom], draw: function (ox, oy) {
        return '<text x="' + num(r.right - bw - right - ox) + '" y="' + num(r.top + bw + top - oy)
          + '" text-anchor="end" dominant-baseline="hanging" font-family="' + esc(after.fontFamily) + '" font-size="' + num(fs)
          + '" fill="' + after.color + '">' + esc(txt) + '</text>';
      } });
    }
  }
  function textItem(n, cs, items) {
    var t = n.textContent;
    if (!t.trim()) return;
    var rg = document.createRange();
    rg.selectNodeContents(n);
    var rects = rg.getClientRects();
    if (!rects.length) return;
    var l = rects[0].left, tp = rects[0].top, rt = rects[0].right, bt = rects[0].bottom;
    for (var i = 1; i < rects.length; i++) {
      l = Math.min(l, rects[i].left); rt = Math.max(rt, rects[i].right);
      tp = Math.min(tp, rects[i].top); bt = Math.max(bt, rects[i].bottom);
    }
    // Keep single spaces at the ends: the measured box includes them, and they
    // separate this run from its neighbours ("TT", an arrow, "RPi").
    var text = t.replace(/\s+/g, " ");
    if (cs.textTransform === "uppercase") text = text.toUpperCase();
    var width = rt - l, cx = (l + rt) / 2, cy = (tp + bt) / 2;
    items.push({ box: [l, tp, rt, bt], draw: function (ox, oy) {
      return '<text xml:space="preserve" x="' + num(cx - ox) + '" y="' + num(cy - oy) + '" text-anchor="middle" dominant-baseline="central" font-family="'
        + esc(cs.fontFamily) + '" font-size="' + num(parseFloat(cs.fontSize)) + '" font-weight="' + cs.fontWeight + '" fill="' + cs.color
        + '" textLength="' + num(width) + '" lengthAdjust="spacingAndGlyphs"'
        + (cs.letterSpacing !== "normal" ? ' letter-spacing="' + cs.letterSpacing + '"' : '') + '>' + esc(text) + '</text>';
    } });
  }
  function svgOf(root, margin) {
    var items = [];
    walk(root, items);
    var l = Infinity, t = Infinity, r = -Infinity, b = -Infinity;
    items.forEach(function (it) {
      l = Math.min(l, it.box[0]); t = Math.min(t, it.box[1]); r = Math.max(r, it.box[2]); b = Math.max(b, it.box[3]);
    });
    var ox = l - margin, oy = t - margin, w = r - l + 2 * margin, h = b - t + 2 * margin;
    var body = items.map(function (it) { return it.draw(ox, oy); });
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + num(w) + '" height="' + num(h) + '" viewBox="0 0 ' + num(w) + ' ' + num(h) + '">\n'
      + '<rect width="100%" height="100%" fill="' + getComputedStyle(document.body).backgroundColor + '"/>\n'
      + body.join("\n") + '\n</svg>\n';
  }
  function slug(t) { return t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }

  window.exportSvgs = function () {
    var files = {};
    files["legend"] = svgOf(document.getElementById("legend"), 4);
    files["40-pin-header"] = svgOf(document.getElementById("pinout-box"), 4);
    files["pmod-connectors"] = svgOf(document.getElementById("pmod-tables"), 4);
    document.querySelectorAll("#dev-tables .devone").forEach(function (d) {
      files["device-" + slug(d.querySelector("h3").textContent)] = svgOf(d, 4);
    });
    return files;
  };
})();
