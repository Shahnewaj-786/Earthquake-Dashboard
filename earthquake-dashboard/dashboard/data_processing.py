
import pandas as pd
import numpy as np

def prepare_data(file_path="data/earthquakes.csv"):

    df = pd.read_csv(file_path)

    # Convert time
    df["time"] = pd.to_datetime(
        df["time"],
        errors="coerce",
        utc=True
    )

    # Convert numerical variables
    numerical_columns = [
        "latitude",
        "longitude",
        "mag",
        "depth"
    ]

    for col in numerical_columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    # Remove records missing essential information
    df = df.dropna(
        subset=[
            "time",
            "latitude",
            "longitude",
            "mag",
            "depth"
        ]
    )

    # Validate geographical coordinates
    df = df[
        df["latitude"].between(-90, 90) &
        df["longitude"].between(-180, 180)
    ]

    # Remove negative depths
    df = df[df["depth"] >= 0]

    # Remove duplicate earthquake events
    df = df.drop_duplicates(subset="id")

    # Create date variables
    df["year"] = df["time"].dt.year
    df["month"] = df["time"].dt.month
    df["day"] = df["time"].dt.day
    df["hour"] = df["time"].dt.hour

    # Magnitude categories
    df["magnitude_category"] = pd.cut(
        df["mag"],
        bins=[
            -np.inf,
            3,
            4,
            5,
            6,
            np.inf
        ],
        labels=[
            "Minor",
            "Light",
            "Moderate",
            "Strong",
            "Major"
        ]
    )

    # Depth categories
    df["depth_category"] = pd.cut(
        df["depth"],
        bins=[
            -np.inf,
            70,
            300,
            np.inf
        ],
        labels=[
            "Shallow",
            "Intermediate",
            "Deep"
        ]
    )

    return df


if __name__ == "__main__":

    df = prepare_data()

    print("Data preparation completed!")
    print("Clean records:", len(df))

    df.to_csv(
        "data/earthquakes_cleaned.csv",
        index=False
    )
