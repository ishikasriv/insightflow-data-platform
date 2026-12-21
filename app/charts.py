"""Charts in the app's dark theme: orange gradient fills, quiet axes, transparent background.

Built with Altair (Streamlit's own chart library) so every chart looks the same, instead of the
default Streamlit chart look.
"""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

ORANGE = "#FF5F1F"
ORANGE_LIGHT = "#FF8A57"
TEXT_MUTED = "rgba(236, 232, 227, 0.55)"
GRID = "rgba(255, 255, 255, 0.06)"
PALETTE = ["#FF5F1F", "#8FA3B8", "#E9B872", "#6C7A89", "#FF8A57", "#B9C4CF", "#C2410C", "#D9D2C5"]
FONT = "Inter, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"


def _gradient(direction: str, top_opacity: float = 0.45) -> alt.Gradient:
    """Fades from the accent colour to transparent; `direction` is "up" (areas) or "right" (bars)."""
    stops = [alt.GradientStop(color="rgba(255, 95, 31, 0.0)", offset=0),
             alt.GradientStop(color=f"rgba(255, 95, 31, {top_opacity})", offset=1)]
    if direction == "up":
        return alt.Gradient(gradient="linear", stops=stops, x1=1, x2=1, y1=1, y2=0)
    return alt.Gradient(gradient="linear", stops=stops, x1=0, x2=1, y1=1, y2=1)


def _style(chart: alt.Chart, height: int) -> alt.Chart:
    return (chart.properties(height=height, background="transparent")
            .configure_view(strokeWidth=0)
            .configure_axis(labelColor=TEXT_MUTED, titleColor=TEXT_MUTED, labelFont=FONT, titleFont=FONT,
                            labelFontSize=11, titleFontSize=11, titleFontWeight=500, gridColor=GRID,
                            domainColor=GRID, tickColor=GRID, labelPadding=6)
            .configure_legend(labelColor=TEXT_MUTED, titleColor=TEXT_MUTED, labelFont=FONT, titleFont=FONT,
                              orient="top", direction="horizontal", symbolType="circle")
            .configure_axisX(grid=False, labelAngle=0))


def _numeric(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Postgres numerics arrive as Decimal, which Altair sends to the browser as text; charts need numbers."""
    return df.assign(**{column: pd.to_numeric(df[column]).astype(float)})


def trend(df: pd.DataFrame, x: str, y: str, height: int = 240, y_title: str | None = None,
          y_domain: tuple[float, float] | None = None) -> None:
    """A line over an orange gradient area, with points: for a value over time."""
    scale = alt.Scale(domain=list(y_domain)) if y_domain else alt.Scale(zero=False)
    base = alt.Chart(_numeric(df, y)).encode(
        x=alt.X(f"{x}:O", title=None, sort=None, axis=alt.Axis(labelOverlap="parity")),
        y=alt.Y(f"{y}:Q", title=y_title, scale=scale, stack=None),
        tooltip=[alt.Tooltip(f"{x}:O"), alt.Tooltip(f"{y}:Q", format=",.2f")],
    )
    area = base.mark_area(interpolate="monotone", line=False, color=_gradient("up", 0.40))
    line = base.mark_line(interpolate="monotone", color=ORANGE, strokeWidth=2.4)
    dots = base.mark_circle(size=46, color="#FFE1D2", stroke=ORANGE, strokeWidth=2, opacity=1)
    st.altair_chart(_style(area + line + dots, height), width="stretch", theme=None)


def bars(df: pd.DataFrame, category: str, value: str, height: int = 240) -> None:
    """Horizontal bars with an orange gradient, largest first: for a value by one dimension."""
    df = _numeric(df, value)
    chart = alt.Chart(df).mark_bar(cornerRadiusEnd=5, height={"band": 0.62}, color=_gradient("right", 0.95)).encode(
        y=alt.Y(f"{category}:N", title=None, sort="-x"),
        x=alt.X(f"{value}:Q", title=None),
        tooltip=[alt.Tooltip(f"{category}:N"), alt.Tooltip(f"{value}:Q", format=",.2f")],
    )
    edge = alt.Chart(df).mark_tick(color=ORANGE_LIGHT, thickness=2, size=14).encode(
        y=alt.Y(f"{category}:N", sort="-x"), x=alt.X(f"{value}:Q"))
    st.altair_chart(_style(chart + edge, height), width="stretch", theme=None)


def grouped(df: pd.DataFrame, x: str, value: str, colour: str, height: int = 240,
            y_title: str | None = None) -> None:
    """Bars side by side per `x`, one colour per `colour` value (the theme's categorical palette)."""
    df = _numeric(df, value)
    chart = alt.Chart(df).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3, opacity=0.9).encode(
        x=alt.X(f"{x}:O", title=None, axis=alt.Axis(labelOverlap="parity")),
        xOffset=alt.XOffset(f"{colour}:N"),
        y=alt.Y(f"{value}:Q", title=y_title),
        color=alt.Color(f"{colour}:N", scale=alt.Scale(range=PALETTE), title=None),
        tooltip=[alt.Tooltip(f"{x}:O"), alt.Tooltip(f"{colour}:N"), alt.Tooltip(f"{value}:Q", format=",.2f")],
    )
    st.altair_chart(_style(chart, height), width="stretch", theme=None)
