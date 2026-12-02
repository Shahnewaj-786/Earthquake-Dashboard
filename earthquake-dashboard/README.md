
# Global Earthquake Explorer

## Project Description

An interactive data visualization dashboard
for exploring global earthquake activity
between 2020 and 2025.

## Dataset Source

United States Geological Survey (USGS)

https://earthquake.usgs.gov/

## Technologies

- Python
- Pandas
- NumPy
- Panel
- HoloViews
- hvPlot
- GeoViews
- Datashader

## Main Features

- Interactive earthquake map
- Magnitude and depth filters
- Year selection
- Monthly activity heatmap
- Magnitude vs depth scatter plot
- Earthquake statistics

## Installation

pip install -r requirements.txt

## Run the Dashboard

panel serve dashboard/app.py --show

## Analytical Questions

1. Where do earthquakes occur most frequently?
2. Which regions experience stronger earthquakes?
3. Is there a relationship between magnitude and depth?
4. How does seismic activity change over time?
5. Which months have the highest earthquake activity?





# How to Run This project on local machine

## Python Virtual Environment Setup

Create a Python virtual environment to keep all dependencies for this project isolated from other Python projects on your machine.

### 1. Create the Virtual Environment
In your project folder in Terminal, run:

```bash
python3 -m venv .venv
```

### 2. Activate it:

```bash
source .venv/bin/activate
```


### It will show somethig like this

```Text
(.venv) Mac:earthquake-dashboard
```

### Whenever you work on this project in a new Terminal session, activate it again using:

```text
cd ~/Desktop/earthquake-dashboard
source .venv/bin/activate
```

## Install the Python libraries

### Install all required packages

Make sure your virtual environment is activated. You should see (.venv) in Terminal.

run:

```bash
python -m pip install --upgrade pip
```

Then install the packages:

```bash
python -m pip install pandas numpy requests
```


```bash
ppython -m pip install "panel[recommended]"
```


```bash
python -m pip install holoviews hvplot geoviews datashader
```


```bash
python -m pip install jupyterlab matplotlib seaborn
```


These packages provide everything we need for the first version of the project. Panel supports interactive widgets and dashboard layouts, and can serve your Python app in a browser.


Installation might take a few minutes.

### Check that the libraries work
In Terminal, enter:
```bash
python -c "import pandas, numpy, panel, holoviews, hvplot, geoviews; print('All libraries installed successfully!')"
```
Expected output:


```text
All libraries installed successfully!
```

If you see this message, your environment is ready.