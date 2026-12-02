
import pandas as pd
import panel as pn
import hvplot.pandas

from pathlib import Path

pn.extension()

# Load prepared dataset
ROOT = Path(__file__).resolve().parents[1]

df = pd.read_csv(
    ROOT / "data" / "earthquakes_cleaned.csv"
)

df["time"] = pd.to_datetime(
    df["time"],
    utc=True
)

# ----------------------------
# Dashboard filters
# ----------------------------

year_filter = pn.widgets.Select(
    name="Year",
    options=["All"] + sorted(
        df["year"].dropna().unique().tolist()
    ),
    value="All"
)

magnitude_filter = pn.widgets.RangeSlider(
    name="Magnitude",
    start=float(df["mag"].min()),
    end=float(df["mag"].max()),
    value=(
        float(df["mag"].min()),
        float(df["mag"].max())
    ),
    step=0.1
)

depth_filter = pn.widgets.RangeSlider(
    name="Depth (km)",
    start=0,
    end=max(100, float(df["depth"].quantile(0.99))),
    value=(
        0,
        max(100, float(df["depth"].quantile(0.99)))
    ),
    step=5
)

# ----------------------------
# Filter function
# ----------------------------

def filter_data(year, magnitude, depth):

    filtered = df[
        df["mag"].between(
            magnitude[0],
            magnitude[1]
        ) &
        df["depth"].between(
            depth[0],
            depth[1]
        )
    ]

    if year != "All":
        filtered = filtered[
            filtered["year"] == year
        ]

    return filtered


# ----------------------------
# KPI statistics
# ----------------------------

def create_statistics(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return pn.pane.Markdown(
            "### No earthquakes match these filters."
        )

    return pn.pane.Markdown(
        f"""
        ### Dashboard Statistics

        | Metric | Value |
        |---|---:|
        | Total earthquakes | {len(data):,} |
        | Average magnitude | {data['mag'].mean():.2f} |
        | Maximum magnitude | {data['mag'].max():.2f} |
        | Average depth | {data['depth'].mean():.2f} km |
        """
    )


# ----------------------------
# Geographic map
# ----------------------------

def create_map(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return pn.pane.Markdown("No matching events.")

    return data.hvplot.points(
        x="longitude",
        y="latitude",
        geo=True,
        tiles="OSM",
        color="depth",
        size="mag",
        cmap="Turbo",
        hover_cols=["place", "time", "mag"],
        width=850,
        height=450,
        title="Global Earthquake Distribution"
    )


# ----------------------------
# Scatter plot
# ----------------------------

def create_scatter(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return pn.pane.Markdown("No matching events.")

    return data.hvplot.scatter(
        x="depth",
        y="mag",
        color="depth_category",
        hover_cols=["place", "time"],
        width=650,
        height=400,
        title="Magnitude vs Depth"
    )


# ----------------------------
# Monthly heatmap
# ----------------------------

def create_heatmap(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return pn.pane.Markdown("No matching events.")

    monthly = (
        data.groupby(["year", "month"])
        .size()
        .reset_index(name="count")
    )

    return monthly.hvplot.heatmap(
        x="month",
        y="year",
        C="count",
        cmap="Viridis",
        colorbar=True,
        width=650,
        height=350,
        title="Monthly Earthquake Activity"
    )


# ----------------------------
# Magnitude distribution
# ----------------------------

def create_boxplot(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return pn.pane.Markdown("No matching events.")

    return data.hvplot.box(
        y="mag",
        by="depth_category",
        width=650,
        height=400,
        title="Magnitude Distribution by Depth"
    )


# ----------------------------
# NEW: Top 10 earthquake locations
# ----------------------------

def create_top_locations(year, magnitude, depth):

    data = filter_data(year, magnitude, depth)

    if data.empty:
        return pn.pane.Markdown("No matching events.")

    locations = (
        data.groupby("place")
        .size()
        .reset_index(name="count")
        .nlargest(10, "count")
        .sort_values("count", ascending=True)
    )

    return locations.hvplot.bar(
        x="place",
        y="count",
        rot=45,
        height=400,
        width=850,
        title="Top 10 Earthquake Locations",
        xlabel="Earthquake Location",
        ylabel="Number of Earthquakes"
    )


# ----------------------------
# Link all widgets to plots
# ----------------------------

controls = {
    "year": year_filter,
    "magnitude": magnitude_filter,
    "depth": depth_filter
}

statistics = pn.bind(create_statistics, **controls)

earthquake_map = pn.bind(create_map, **controls)

scatter_plot = pn.bind(create_scatter, **controls)

heatmap = pn.bind(create_heatmap, **controls)

boxplot = pn.bind(create_boxplot, **controls)

top_locations = pn.bind(create_top_locations, **controls)


# ----------------------------
# Dashboard layout
# ----------------------------

template = pn.template.FastListTemplate(
    title="Global Earthquake Explorer",

    sidebar=[
        "## Dashboard Filters",
        year_filter,
        magnitude_filter,
        depth_filter
    ],

    main=[
        statistics,

        "## Global Earthquake Map",
        earthquake_map,

        pn.Row(
            pn.Column(
                "## Magnitude vs Depth",
                scatter_plot
            ),

            pn.Column(
                "## Monthly Activity",
                heatmap
            )
        ),

        "## Magnitude Distribution",
        boxplot,

        "## Top 10 Earthquake Locations",
        top_locations
    ],

    accent_base_color="#2563eb",
    header_background="#172554"
)

template.servable()
