
import pandas as pd
import hvplot.pandas


def create_earthquake_map(df):

    return df.hvplot.points(
        x="longitude",
        y="latitude",
        geo=True,
        tiles="OSM",
        color="depth",
        size="mag",
        cmap="Turbo",
        hover_cols=[
            "place",
            "time",
            "mag",
            "depth"
        ],
        width=850,
        height=450,
        title="Global Earthquake Distribution"
    )


def create_scatter_plot(df):

    return df.hvplot.scatter(
        x="depth",
        y="mag",
        color="depth_category",
        cmap="Category10",
        hover_cols=["place", "time"],
        width=650,
        height=400,
        title="Earthquake Magnitude vs Depth"
    )


def create_monthly_heatmap(df):

    monthly = (
        df.groupby(["year", "month"])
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


def create_magnitude_boxplot(df):

    return df.hvplot.box(
        y="mag",
        by="depth_category",
        height=400,
        width=650,
        title="Magnitude Distribution by Depth"
    )


def create_top_locations(data):
    locations = (
        data.groupby("place")
        .size()
        .reset_index(name="count")
        .nlargest(10, "count")
    )

    return locations.hvplot.bar(
        x="place",
        y="count",
        rot=45,
        height=400,
        title="Top 10 Earthquake Locations",
        xlabel="Earthquake Location",
        ylabel="Number of Earthquakes"
    )


