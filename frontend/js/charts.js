import { esc, nf, signed } from "./format.js";

const STATUS_VAR = (s) => (s < 40 ? "var(--teal)" : s < 65 ? "var(--amber)" : "var(--rust)");

function polar(cx, cy, r, deg) {
  const a = (deg * Math.PI) / 180;
  return [cx + r * Math.cos(a), cy - r * Math.sin(a)];
}

function arc(cx, cy, r, from, to) {
  const [x1, y1] = polar(cx, cy, r, 180 - from * 1.8);
  const [x2, y2] = polar(cx, cy, r, 180 - to * 1.8);
  return `M${x1.toFixed(2)} ${y1.toFixed(2)}A${r} ${r} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
}

export function gauge(score, { label = "Skor ITPK", size = "" } = {}) {
  const s = Math.max(0, Math.min(100, score));
  const [mx, my] = polar(100, 100, 78, 180 - s * 1.8);
  const bands = [[0, 40, "var(--teal)"], [40, 65, "var(--amber)"], [65, 100, "var(--rust)"]]
    .map(([a, b, c]) => `<path d="${arc(100, 100, 78, a, b)}" stroke="${c}" stroke-opacity=".28" stroke-width="16" fill="none"/>`).join("");
  const fill = s > 0.3 ? `<path d="${arc(100, 100, 78, 0, s)}" stroke="${STATUS_VAR(s)}" stroke-width="16" fill="none" stroke-linecap="butt"/>` : "";
  return `<svg class="gauge ${size}" viewBox="0 0 200 124" role="img" aria-label="${esc(label)} ${nf(score, 0)} dari 100">
    ${bands}${fill}<circle cx="${mx.toFixed(2)}" cy="${my.toFixed(2)}" r="9" fill="var(--surface)" stroke="${STATUS_VAR(s)}" stroke-width="4"/>
    <text x="100" y="96" text-anchor="middle" font-family="var(--serif)" font-size="40" font-weight="600" fill="var(--ink)">${nf(score, 0)}</text>
    <text x="100" y="116" text-anchor="middle" font-size="11" fill="var(--ink3)">dari 100</text></svg>`;
}

export function sparkline(years, values, { w = 240, h = 64 } = {}) {
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const px = (i) => 28 + (i * (w - 56)) / (values.length - 1);
  const py = (v) => 24 + (h - 36) * (1 - (v - lo) / span);
  const pts = values.map((v, i) => `${px(i).toFixed(1)},${py(v).toFixed(1)}`).join(" ");
  const dots = values.map((v, i) => `<circle cx="${px(i).toFixed(1)}" cy="${py(v).toFixed(1)}" r="${i === values.length - 1 ? 4 : 2.5}" fill="var(--teal)"/>`).join("");
  return `<svg viewBox="0 0 ${w} ${h + 16}" class="chart" role="img" aria-label="TPT ${years[0]} sampai ${years.at(-1)}: ${values.map((v) => nf(v, 2)).join(", ")} persen">
    <polyline points="${pts}" fill="none" stroke="var(--teal)" stroke-width="2.5" stroke-linejoin="round"/>${dots}
    <text x="${px(0)}" y="${py(values[0]) - 7}" text-anchor="middle" font-size="11" fill="var(--ink2)">${nf(values[0], 1)}</text>
    <text x="${px(values.length - 1)}" y="${py(values.at(-1)) - 8}" text-anchor="middle" font-size="12" font-weight="700" fill="var(--ink)">${nf(values.at(-1), 1)}</text>
    <text x="${px(0)}" y="${h + 12}" text-anchor="middle" font-size="10.5" fill="var(--ink3)">${years[0]}</text>
    <text x="${px(values.length - 1)}" y="${h + 12}" text-anchor="middle" font-size="10.5" fill="var(--ink3)">${years.at(-1)}</text></svg>`;
}

export function lineBand(years, values, baseline, band) {
  const W = 420, H = 190, L = 34, R = 20, T = 18, B = 28;
  const xs = [...years, years.at(-1) + 1];
  const all = [...values, baseline - band, baseline + band];
  const lo = Math.floor(Math.min(...all) - 0.3), hi = Math.ceil(Math.max(...all) + 0.3);
  const x = (i) => L + (i * (W - L - R)) / (xs.length - 1);
  const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  const grid = [lo, (lo + hi) / 2, hi].map((g) => `<line x1="${L}" x2="${W - R}" y1="${y(g)}" y2="${y(g)}" stroke="var(--line)"/><text x="${L - 6}" y="${y(g) + 4}" text-anchor="end" font-size="10.5" fill="var(--ink3)">${nf(g, 1)}</text>`).join("");
  const line = values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const last = values.length - 1;
  const bx = x(last + 1);
  return `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="TPT ${years[0]} sampai ${years.at(-1)} dan baseline ${years.at(-1) + 1} ${nf(baseline, 2)} persen dengan rentang plus minus ${nf(band, 2)}">
    ${grid}<polyline points="${line}" fill="none" stroke="var(--teal)" stroke-width="2.5" stroke-linejoin="round"/>
    ${values.map((v, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3" fill="var(--teal)"/>`).join("")}
    <line x1="${x(last)}" y1="${y(values[last])}" x2="${bx}" y2="${y(baseline)}" stroke="var(--ink3)" stroke-dasharray="4 4" stroke-width="2"/>
    <rect x="${bx - 7}" y="${y(baseline + band)}" width="14" height="${y(baseline - band) - y(baseline + band)}" rx="4" fill="var(--amber)" fill-opacity=".35" stroke="var(--amber)"/>
    <circle cx="${bx}" cy="${y(baseline)}" r="4.5" fill="var(--surface)" stroke="var(--ink)" stroke-width="2"/>
    ${xs.map((yr, i) => `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" font-size="10.5" fill="var(--ink3)">${yr}</text>`).join("")}</svg>`;
}

function scatterFrame(W, H, L, R, T, B) {
  return { x: (v, a, b) => L + ((v - a) * (W - L - R)) / (b - a), y: (v, a, b) => T + (H - T - B) * (1 - (v - a) / (b - a)) };
}

export function quadrant(points, selected) {
  const W = 560, H = 360, f = scatterFrame(W, H, 44, 16, 16, 38);
  const X = (v) => f.x(v, -5.5, 4.5), Y = (v) => f.y(v, 0, 100);
  const pts = points.filter((p) => p.perubahan_tpt !== null).map((p) => {
    const sel = p.nama === selected;
    const col = STATUS_VAR(p.itpk);
    return `<g data-prov="${esc(p.nama)}" tabindex="0" role="button" aria-label="${esc(p.nama)}: skor ${nf(p.itpk, 0)}, perubahan TPT ${signed(p.perubahan_tpt, 2)} poin" style="cursor:pointer">
      <circle cx="${X(p.perubahan_tpt).toFixed(1)}" cy="${Y(p.itpk).toFixed(1)}" r="14" fill="transparent"/>
      <circle cx="${X(p.perubahan_tpt).toFixed(1)}" cy="${Y(p.itpk).toFixed(1)}" r="${sel ? 9 : 6.5}" fill="${col}" fill-opacity=".85" stroke="${sel ? "var(--ink)" : "var(--surface)"}" stroke-width="${sel ? 3 : 1.5}"/>
      <text x="${(X(p.perubahan_tpt) + 9).toFixed(1)}" y="${(Y(p.itpk) + 3.5).toFixed(1)}" font-size="9.5" fill="var(--ink2)">${esc(p.singkatan)}</text></g>`;
  }).join("");
  const corner = (tx, ty, anchor, text) => `<text x="${tx}" y="${ty}" text-anchor="${anchor}" font-size="10.5" font-weight="700" fill="var(--ink3)">${text}</text>`;
  return `<svg viewBox="0 0 ${W} ${H}" class="chart" role="group" aria-label="Sebaran provinsi: skor ITPK terhadap perubahan TPT 2021 sampai 2025">
    <line x1="${X(0)}" x2="${X(0)}" y1="16" y2="${H - 38}" stroke="var(--line2)"/><line x1="44" x2="${W - 16}" y1="${Y(40)}" y2="${Y(40)}" stroke="var(--line2)" stroke-dasharray="4 4"/>
    ${corner(54, 30, "start", "Tekanan tinggi, membaik")}${corner(W - 20, 30, "end", "Tekanan tinggi, memburuk")}
    ${corner(54, H - 46, "start", "Tekanan rendah, membaik")}${corner(W - 20, H - 46, "end", "Tekanan rendah, memburuk")}
    ${[-5, -2.5, 0, 2.5].map((t) => `<text x="${X(t)}" y="${H - 20}" text-anchor="middle" font-size="10.5" fill="var(--ink3)">${signed(t, 1)}</text>`).join("")}
    ${[0, 40, 65, 100].map((t) => `<text x="38" y="${Y(t) + 4}" text-anchor="end" font-size="10.5" fill="var(--ink3)">${t}</text>`).join("")}
    <text x="${(44 + W - 16) / 2}" y="${H - 4}" text-anchor="middle" font-size="11" fill="var(--ink2)">Perubahan TPT 2021 ke 2025 (poin persen)</text>${pts}</svg>`;
}

export function biplot(pca, selected) {
  const W = 560, H = 360, f = scatterFrame(W, H, 44, 16, 16, 38);
  const xs = pca.titik.map((p) => p.pc1), ys = pca.titik.map((p) => p.pc2);
  const ax = Math.ceil(Math.max(...xs.map(Math.abs)) + 0.5), ay = Math.ceil(Math.max(...ys.map(Math.abs)) + 0.5);
  const X = (v) => f.x(v, -ax, ax), Y = (v) => f.y(v, -ay, ay);
  const pts = pca.titik.map((p) => {
    const sel = p.nama === selected;
    return `<circle cx="${X(p.pc1).toFixed(1)}" cy="${Y(p.pc2).toFixed(1)}" r="${sel ? 8 : 5.5}" style="fill:var(--c${p.klaster})" stroke="${sel ? "var(--ink)" : "var(--surface)"}" stroke-width="${sel ? 3 : 1.2}"><title>${esc(p.nama)}</title></circle>`;
  }).join("");
  const names = { tpt: "TPT", rls: "RLS", ipm: "IPM", ump: "ln UMP", tpak: "TPAK", gini: "Gini" };
  const arrows = Object.entries(pca.beban).map(([k, [a, b]]) => {
    const ex = X(a * ax * 0.9), ey = Y(b * ay * 0.9);
    return `<line x1="${X(0)}" y1="${Y(0)}" x2="${ex.toFixed(1)}" y2="${ey.toFixed(1)}" stroke="var(--ink)" stroke-width="1.6" marker-end="url(#ah)"/>
      <text x="${(ex + (a >= 0 ? 4 : -4)).toFixed(1)}" y="${(ey + (b >= 0 ? -5 : 13)).toFixed(1)}" text-anchor="${a >= 0 ? "start" : "end"}" font-size="11" font-weight="700" fill="var(--ink)">${names[k]}</text>`;
  }).join("");
  return `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Biplot PCA 38 provinsi. PC1 ${nf(pca.varians[0] * 100, 1)} persen, PC2 ${nf(pca.varians[1] * 100, 1)} persen varians">
    <defs><marker id="ah" viewBox="0 0 8 8" refX="6" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="var(--ink)"/></marker></defs>
    <line x1="${X(0)}" x2="${X(0)}" y1="16" y2="${H - 38}" stroke="var(--line2)"/><line x1="44" x2="${W - 16}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--line2)"/>
    ${pts}${arrows}
    <text x="${(44 + W - 16) / 2}" y="${H - 8}" text-anchor="middle" font-size="11" fill="var(--ink2)">PC1 (${nf(pca.varians[0] * 100, 1)}% varians)</text>
    <text transform="translate(12 ${H / 2}) rotate(-90)" text-anchor="middle" font-size="11" fill="var(--ink2)">PC2 (${nf(pca.varians[1] * 100, 1)}%)</text></svg>`;
}

export function meter(pct, color = "var(--rust)") {
  return `<div class="meter" role="presentation"><i style="width:${Math.max(0, Math.min(100, pct)).toFixed(1)}%;background:${color}"></i></div>`;
}
