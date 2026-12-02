
import requests
import pandas as pd
from io import StringIO
from pathlib import Path

# USGS earthquake catalog
BASE_URL = (
    "https://earthquake.usgs.gov/"
    "fdsnws/event/1/query"
)

# Output directory
OUTPUT_FILE = Path("data/earthquakes.csv")

# Download one month at a time to avoid
# the USGS 20,000-record query limit.
all_data = []

for year in range(2020, 2026):
    for month in range(1, 13):

        start_date = f"{year}-{month:02d}-01"

        if month == 12:
            end_date = f"{year + 1}-01-01"
        else:
            end_date = f"{year}-{month + 1:02d}-01"

        params = {
            "format": "csv",
            "starttime": start_date,
            "endtime": end_date,
            "minmagnitude": 2.5,
            "orderby": "time"
        }

        print(f"Downloading: {year}-{month:02d}")

        response = requests.get(
            BASE_URL,
            params=params,
            timeout=60
        )

        response.raise_for_status()

        monthly_data = pd.read_csv(
            StringIO(response.text)
        )

        all_data.append(monthly_data)

# Combine all monthly records
df = pd.concat(
    all_data,
    ignore_index=True
)

# Remove duplicate events
df = df.drop_duplicates(subset="id")

# Save the dataset
df.to_csv(OUTPUT_FILE, index=False)

print("\nDownload completed!")
print("Total earthquake records:", len(df))
print("Saved to:", OUTPUT_FILE)
