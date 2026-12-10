
import numpy as np
import pandas as pd
import panel as pn
import param
import html
import json
import re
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

# ----------------------------
# Location search index
# ----------------------------

# USGS describes each earthquake's place like
#   "31 km SSW of Ashkasham, Afghanistan"  or  "south of the Fiji Islands".
# The part after the last comma is the country / region and the part after
# " of " is the nearest town. These names become the search suggestions.

# USGS uses short codes for some US states and Mexico
REGION_CODES = {
    "AK": "Alaska", "CA": "California", "HI": "Hawaii", "ID": "Idaho",
    "KS": "Kansas", "MT": "Montana", "MX": "Mexico", "NM": "New Mexico",
    "NV": "Nevada", "OK": "Oklahoma", "OR": "Oregon", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "WA": "Washington",
}

_place = df["place"].fillna("").astype(str)
_region = _place.str.rsplit(",", n=1).str[-1].str.strip()
_town = _place.str.extract(r" of (.+?),")[0].str.strip()

# Full region name for every earthquake ("CA" -> "California")
df["region"] = _region.replace(REGION_CODES)

# Lower-case text that a search is matched against
df["search_text"] = (_place + " | " + df["region"]).str.lower()

# Suggestions are ordered by number of earthquakes, so typing "Japan"
# suggests "Japan" first and smaller places like "eastern Sea of Japan" later.
_name_counts = (
    pd.concat([df["region"], _town])
    .dropna()
    .value_counts()
)
LOCATION_OPTIONS = [
    name for name in _name_counts.index
    # skip USGS names of single famous events, e.g. "Japan Earthquake"
    if "earthquake" not in name.lower() and not name[:1].isdigit()
]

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
    search = param.String(default="")   # country / region / town name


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

search_input = pn.widgets.AutocompleteInput.from_param(
    state.param.search,
    name="",
    options=LOCATION_OPTIONS,
    placeholder="Search a country, region or town, e.g. Japan, Chile, Anchorage",
    case_sensitive=False,
    search_strategy="includes",   # "pan" also suggests "Japan"
    min_characters=2,
    restrict=False,               # any text can be searched
    width=420,
    sizing_mode="fixed",
)

clear_search_button = pn.widgets.Button(
    name="Clear",
    icon="x",
    button_type="primary",
    button_style="outline",
    width=90,
    sizing_mode="fixed",
)
clear_search_button.on_click(lambda event: setattr(state, "search", ""))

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
        search="",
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


# ----------------------------
# "No data" state
# ----------------------------

# Shown inside a chart card when nothing matches. It keeps the card's
# height (so the page doesn't jump), explains why it is empty, and offers
# a button that fixes it.

EMPTY_ICON = """
<svg width="44" height="44" viewBox="0 0 24 24" fill="none"
     stroke="currentColor" stroke-width="1.6" stroke-linecap="round"
     stroke-linejoin="round" aria-hidden="true">
  <circle cx="11" cy="11" r="7"></circle>
  <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
  <line x1="8.5" y1="11" x2="13.5" y2="11"></line>
</svg>
"""


def empty_state(height, title="No earthquakes match these filters",
                message="Try widening the magnitude or depth range, "
                        "or choose another year.",
                actions=("reset",)):
    buttons = []
    if "clear_search" in actions:
        b = pn.widgets.Button(name="Clear search", icon="x",
                              button_type="primary", width=140,
                              sizing_mode="fixed")
        b.on_click(lambda event: setattr(state, "search", ""))
        buttons.append(b)
    if "reset" in actions:
        b = pn.widgets.Button(name="Reset filters", icon="refresh",
                              button_type="primary", button_style="outline",
                              width=140, sizing_mode="fixed")
        b.on_click(reset_filters)
        buttons.append(b)

    return pn.Column(
        pn.layout.VSpacer(),
        pn.pane.HTML(
            f"""
            <div class="empty-state">
              <div class="empty-icon">{EMPTY_ICON}</div>
              <div class="empty-title">{title}</div>
              <div class="empty-text">{message}</div>
            </div>
            """,
            sizing_mode="stretch_width",
        ),
        pn.Row(pn.HSpacer(), *buttons, pn.HSpacer()),
        pn.layout.VSpacer(),
        height=height,
        sizing_mode="stretch_width",
        css_classes=["empty-box"],
        margin=(4, 0),
    )


def empty_message(height):
    return empty_state(height)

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


def create_statistics(year, magnitude, depth, search=""):

    # Follows the location search of the map
    data = searched_data(year, magnitude, depth, search)
    place = html.escape(search.strip())

    if data.empty:
        grey = "#94a3b8"
        note = f"No results for {place}" if place else "No matching events"
        cards = [
            kpi_card("Total earthquakes", "0", note, grey),
            kpi_card("Average magnitude", "–", "No data", grey),
            kpi_card("Strongest event", "–", "No data", grey),
            kpi_card("Strong (M5+)", "–", "No data", grey),
            kpi_card("Average depth", "–", "No data", grey),
        ]
        return pn.pane.HTML(
            '<div class="kpi-row empty">' + "".join(cards) + "</div>",
            margin=0,
        )

    strongest = data.loc[data["mag"].idxmax()]
    strong_count = int((data["mag"] >= 5).sum())
    shallow_share = (data["depth"] < 70).mean() * 100

    # While a place is searched, the first card says which place it is
    total_note = f"in {place}" if place else "Magnitude 2.5 and above"
    strongest_place = html.escape(str(strongest["place"]))

    cards = [
        kpi_card("Total earthquakes", f"{len(data):,}", total_note, ACCENT),
        kpi_card("Average magnitude", f"{data['mag'].mean():.2f}",
                 f"Median {data['mag'].median():.2f}", "#0ea5e9"),
        kpi_card("Strongest event", f"M {strongest['mag']:.1f}",
                 f'<span title="{strongest_place}">{strongest_place}</span>',
                 "#ef4444"),
        kpi_card("Strong (M5+)", f"{strong_count:,}",
                 f"{strong_count / len(data) * 100:.1f}% of events", "#f97316"),
        kpi_card("Average depth", f"{data['depth'].mean():.0f} km",
                 f"{shallow_share:.0f}% are shallow (&lt;70 km)", "#8b5cf6"),
    ]

    css = "kpi-row searched" if place else "kpi-row"
    return pn.pane.HTML(
        f'<div class="{css}">' + "".join(cards) + "</div>",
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
        if (g._base_radius === undefined) { g._base_radius = g.radius.value / start_zoom; }
        g.radius = {value: g._base_radius * zoom, units: "screen"};
        continue;
    }
    const spec = g.size;
    const field = spec && spec.field;
    if (field) {
        // one size per dot (map: size depends on magnitude)
        const data = r.data_source.data;
        const key = "_base_" + field;
        if (data[key] === undefined) {
            data[key] = Float64Array.from(data[field], v => v / start_zoom);
        }
        const base = data[key];
        const sizes = new Float64Array(base.length);
        for (let i = 0; i < base.length; i++) { sizes[i] = base[i] * zoom; }
        data[field] = sizes;
        r.data_source.change.emit();
    } else {
        // the same size for every dot (scatter plot, box plot outliers)
        if (g._base_size === undefined) {
            const v = (typeof spec === "number") ? spec : (spec ? spec.value : null);
            g._base_size = (v == null) ? null : v / start_zoom;
        }
        if (g._base_size == null) { continue; }
        g.size = {value: g._base_size * zoom};
    }
}
"""


# Default map view: the whole world from 60°S to 78°N. The polar areas have
# almost no earthquakes and would only waste space. This view is set on
# every redraw, so "Clear" and "Reset filters" always come back to it.
DEFAULT_MAP_VIEW = dict(xlim=(-180, 180), ylim=(-60, 78))

# Size of the whole world in Web Mercator metres (the map's units)
WORLD_X = (-20037508.34, 20037508.34)
WORLD_Y = (-19971868.88, 19971868.88)   # about 85°S .. 85°N


def make_zoom_hook(axis="x", zoom_dimensions="both", max_zoom=40, world_map=False):
    """Return a HoloViews hook that makes the chart's dots grow on zoom.

    axis            -- which axis is watched to measure the zoom level
    zoom_dimensions -- "both", or "height" to zoom only up/down
                       (used for the box plot so category labels stay)
    max_zoom        -- how many times you can zoom in at most
    world_map       -- True for the map: zoom limits are the whole world, so
                       after a location search you can still zoom out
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
        if world_map:
            for r, (lo, hi) in ((fig.x_range, WORLD_X), (fig.y_range, WORLD_Y)):
                r.bounds = (lo, hi)
                r.min_interval = (hi - lo) / max_zoom
            full_span = WORLD_X[1] - WORLD_X[0]
        else:
            for r in (fig.x_range, fig.y_range):
                if isinstance(r, Range1d) and r.start is not None and r.end is not None:
                    lo, hi = sorted((r.start, r.end))
                    r.bounds = (lo, hi)
                    r.min_interval = (hi - lo) / max_zoom
            full_span = abs(rng.end - rng.start)

        # If the chart already starts zoomed in (after a search),
        # start with bigger dots too.
        start_zoom = min(4.0, max(1.0, (full_span / abs(rng.end - rng.start)) ** 0.45))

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

        if start_zoom > 1:
            for r in dots:
                if type(r.glyph).__name__ == "Circle":
                    r.glyph.radius = r.glyph.radius * start_zoom
                    continue
                spec = r.glyph.size
                field = (
                    spec if isinstance(spec, str)
                    else spec.get("field") if isinstance(spec, dict)
                    else getattr(spec, "field", None)
                )
                if field and field in r.data_source.data:
                    r.data_source.data[field] = (
                        np.asarray(r.data_source.data[field]) * start_zoom
                    )
                elif isinstance(spec, (int, float)):
                    r.glyph.size = spec * start_zoom

        rng.tags = [*rng.tags, "zoom-dots"]   # attach only once
        rng.js_on_change(
            "end",
            CustomJS(
                args=dict(
                    renderers=dots, full_span=full_span, start_zoom=start_zoom
                ),
                code=ZOOM_JS,
            ),
        )

    return hook


# ----------------------------
# Geographic map
# ----------------------------

# ----------------------------
# Location search helpers
# ----------------------------

def search_mask(data, search):
    """True for earthquakes whose place matches the searched name.

    Whole words only, so "India" does not match "Indiana".
    """
    pattern = r"\b" + re.escape(search.strip().lower()) + r"\b"
    return data["search_text"].str.contains(pattern, regex=True)


def search_extent(data):
    """Longitude / latitude box around the found earthquakes (with padding)."""
    lon = data["longitude"]
    lat = data["latitude"]

    # Places like Alaska or Fiji cross the 180° line. Then use the side
    # of the line where most of the earthquakes are.
    if lon.max() - lon.min() > 180:
        west = lon < 0
        keep = west if west.sum() >= (~west).sum() else ~west
        lon, lat = lon[keep], lat[keep]

    pad_x = max(2.0, (lon.max() - lon.min()) * 0.15)
    pad_y = max(2.0, (lat.max() - lat.min()) * 0.15)
    xlim = (max(-180, lon.min() - pad_x), min(180, lon.max() + pad_x))
    ylim = (max(-80, lat.min() - pad_y), min(84, lat.max() + pad_y))
    return xlim, ylim


def search_info(year, magnitude, depth, search):
    """One line under the search box that explains the result."""
    if not search.strip():
        return pn.pane.HTML(
            '<div class="search-info">Tip: type a name and pick a suggestion '
            "— the map zooms to that place.</div>",
            margin=(8, 10),
        )

    data = filter_data(year, magnitude, depth)
    found = data[search_mask(data, search)]
    name = html.escape(search.strip())

    if found.empty:
        if search_mask(df, search).any():
            # the place exists, the filters are hiding it
            return pn.pane.HTML(
                f'<div class="search-info none hidden"><span class="warn-dot">!</span>'
                f"<b>{name}</b> has no earthquakes with these filters</div>",
                margin=(8, 10),
            )
        return pn.pane.HTML(
            f'<div class="search-info none"><span class="warn-dot">!</span>'
            f"No results for <b>{name}</b></div>",
            margin=(8, 10),
        )

    top = found.loc[found["mag"].idxmax()]
    return pn.pane.HTML(
        f'<div class="search-info found"><b>{len(found):,}</b> earthquakes '
        f"found for <b>{name}</b> · strongest <b>M {top['mag']:.1f}</b> "
        f"({html.escape(str(top['place']))}, {top['time']:%d %b %Y})</div>",
        margin=(8, 10),
    )


def no_search_results(height, search):
    """Empty state for a search that found nothing (used by every chart)."""
    name = html.escape(search.strip())
    if search_mask(df, search).any():
        # the place exists, but the filters hide its earthquakes
        return empty_state(
            height,
            title=f"No earthquakes in <b>{name}</b> with these filters",
            message="This place has earthquakes in the data, but none "
                    "match the current year, magnitude or depth. "
                    "Reset the filters to see them.",
            actions=("reset", "clear_search"),
        )
    return empty_state(
        height,
        title=f"No results for “{name}”",
        message="Check the spelling, or try a country or region name "
                "such as <b>Japan</b>, <b>Chile</b> or <b>Alaska</b>. "
                "Only places named in the USGS data can be found.",
        actions=("clear_search",),
    )


@pn.cache(max_items=20)
def searched_data(year, magnitude, depth, search):
    """Filtered data, limited to the searched place when there is a search.

    Cached, so the map and the three analysis charts share one search.
    """
    data = filter_data(year, magnitude, depth)
    if search.strip() and not data.empty:
        data = data[search_mask(data, search)]
    return data


def place_title(search):
    """Small title on the analysis charts while a place is searched."""
    return f"Showing: {search.strip()}" if search.strip() else ""


def create_map(year, magnitude, depth, search=""):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return empty_state(520)

    # Location search: keep only the matching earthquakes and zoom to them
    zoom_to = dict(DEFAULT_MAP_VIEW)
    if search.strip():
        found = data[search_mask(data, search)]
        if found.empty:
            return no_search_results(520, search)
        data = found
        xlim, ylim = search_extent(data)
        zoom_to = dict(xlim=xlim, ylim=ylim)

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
        clim=(0, DEPTH_MAX),   # same colour = same depth, also after a search
        clabel="Depth (km)",
        hover_cols=["place", "time", "mag", "depth", "magnitude_category"],
        height=520,
        xaxis=None,
        yaxis=None,
        **zoom_to,
        **PLOT_OPTS,
    ).opts(
        hv.opts.Points(hooks=[make_zoom_hook("x", max_zoom=150, world_map=True)]),
    ).opts(
        data_aspect=None,
        aspect=None,
        framewise=True,   # recalculate the view on every update
    )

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

def create_scatter(year, magnitude, depth, search=""):

    if filter_data(year, magnitude, depth).empty:
        return empty_message(340)

    # Follows the location search of the map
    data = searched_data(year, magnitude, depth, search)
    if data.empty:
        return no_search_results(340, search)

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
        title=place_title(search),
        hooks=[make_zoom_hook("x")],   # dots grow when zooming in
    )

# ----------------------------
# Monthly heatmap
# ----------------------------

def create_heatmap(year, magnitude, depth, search=""):

    if filter_data(year, magnitude, depth).empty:
        return empty_message(340)

    # Follows the location search of the map
    data = searched_data(year, magnitude, depth, search)
    if data.empty:
        return no_search_results(340, search)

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

    # Short label inside each cell: 2,345 -> "2.3k", but 87 stays "87"
    monthly["label"] = monthly["count"].map(
        lambda c: f"{c / 1000:.1f}k" if c >= 1000 else str(c)
    )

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
        title=place_title(search),
    )

# ----------------------------
# Magnitude distribution
# ----------------------------

def create_boxplot(year, magnitude, depth, search=""):

    if filter_data(year, magnitude, depth).empty:
        return empty_message(340)

    # Follows the location search of the map
    data = searched_data(year, magnitude, depth, search)
    if data.empty:
        return no_search_results(340, search)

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
        title=place_title(search),
    )

# ----------------------------
# Link all widgets to plots
# ----------------------------

controls = {
    "year": state.param.year,
    "magnitude": state.param.magnitude,
    "depth": state.param.depth,
}

statistics = pn.bind(create_statistics, **controls, search=state.param.search)
earthquake_map = pn.bind(create_map, **controls, search=state.param.search)
search_result = pn.bind(search_info, **controls, search=state.param.search)
top_locations = pn.bind(create_top_locations, **controls)
scatter_plot = pn.bind(create_scatter, **controls, search=state.param.search)
heatmap = pn.bind(create_heatmap, **controls, search=state.param.search)
boxplot = pn.bind(create_boxplot, **controls, search=state.param.search)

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

.search-info { font-size: 13px; color: var(--muted); line-height: 1.4; }
.search-info.found { color: var(--text); }
.search-info.found b { color: #2563eb; }
.search-info.none {
    display: inline-flex; align-items: center; gap: 8px;
    color: #b91c1c; background: rgba(239, 68, 68, 0.10);
    border: 1px solid rgba(239, 68, 68, 0.35);
    padding: 5px 12px; border-radius: 999px;
}
.search-info.none.hidden {
    color: #b45309; background: rgba(245, 158, 11, 0.12);
    border-color: rgba(245, 158, 11, 0.45);
}
.search-info.none.hidden .warn-dot { background: #f59e0b; }
.warn-dot {
    display: inline-flex; align-items: center; justify-content: center;
    width: 16px; height: 16px; border-radius: 50%;
    background: #ef4444; color: white; font-size: 11px; font-weight: 700;
}

/* Empty state inside a chart card */
.empty-box {
    border: 1.5px dashed var(--border);
    border-radius: 10px;
    background: var(--page-bg);
}
.empty-state { text-align: center; padding: 0 24px 6px 24px; }
.empty-icon {
    display: inline-flex; align-items: center; justify-content: center;
    width: 76px; height: 76px; border-radius: 50%;
    color: #2563eb; background: rgba(37, 99, 235, 0.10);
    margin-bottom: 12px;
}
.empty-title { font-size: 17px; font-weight: 700; color: var(--text); margin-bottom: 6px; }
.empty-text {
    font-size: 13px; color: var(--muted); line-height: 1.5;
    max-width: 440px; margin: 0 auto;
}
.kpi-row.empty .kpi-value { color: var(--muted); }
.kpi-row.searched .kpi:first-child .kpi-note { color: #2563eb; font-weight: 600; }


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
         pn.Column(
             pn.Row(search_input, clear_search_button, search_result,
                    margin=(4, 0, 6, 0)),
             earthquake_map,
         )),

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
