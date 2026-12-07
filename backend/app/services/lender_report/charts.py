"""Reusable vector SVG chart renderer for Nidhara Lender Assessment Reports."""

import html
from app.schemas.lender_report import LenderChartDataset


_SVG_FONT_FAMILY = (
    "Noto Sans, Noto Sans Tamil, Noto Sans Malayalam, "
    "Noto Sans Devanagari, Noto Sans Kannada, Noto Sans Telugu, sans-serif"
)


def _esc(val: object) -> str:
    return html.escape(str(val), quote=False) if val is not None else "—"


def _wrap_label_lines(label: str, max_chars: int = 14) -> list[str]:
    """Split a bar label into at most 2 balanced lines for narrow SVG slots."""
    text = (label or "").strip()
    if len(text) <= max_chars or " " not in text:
        return [text]
    words = text.split()
    if len(words) == 1:
        return [text]
    mid = len(text) / 2
    best_idx = 1
    best_diff = abs(len(words[0]) - mid)
    for idx in range(1, len(words)):
        left = " ".join(words[:idx])
        diff = abs(len(left) - mid)
        if diff < best_diff:
            best_diff = diff
            best_idx = idx
    return [" ".join(words[:best_idx]), " ".join(words[best_idx:])]


def fmt_inr(amount: float | int, decimals: int = 0) -> str:
    """Format a numeric amount using Indian numbering commas and the INR symbol."""
    neg = amount < 0
    val = abs(float(amount))
    if decimals > 0:
        s = f"{val:.{decimals}f}"
        int_part, dec_part = s.split(".")
    else:
        int_part, dec_part = str(int(round(val))), ""
    if len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        formatted = ",".join(groups) + "," + last3
    else:
        formatted = int_part
    res = f"₹{formatted}" + (f".{dec_part}" if dec_part else "")
    return f"−{res}" if neg else res


def render_chart_svg(chart: LenderChartDataset, font_family: str = _SVG_FONT_FAMILY) -> str:
    """Render a LenderChartDataset to a clean, responsive inline vector SVG."""
    ff = (font_family or _SVG_FONT_FAMILY).replace('"', "")
    if chart.chart_type == "line":
        return _render_line_svg(chart, ff)
    return _render_bar_svg(chart, ff)


def render_chart_html(chart: LenderChartDataset, font_family: str = _SVG_FONT_FAMILY) -> str:
    """Render a chart card with Pango-shaped HTML title, subtitle, and axis/bar labels around geometry SVG."""
    ff = (font_family or _SVG_FONT_FAMILY).replace('"', "")
    header = (
        f'<div class="chart-title">{_esc(chart.title)}</div>'
        f'<div class="chart-subtitle">{_esc(chart.subtitle)}</div>'
    )
    if chart.chart_type == "line":
        w, h = 680, 150
        pad_l, pad_r, pad_t, pad_b = 72, 28, 18, 12
        cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
        values = chart.values or [0.0]
        labels = chart.labels or ["N/A"]
        max_v = max(max(values) * 1.18, 1.0)
        n = len(labels)
        pts = []
        for i, v in enumerate(values):
            x = pad_l + 22 + (i * (cw - 32) / max(1, n - 1)) if n > 1 else pad_l + cw / 2
            y = pad_t + ch - (v / max_v) * ch
            pts.append((x, y, v))
        grid = []
        for g in range(5):
            gv = max_v * g / 4
            gy = pad_t + ch - (g / 4) * ch
            grid.append(
                f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="#E2E8F0" stroke-width="1"/>'
                f'<text x="{pad_l - 8}" y="{gy + 3:.1f}" text-anchor="end" font-family="{ff}" font-size="9.5" fill="#4A5568">{_esc(fmt_inr(gv, chart.decimals))}</text>'
            )
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
        dots = "".join(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.2" fill="#1B4332" stroke="#FFFFFF" stroke-width="1.5"/>'
            f'<text x="{x:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-family="{ff}" font-size="9.5" font-weight="bold" fill="#1B4332">{_esc(fmt_inr(v, chart.decimals))}</text>'
            for x, y, v in pts
        )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" style="width:100%;height:auto;display:block;">'
            f'{"".join(grid)}'
            f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + ch}" stroke="#A0AEC0" stroke-width="1.2"/>'
            f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{w - pad_r}" y2="{pad_t + ch}" stroke="#A0AEC0" stroke-width="1.2"/>'
            f'<polyline fill="none" stroke="#2D6A4F" stroke-width="2.4" points="{poly}"/>'
            f'{dots}'
            f'</svg>'
        )
        x_html = "".join(f'<div class="chart-xlbl">{_esc(lbl)}</div>' for lbl in labels)
        return (
            f'<div class="chart-card">{header}{svg}'
            f'<div class="chart-xrow" style="padding-left:10.6%;padding-right:4.1%;">{x_html}</div>'
            f'</div>'
        )

    # Bar chart
    w, h = 680, 146
    pad_l, pad_r, pad_t, pad_b = 76, 24, 18, 12
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    bars = chart.bars
    vals = [b.value for b in bars] or [1.0]
    max_pos = max([v for v in vals if v > 0] or [1.0]) * 1.18
    min_neg = min([v for v in vals if v < 0] or [0.0]) * 1.22
    span = max(max_pos - min_neg, 1.0)

    def y_of(v: float) -> float:
        return pad_t + ((max_pos - v) / span) * ch

    y0 = y_of(0.0)
    grid = []
    for g in range(5):
        gv = min_neg + span * g / 4
        gy = y_of(gv)
        grid.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="#E2E8F0" stroke-width="1"/>'
            f'<text x="{pad_l - 8}" y="{gy + 3:.1f}" text-anchor="end" font-family="{ff}" font-size="9" fill="#4A5568">{_esc(fmt_inr(gv, chart.decimals))}</text>'
        )
    n = max(1, len(bars))
    slot_w = cw / n
    bar_w = min(72.0, slot_w * 0.52)
    rects = []
    sub_notes: list[str] = []
    for i, b in enumerate(bars):
        cx = pad_l + slot_w * (i + 0.5)
        bx = cx - bar_w / 2
        yv = y_of(b.value)
        by = min(y0, yv)
        bh = max(2.0, abs(y0 - yv))
        txt = b.display_text if b.display_text is not None else fmt_inr(b.value, chart.decimals)
        is_ascii_val = all(ord(c) < 128 or c in "₹−" for c in txt)
        val_svg = ""
        if is_ascii_val:
            ty = (by - 5) if b.value >= 0 else (by + bh + 11)
            val_svg = f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle" font-family="{ff}" font-size="9.5" font-weight="bold" fill="{b.color}">{_esc(txt)}</text>'
            sub_notes.append("")
        else:
            sub_notes.append(f'<div class="chart-bar-na">{_esc(txt)}</div>')
        rects.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="{b.color}" rx="2"/>'
            f'{val_svg}'
        )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" style="width:100%;height:auto;display:block;">'
        f'{"".join(grid)}'
        f'<line x1="{pad_l}" y1="{y0:.1f}" x2="{w - pad_r}" y2="{y0:.1f}" stroke="#718096" stroke-width="1.3"/>'
        f'{"".join(rects)}'
        f'</svg>'
    )
    lbls_html = "".join(
        f'<div class="chart-xlbl">{sub_notes[i]}{_esc(b.label)}</div>'
        for i, b in enumerate(bars)
    )
    return (
        f'<div class="chart-card">{header}{svg}'
        f'<div class="chart-xrow" style="padding-left:11.2%;padding-right:3.5%;">{lbls_html}</div>'
        f'</div>'
    )


def _render_line_svg(chart: LenderChartDataset, ff: str) -> str:
    w, h = 680, 225
    pad_l, pad_r, pad_t, pad_b = 72, 28, 46, 38
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    values = chart.values or [0.0]
    labels = chart.labels or ["N/A"]
    max_v = max(max(values) * 1.18, 1.0)
    n = len(labels)

    pts: list[tuple[float, float, float]] = []
    for i, v in enumerate(values):
        x = pad_l + 22 + (i * (cw - 32) / max(1, n - 1)) if n > 1 else pad_l + cw / 2
        y = pad_t + ch - (v / max_v) * ch
        pts.append((x, y, v))

    grid = []
    for g in range(5):
        gv = max_v * g / 4
        gy = pad_t + ch - (g / 4) * ch
        grid.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="#E2E8F0" stroke-width="1"/>'
            f'<text x="{pad_l - 8}" y="{gy + 3:.1f}" text-anchor="end" font-family="{ff}" font-size="9.5" fill="#4A5568">{_esc(fmt_inr(gv, chart.decimals))}</text>'
        )

    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.2" fill="#1B4332" stroke="#FFFFFF" stroke-width="1.5"/>'
        f'<text x="{x:.1f}" y="{y - 9:.1f}" text-anchor="middle" font-family="{ff}" font-size="9.5" font-weight="bold" fill="#1B4332">{_esc(fmt_inr(v, chart.decimals))}</text>'
        for x, y, v in pts
    )
    xlabels = "".join(
        f'<text x="{x:.1f}" y="{h - 12}" text-anchor="middle" font-family="{ff}" font-size="9.5" fill="#2D3748">{_esc(lbl)}</text>'
        for (x, _, _), lbl in zip(pts, labels)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" style="width:100%;height:auto;">'
        f'<rect width="{w}" height="{h}" fill="#FAFBFD" rx="4" stroke="#E2E8F0"/>'
        f'<text x="14" y="20" font-family="{ff}" font-size="11.5" font-weight="bold" fill="#1E3A5F">{_esc(chart.title)}</text>'
        f'<text x="14" y="34" font-family="{ff}" font-size="8.4" fill="#718096">{_esc(chart.subtitle)}</text>'
        f'{"".join(grid)}'
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + ch}" stroke="#A0AEC0" stroke-width="1.2"/>'
        f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{w - pad_r}" y2="{pad_t + ch}" stroke="#A0AEC0" stroke-width="1.2"/>'
        f'<polyline fill="none" stroke="#2D6A4F" stroke-width="2.4" points="{poly}"/>'
        f'{dots}{xlabels}'
        f'</svg>'
    )


def _render_bar_svg(chart: LenderChartDataset, ff: str) -> str:
    w, h = 680, 226
    pad_l, pad_r, pad_t, pad_b = 76, 24, 46, 50
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    bars = chart.bars
    vals = [b.value for b in bars] or [1.0]
    max_pos = max([v for v in vals if v > 0] or [1.0]) * 1.18
    min_neg = min([v for v in vals if v < 0] or [0.0]) * 1.22
    span = max(max_pos - min_neg, 1.0)

    def y_of(v: float) -> float:
        return pad_t + ((max_pos - v) / span) * ch

    y0 = y_of(0.0)
    grid = []
    for g in range(5):
        gv = min_neg + span * g / 4
        gy = y_of(gv)
        grid.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="#E2E8F0" stroke-width="1"/>'
            f'<text x="{pad_l - 8}" y="{gy + 3:.1f}" text-anchor="end" font-family="{ff}" font-size="9" fill="#4A5568">{_esc(fmt_inr(gv, chart.decimals))}</text>'
        )

    n = max(1, len(bars))
    slot_w = cw / n
    bar_w = min(72.0, slot_w * 0.52)
    rects = []
    for i, b in enumerate(bars):
        cx = pad_l + slot_w * (i + 0.5)
        bx = cx - bar_w / 2
        yv = y_of(b.value)
        by = min(y0, yv)
        bh = max(2.0, abs(y0 - yv))
        txt = b.display_text if b.display_text is not None else fmt_inr(b.value, chart.decimals)
        ty = (by - 6) if b.value >= 0 else (by + bh + 12)
        lines = _wrap_label_lines(b.label)
        if len(lines) == 1:
            lbl_svg = (
                f'<text x="{cx:.1f}" y="{h - 22}" text-anchor="middle" '
                f'font-family="{ff}" font-size="8.8" fill="#2D3748">{_esc(lines[0])}</text>'
            )
        else:
            lbl_svg = (
                f'<text x="{cx:.1f}" y="{h - 27}" text-anchor="middle" '
                f'font-family="{ff}" font-size="8.5" fill="#2D3748">'
                f'<tspan x="{cx:.1f}" dy="0">{_esc(lines[0])}</tspan>'
                f'<tspan x="{cx:.1f}" dy="11">{_esc(lines[1])}</tspan>'
                f'</text>'
            )
        rects.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="{b.color}" rx="2"/>'
            f'<text x="{cx:.1f}" y="{ty:.1f}" text-anchor="middle" font-family="{ff}" font-size="9.5" font-weight="bold" fill="{b.color}">{_esc(txt)}</text>'
            f'{lbl_svg}'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" style="width:100%;height:auto;">'
        f'<rect width="{w}" height="{h}" fill="#FAFBFD" rx="4" stroke="#E2E8F0"/>'
        f'<text x="14" y="20" font-family="{ff}" font-size="11.5" font-weight="bold" fill="#1E3A5F">{_esc(chart.title)}</text>'
        f'<text x="14" y="34" font-family="{ff}" font-size="8.4" fill="#718096">{_esc(chart.subtitle)}</text>'
        f'{"".join(grid)}'
        f'<line x1="{pad_l}" y1="{y0:.1f}" x2="{w - pad_r}" y2="{y0:.1f}" stroke="#718096" stroke-width="1.3"/>'
        f'{"".join(rects)}'
        f'</svg>'
    )
