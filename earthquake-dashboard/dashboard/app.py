
import numpy as np
import pandas as pd
import panel as pn
import param
import html
import json
import hvplot.pandas  # noqa: F401  (adds .hvplot to DataFrames)
import holoviews as hv
import xyzservices.providers as xyz
from bokeh.palettes import Turbo256

from pathlib import Path

pn.extension(sizing_mode="stretch_width", throttled=True)

# ----------------------------
# Design settings (colours used everywhere)
# ----------------------------

ACCENT = "#2563eb"
HEADER = "#172554"

DEPTH_ORDER = ["Shallow", "Intermediate", "Deep"]
DEPTH_COLORS = {
    "Shallow": "#f59e0b",
    "Intermediate": "#10b981",
    "Deep": "#6366f1",
}

MONTH_TICKS = [
    (1, "Jan"), (2, "Feb"), (3, "Mar"), (4, "Apr"),
    (5, "May"), (6, "Jun"), (7, "Jul"), (8, "Aug"),
    (9, "Sep"), (10, "Oct"), (11, "Nov"), (12, "Dec"),
]

# ----------------------------
# Light / dark theme
# ----------------------------

# The moon/sun switch in the header reloads the page with ?theme=dark
# (or ?theme=default). We read that here and pick matching colours.
_theme_arg = pn.state.session_args.get("theme", [b""])[0]
_theme_arg = _theme_arg.decode() if isinstance(_theme_arg, bytes) else str(_theme_arg)
IS_DARK = _theme_arg.strip("'\"") == "dark"

THEMES = {
    "light": dict(
        page_bg="#f1f5f9", card_bg="#ffffff", border="#e2e8f0",
        text="#0f172a", muted="#64748b",
        shadow="0 1px 3px rgba(15, 23, 42, 0.08)",
        heat_cmap="Blues", heat_low_text="#0f172a", heat_high_text="white",
        legend_dot="#3b0f70", dot_outline="white",
        tiles_variant="Canvas/World_Light_Gray_Base",
        map_cmap=list(Turbo256),
    ),
    "dark": dict(
        # same greys Panel's dark chart theme uses (#181818 / #212121),
        # so cards and charts blend into one surface
        page_bg="#181818", card_bg="#212121", border="#2e2e2e",
        text="#e5e5e5", muted="#a3a3a3",
        shadow="0 1px 3px rgba(0, 0, 0, 0.5)",
        # dark navy -> bright blue, so empty months don't glow white
        heat_cmap=["#172554", "#1d4ed8", "#60a5fa", "#dbeafe"],
        heat_low_text="#e5e5e5", heat_high_text="#0f172a",
        legend_dot="#60a5fa", dot_outline="#181818",
        tiles_variant="Canvas/World_Dark_Gray_Base",
        # skip the darkest purples, they disappear on a dark map
        map_cmap=list(Turbo256[40:]),
    ),
}
T = THEMES["dark" if IS_DARK else "light"]

# Shared look for every chart
PLOT_OPTS = dict(
    responsive=True,
    shared_axes=False,   # zooming one chart must not zoom the others
    fontscale=1.05,
    toolbar="above",
)

# ----------------------------
# Load prepared dataset
# ----------------------------

ROOT = Path(__file__).resolve().parents[1]

df = pd.read_csv(ROOT / "data" / "earthquakes_cleaned.csv")

df["time"] = pd.to_datetime(df["time"], utc=True)

# Fixed category order so colours and boxes always appear
# as Shallow -> Intermediate -> Deep
df["depth_category"] = pd.Categorical(
    df["depth_category"],
    categories=DEPTH_ORDER,
    ordered=True,
)

MAG_MIN = float(df["mag"].min())
MAG_MAX = float(df["mag"].max())
DEPTH_MAX = float(np.ceil(df["depth"].max() / 5) * 5)

# ----------------------------
# Dashboard filters
# ----------------------------

# All three filters live in ONE object. This matters for the Reset
# button: param.update() changes all three values at once, so every
# chart is redrawn only one time (instead of three times in a row).
class FilterState(param.Parameterized):

    year = param.Selector(
        objects=["All"] + sorted(df["year"].dropna().unique().tolist()),
        default="All",
    )
    magnitude = param.Range(
        default=(MAG_MIN, MAG_MAX), bounds=(MAG_MIN, MAG_MAX)
    )
    depth = param.Range(
        default=(0, DEPTH_MAX), bounds=(0, DEPTH_MAX)
    )


state = FilterState()

year_filter = pn.widgets.Select.from_param(
    state.param.year, name="Year"
)

magnitude_filter = pn.widgets.RangeSlider.from_param(
    state.param.magnitude,
    name="Magnitude",
    step=0.1,
    bar_color=ACCENT,
)

depth_filter = pn.widgets.RangeSlider.from_param(
    state.param.depth,
    name="Depth (km)",
    step=5,
    bar_color=ACCENT,
)

reset_button = pn.widgets.Button(
    name="Reset filters",
    button_type="primary",
    button_style="outline",
    icon="refresh",
)


def reset_filters(event):
    # One combined update -> one redraw
    state.param.update(
        year="All",
        magnitude=(MAG_MIN, MAG_MAX),
        depth=(0, DEPTH_MAX),
    )


reset_button.on_click(reset_filters)

# ----------------------------
# Filter function
# ----------------------------

# pn.cache remembers recent results, so the six charts
# share one filtering step instead of repeating it six times.
@pn.cache(max_items=20)
def filter_data(year, magnitude, depth):

    filtered = df[
        df["mag"].between(magnitude[0], magnitude[1]) &
        df["depth"].between(depth[0], depth[1])
    ]

    if year != "All":
        filtered = filtered[filtered["year"] == year]

    return filtered


def empty_message(height):
    return pn.pane.Markdown(
        "No earthquakes match these filters.",
        height=height,
        styles={"color": T["muted"], "padding": "20px"},
    )

# ----------------------------
# KPI cards
# ----------------------------

def kpi_card(label, value, note, color):
    return f"""
    <div class="kpi" style="border-top: 4px solid {color};">
        <div class="kpi-label">{label}</div>
        <div class="kpi-value">{value}</div>
        <div class="kpi-note">{note}</div>
    </div>
    """


def create_statistics(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return pn.pane.HTML(
            '<div class="kpi-row">'
            + kpi_card("Total earthquakes", "0", "No matching events", "#94a3b8")
            + "</div>"
        )

    strongest = data.loc[data["mag"].idxmax()]
    strong_count = int((data["mag"] >= 5).sum())
    shallow_share = (data["depth"] < 70).mean() * 100

    cards = [
        kpi_card("Total earthquakes", f"{len(data):,}",
                 "Magnitude 2.5 and above", ACCENT),
        kpi_card("Average magnitude", f"{data['mag'].mean():.2f}",
                 f"Median {data['mag'].median():.2f}", "#0ea5e9"),
        kpi_card("Strongest event", f"M {strongest['mag']:.1f}",
                 str(strongest["place"])[:38], "#ef4444"),
        kpi_card("Strong (M5+)", f"{strong_count:,}",
                 f"{strong_count / len(data) * 100:.1f}% of events", "#f97316"),
        kpi_card("Average depth", f"{data['depth'].mean():.0f} km",
                 f"{shallow_share:.0f}% are shallow (&lt;70 km)", "#8b5cf6"),
    ]

    return pn.pane.HTML(
        '<div class="kpi-row">' + "".join(cards) + "</div>",
        margin=0,
    )

# ----------------------------
# Zoom-aware dot size
# ----------------------------

# Normally dots keep the same pixel size at every zoom level, so they
# look like dust when you zoom in. This small JavaScript callback runs
# in the browser: each time a chart is zoomed it makes the dots bigger
# (up to 4x) and returns them to normal when you zoom back out.
# It is used by the map, the scatter plot and the box plot outliers.
ZOOM_JS = """
const span = Math.abs(cb_obj.end - cb_obj.start);
const zoom = Math.min(4, Math.max(1, Math.pow(full_span / span, 0.45)));
for (const r of renderers) {
    const g = r.glyph;
    if (g.type === "Circle") {
        // box plot outliers are circles: scale their on-screen radius
        if (g._base_radius === undefined) { g._base_radius = g.radius.value; }
        g.radius = {value: g._base_radius * zoom, units: "screen"};
        continue;
    }
    const spec = g.size;
    const field = spec && spec.field;
    if (field) {
        // one size per dot (map: size depends on magnitude)
        const data = r.data_source.data;
        const key = "_base_" + field;
        if (data[key] === undefined) { data[key] = Float64Array.from(data[field]); }
        const base = data[key];
        const sizes = new Float64Array(base.length);
        for (let i = 0; i < base.length; i++) { sizes[i] = base[i] * zoom; }
        data[field] = sizes;
        r.data_source.change.emit();
    } else {
        // the same size for every dot (scatter plot, box plot outliers)
        if (g._base_size === undefined) {
            g._base_size = (typeof spec === "number") ? spec : (spec ? spec.value : null);
        }
        if (g._base_size == null) { continue; }
        g.size = {value: g._base_size * zoom};
    }
}
"""


def make_zoom_hook(axis="x", zoom_dimensions="both", max_zoom=40):
    """Return a HoloViews hook that makes the chart's dots grow on zoom.

    axis            -- which axis is watched to measure the zoom level
    zoom_dimensions -- "both", or "height" to zoom only up/down
                       (used for the box plot so category labels stay)
    max_zoom        -- how many times you can zoom in at most
    """

    def hook(plot, element):
        from bokeh.models import (
            BoxZoomTool, CustomJS, GlyphRenderer, PanTool, Range1d, WheelZoomTool,
        )

        fig = plot.state
        rng = fig.x_range if axis == "x" else fig.y_range

        for tool in fig.tools:
            if isinstance(tool, (WheelZoomTool, BoxZoomTool, PanTool)):
                tool.dimensions = zoom_dimensions

        if rng.start is None or rng.end is None or "zoom-dots" in rng.tags:
            return

        # Zoom limits: you can't zoom out past the data or pan away from it,
        # and you can't zoom in so far that the chart becomes empty.
        for r in (fig.x_range, fig.y_range):
            if isinstance(r, Range1d) and r.start is not None and r.end is not None:
                lo, hi = sorted((r.start, r.end))
                r.bounds = (lo, hi)
                r.min_interval = (hi - lo) / max_zoom

        dots = [
            r for r in fig.renderers
            if isinstance(r, GlyphRenderer)
            and type(r.glyph).__name__ in ("Scatter", "Circle")
        ]
        if not dots:
            return

        # Box plot outliers are drawn as circles whose radius is a fraction of
        # the category width (tiny). Give them a fixed on-screen radius instead.
        for r in dots:
            if type(r.glyph).__name__ == "Circle":
                r.glyph.radius_units = "screen"
                r.glyph.radius = 2

        rng.tags = [*rng.tags, "zoom-dots"]   # attach only once
        rng.js_on_change(
            "end",
            CustomJS(
                args=dict(renderers=dots, full_span=abs(rng.end - rng.start)),
                code=ZOOM_JS,
            ),
        )

    return hook


# ----------------------------
# Geographic map
# ----------------------------

def create_map(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return empty_message(520)

    # Dot size in pixels grows with magnitude:
    # At full-world view: M2.5 ~ 3.5 px, M5 ~ 5 px, M6 ~ 7 px, M7 ~ 10.5 px, M8.8 ~ 19.5 px
    # (they grow up to 4x when you zoom in, see make_zoom_hook).
    # (hvplot takes the square root of the size column, so we pass the area.)
    strength = (data["mag"] - MAG_MIN) / (MAG_MAX - MAG_MIN)
    dot_px = 3.5 + 16 * strength ** 2.5
    data = data.assign(dot_area=dot_px ** 2)

    # Draw small events first so big earthquakes sit on top
    data = data.sort_values("mag")

    return data.hvplot.points(
        x="longitude",
        y="latitude",
        geo=True,
        # free Esri basemap (no API key): light grey or dark grey
        tiles=xyz.Esri.WorldGrayCanvas(variant=T["tiles_variant"]),
        color="depth",
        size="dot_area",
        alpha=0.65,
        line_color=T["dot_outline"],
        line_width=0.4,
        cmap=T["map_cmap"],
        clabel="Depth (km)",
        hover_cols=["place", "time", "mag", "depth", "magnitude_category"],
        height=520,
        xaxis=None,
        yaxis=None,
        **PLOT_OPTS,
    ).opts(
        hv.opts.Points(hooks=[make_zoom_hook("x", max_zoom=150)]),
    ).opts(data_aspect=None, aspect=None)

# ----------------------------
# Top 10 earthquake locations (horizontal bars)
# ----------------------------

def create_top_locations(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return empty_message(400)

    locations = (
        data.groupby("place")
        .size()
        .reset_index(name="count")
        .nlargest(10, "count")
        .sort_values("count", ascending=True)
    )

    top = locations["count"].max()

    bars = hv.Bars(
        locations, kdims="place", vdims="count"
    ).opts(
        invert_axes=True,          # horizontal bars
        color=ACCENT,
        line_color=None,
        tools=["hover"],
        default_tools=["save"],    # no zoom/pan: it would hide the names
        xlabel="",
        ylabel="Number of earthquakes",
        ylim=(0, top * 1.12),      # room for the numbers
        show_grid=True,
    )

    # Write the exact count at the end of each bar
    labels_data = locations.assign(
        label_pos=locations["count"] + top * 0.01,
        label=locations["count"].map("{:,}".format),
    )
    labels = hv.Labels(
        labels_data, kdims=["place", "label_pos"], vdims="label"
    ).opts(
        invert_axes=True,
        text_align="left",
        default_tools=[],
        text_font_size="10pt",
        text_color=T["text"],
    )

    return (bars * labels).opts(
        height=400, responsive=True, fontscale=1.05, toolbar="above",
        shared_axes=False,
    )


# ----------------------------
# Scatter plot
# ----------------------------

def create_scatter(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return empty_message(340)

    return data.hvplot.scatter(
        x="depth",
        y="mag",
        by="depth_category",
        color=[DEPTH_COLORS[c] for c in DEPTH_ORDER],
        size=4,
        alpha=0.45,
        hover_cols=["place", "time"],
        height=340,
        xlabel="Depth (km)",
        ylabel="Magnitude",
        legend="top_right",
        **PLOT_OPTS,
    ).opts(
        legend_opts={"title": None, "background_fill_alpha": 0.7},
        hooks=[make_zoom_hook("x")],   # dots grow when zooming in
    )

# ----------------------------
# Monthly heatmap
# ----------------------------

def create_heatmap(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return empty_message(340)

    monthly = (
        data.groupby(["year", "month"])
        .size()
        .reset_index(name="count")
    )

    # Text labels (Jan, Feb ... / 2020, 2021 ...) read better than numbers
    monthly["month_name"] = monthly["month"].map(dict(MONTH_TICKS))
    monthly["year"] = monthly["year"].astype(int).astype(str)

    # White text on dark cells, dark text on light cells
    threshold = monthly["count"].min() + 0.6 * (monthly["count"].max() - monthly["count"].min())
    monthly["text_color"] = np.where(
        monthly["count"] > threshold, T["heat_high_text"], T["heat_low_text"]
    )

    # Short label inside each cell, e.g. 2,345 -> "2.3k"
    monthly["label"] = (monthly["count"] / 1000).map("{:.1f}k".format)

    month_order = [name for _, name in MONTH_TICKS]
    year_order = sorted(monthly["year"].unique(), reverse=True)

    heatmap = hv.HeatMap(
        monthly, kdims=["month_name", "year"], vdims="count"
    ).redim.values(month_name=month_order, year=year_order).opts(
        cmap=T["heat_cmap"],
        colorbar=False,
        line_color=T["card_bg"],
        line_width=2,
        tools=["hover"],
        default_tools=["save"],    # no zoom/pan: it would hide months/years
        xlabel="",
        ylabel="",
        xrotation=45,
    )

    # Write the number inside each cell (no colour bar needed)
    labels = hv.Labels(
        monthly, kdims=["month_name", "year"], vdims=["label", "text_color"]
    ).redim.values(month_name=month_order, year=year_order).opts(
        text_font_size="7pt",
        default_tools=[],
        text_color="text_color",
    )

    return (heatmap * labels).opts(
        height=340, responsive=True, fontscale=1.0, toolbar="above",
        shared_axes=False,
    )

# ----------------------------
# Magnitude distribution
# ----------------------------

def create_boxplot(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return empty_message(340)

    return data.hvplot.box(
        y="mag",
        by="depth_category",
        c="depth_category",
        cmap=DEPTH_COLORS,
        legend=False,
        height=340,
        xlabel="Depth category",
        ylabel="Magnitude",
        **PLOT_OPTS,
    ).opts(
        box_alpha=0.85,
        outlier_alpha=0.15,
        box_line_color=T["text"],
        whisker_color=T["text"],
        outlier_color=T["muted"],
        # zoom only up/down so the category names stay visible,
        # and outlier dots grow when zooming in
        hooks=[make_zoom_hook("y", zoom_dimensions="height")],
    )

# ----------------------------
# Link all widgets to plots
# ----------------------------

controls = {
    "year": state.param.year,
    "magnitude": state.param.magnitude,
    "depth": state.param.depth,
}

statistics = pn.bind(create_statistics, **controls)
earthquake_map = pn.bind(create_map, **controls)
top_locations = pn.bind(create_top_locations, **controls)
scatter_plot = pn.bind(create_scatter, **controls)
heatmap = pn.bind(create_heatmap, **controls)
boxplot = pn.bind(create_boxplot, **controls)

# ----------------------------
# Card helper: white box with a title and subtitle
# ----------------------------

def card(title, subtitle, content):
    return pn.Column(
        pn.pane.HTML(
            f'<div class="card-title">{title}</div>'
            f'<div class="card-sub">{subtitle}</div>',
            margin=(0, 0, 4, 0),
        ),
        pn.panel(content, loading_indicator=True),
        css_classes=["dash-card"],
        margin=6,
    )

# ----------------------------
# Page styling
# ----------------------------

# Colour variables change with the theme; the rules below only use them.
CSS_VARS = f"""
:root {{
    --page-bg: {T["page_bg"]};
    --card-bg: {T["card_bg"]};
    --border: {T["border"]};
    --text: {T["text"]};
    --muted: {T["muted"]};
    --shadow: {T["shadow"]};
}}
"""

CSS = CSS_VARS + """
#main, .main { background: var(--page-bg) !important; }
.main .card-margin, .main { padding: 8px !important; }

.kpi-row {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 12px;
    margin: 6px;
}
.kpi {
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 16px;
    box-shadow: var(--shadow);
}
.kpi-label {
    font-size: 12px; text-transform: uppercase;
    letter-spacing: .04em; color: var(--muted); font-weight: 600;
}
.kpi-value {
    font-size: 26px; font-weight: 700; color: var(--text);
    margin: 2px 0;
}
.kpi-note {
    font-size: 12px; color: var(--muted);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.dash-card {
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px 8px 14px;
    box-shadow: var(--shadow);
}
.card-title { font-size: 15px; font-weight: 700; color: var(--text); }
.card-sub { font-size: 12px; color: var(--muted); }

.sidebar-note { font-size: 13px; color: var(--muted); line-height: 1.5; }


@media (max-width: 1100px) {
    .kpi-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
"""

# raw_css is stored per browser session, so light and dark users never mix
pn.config.raw_css.append(CSS)



# Small legend that explains dot size = magnitude
def _dot(px, label):
    return (
        f'<span style="display:inline-flex;align-items:center;gap:4px;margin-right:12px;">'
        f'<span style="width:{px}px;height:{px}px;border-radius:50%;'
        f'background:{T["legend_dot"]};opacity:.8;display:inline-block;"></span>{label}</span>'
    )

MAG_LEGEND = (
    '<div style="margin-top:6px;font-size:12px;color:var(--text);">'
    '<b style="margin-right:8px;">Dot size = magnitude:</b>'
    + _dot(4, "M3") + _dot(6, "M5") + _dot(10, "M7") + _dot(18, "M8+")
    + "</div>"
)

# ----------------------------
# Status badge (shows when the dashboard is working)
# ----------------------------

# Panel knows when Python is busy filtering data and redrawing charts.
# A hidden indicator receives that busy state (pn.state.sync_busy), and a
# small JavaScript link swaps the badge text in the browser:
#   green "Ready"  <->  spinning "Updating charts…"
# Everything happens in the browser, so it is fast and works for every
# open tab independently.
BADGE_CSS = """
/* Status badge in the header (replaces the default busy circle) */
.status-badge {
    display: inline-flex; align-items: center; gap: 8px;
    padding: 5px 12px; border-radius: 999px;
    font-size: 13px; font-weight: 600; white-space: nowrap;
    border: 1px solid rgba(255, 255, 255, 0.25);
    background: rgba(255, 255, 255, 0.08); color: #ffffff;
}
.status-dot {
    width: 9px; height: 9px; border-radius: 50%;
    background: #22c55e; box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.25);
}
.status-badge.busy { background: rgba(37, 99, 235, 0.35); border-color: #60a5fa; }
.status-spinner {
    width: 12px; height: 12px; border-radius: 50%;
    border: 2px solid rgba(255, 255, 255, 0.35); border-top-color: #ffffff;
    animation: status-spin 0.8s linear infinite;
}
@keyframes status-spin { to { transform: rotate(360deg); } }
"""

READY_HTML = (
    '<div class="status-badge">'
    '<span class="status-dot"></span>Ready</div>'
)
BUSY_HTML = (
    '<div class="status-badge busy">'
    '<span class="status-spinner"></span>Updating charts…</div>'
)

# (a hidden checkbox: it has a True/False value that can be linked to JavaScript)
busy_flag = pn.widgets.Checkbox(value=False, visible=False)
pn.state.sync_busy(busy_flag)

badge = pn.pane.HTML(
    READY_HTML, margin=(0, 10), sizing_mode="fixed", width=170,
    stylesheets=[BADGE_CSS],
)

busy_flag.jslink(
    badge,
    code={
        # Panel expects HTML text in escaped form (&lt;div&gt;), so escape it
        "value": f"target.text = source.active ? {json.dumps(html.escape(BUSY_HTML))} "
                 f": {json.dumps(html.escape(READY_HTML))};"
    },
)

status = pn.Row(pn.HSpacer(), busy_flag, badge, align="center")

# Loading overlay on each chart uses the same blue as the dashboard
pn.config.loading_spinner = "arc"
pn.config.loading_color = ACCENT


# ----------------------------
# Dashboard layout
# ----------------------------

sidebar = [
    pn.pane.Markdown("### Filters", margin=(0, 10)),
    year_filter,
    magnitude_filter,
    depth_filter,
    reset_button,
    pn.layout.Divider(),
    pn.pane.HTML(
        """
        <div class="sidebar-note">
        <b>How to read the map</b><br>
        Each dot is one earthquake. <b>Colour</b> shows depth
        (blue = shallow, red = deep) and <b>size</b> shows magnitude.
        Hover over a dot for details.<br><br>
        <b>Data:</b> USGS Earthquake Catalog, 2020–2025,
        magnitude ≥ 2.5.
        </div>
        """
    ),
]

main = pn.Column(
    statistics,

    # Row 1: full-width map
    card("Global Earthquake Map",
         "Colour = depth · scroll to zoom (dots grow as you zoom in) · hover a dot for details"
         + MAG_LEGEND,
         earthquake_map),

    # Row 2: three analysis charts side by side
    pn.Row(
        card("Magnitude vs Depth",
             "Is there a relationship between strength and depth?",
             scatter_plot),
        card("Monthly Activity",
             "Number of earthquakes per month and year",
             heatmap),
        card("Magnitude by Depth Category",
             "How strong are shallow, intermediate and deep events?",
             boxplot),
    ),

    # Row 3 (last): full-width top 10 locations
    card("Top 10 Earthquake Locations",
         "Places with the most recorded earthquakes (number shown at the end of each bar)",
         top_locations),
    margin=0,
)

template = pn.template.FastListTemplate(
    title="Global Earthquake Explorer",
    sidebar=sidebar,
    sidebar_width=280,
    main=[main],
    main_layout=None,
    main_max_width="",
    header=[status],
    busy_indicator=None,   # replaced by the clearer status badge
    accent_base_color=ACCENT,
    header_background=HEADER,
)

template.servable()
