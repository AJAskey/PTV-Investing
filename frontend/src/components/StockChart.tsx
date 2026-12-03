"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  BarSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type Time,
} from "lightweight-charts";
import type { ChartResponse } from "@/types/chart";

export type RangeKey = "90D" | "6M" | "1Y" | "ALL";

export interface OverlayToggles {
  ema21: boolean;
  sma50: boolean;
  sma150: boolean;
  volMa65: boolean;
  priceLabels: boolean;
}

interface StockChartProps {
  data: ChartResponse;
  toggles: OverlayToggles;
  range: RangeKey;
}

interface HoverReadout {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  volMa65?: number;
  ema21?: number;
  sma50?: number;
  sma150?: number;
}

const UP_COLOR = "#1f7a3d"; // Crisp StockCharts-style green
const DOWN_COLOR = "#e06010"; // Crisp StockCharts-style orange

export default function StockChart({ data, toggles, range }: StockChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);

  const volSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const volMaSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const priceSeriesRef = useRef<ISeriesApi<"Bar"> | null>(null);
  const ema21SeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const sma50SeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const sma150SeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);

  const [hover, setHover] = useState<HoverReadout | null>(null);

  // Fast date lookups for hover legend
  const lookups = useMemo(() => {
    const candleMap = new Map(data.candles.map((c) => [c.time, c]));
    const ema21Map = new Map(data.indicators.ema21.map((p) => [p.time, p.value]));
    const sma50Map = new Map(data.indicators.sma50.map((p) => [p.time, p.value]));
    const sma150Map = new Map(data.indicators.sma150.map((p) => [p.time, p.value]));
    const volMa65Map = new Map(data.indicators.vol_ma65.map((p) => [p.time, p.value]));
    return { candleMap, ema21Map, sma50Map, sma150Map, volMa65Map };
  }, [data]);

  const latestReadout = useMemo<HoverReadout | null>(() => {
    const last = data.candles[data.candles.length - 1];
    if (!last) return null;
    return {
      time: last.time,
      open: last.open,
      high: last.high,
      low: last.low,
      close: last.close,
      volume: last.volume,
      volMa65: lookups.volMa65Map.get(last.time),
      ema21: lookups.ema21Map.get(last.time),
      sma50: lookups.sma50Map.get(last.time),
      sma150: lookups.sma150Map.get(last.time),
    };
  }, [data, lookups]);

  // 1. Initialize multi-pane Lightweight Chart once
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const chart = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "#f6f5f0" },
        textColor: "#222222",
        fontFamily: "'Segoe UI', Arial, sans-serif",
        fontSize: 11,
        panes: {
          separatorColor: "#8c8c8c",
          separatorHoverColor: "#475569",
          enableResize: true,
        },
      },
      grid: {
        vertLines: { color: "#e2e0d8" },
        horzLines: { color: "#e2e0d8" },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: "#64748b", width: 1, style: LineStyle.Dashed },
        horzLine: { color: "#64748b", width: 1, style: LineStyle.Dashed },
      },
      rightPriceScale: {
        borderColor: "#8c8c8c",
        scaleMargins: { top: 0.08, bottom: 0.08 },
      },
      timeScale: {
        borderColor: "#8c8c8c",
        timeVisible: false,
        rightOffset: 4,
        barSpacing: 8,
      },
    });

    // Pane 0 (TOP): Volume + 65-day Volume MA
    const volSeries = chart.addSeries(
      HistogramSeries,
      {
        priceFormat: { type: "volume" },
        priceLineVisible: false,
        lastValueVisible: true,
      },
      0
    );

    const volMaSeries = chart.addSeries(
      LineSeries,
      {
        color: "#1d4ed8",
        lineWidth: 1,
        priceFormat: { type: "volume" },
        priceLineVisible: false,
        lastValueVisible: false,
      },
      0
    );

    // Pane 1 (MAIN / BOTTOM): OHLC Price Bars + Hardcoded Moving Averages
    const priceSeries = chart.addSeries(
      BarSeries,
      {
        upColor: UP_COLOR,
        downColor: DOWN_COLOR,
        openVisible: true,
        thinBars: false,
      },
      1
    );

    const ema21Series = chart.addSeries(
      LineSeries,
      {
        color: "#111827",
        lineWidth: 2,
        lineStyle: LineStyle.Dotted,
        priceLineVisible: false,
        lastValueVisible: true,
      },
      1
    );

    const sma50Series = chart.addSeries(
      LineSeries,
      {
        color: "#2563eb",
        lineWidth: 2,
        lineStyle: LineStyle.Solid,
        priceLineVisible: false,
        lastValueVisible: true,
      },
      1
    );

    const sma150Series = chart.addSeries(
      LineSeries,
      {
        color: "#ea580c",
        lineWidth: 2,
        lineStyle: LineStyle.Solid,
        priceLineVisible: false,
        lastValueVisible: true,
      },
      1
    );

    // Proportions matching StockCharts reference: ~23% Volume on top, ~77% Price below
    const panes = chart.panes();
    if (panes.length >= 2) {
      panes[0].setStretchFactor(0.24);
      panes[1].setStretchFactor(0.76);
    }

    const markersPlugin = createSeriesMarkers(priceSeries, []);

    chartRef.current = chart;
    volSeriesRef.current = volSeries;
    volMaSeriesRef.current = volMaSeries;
    priceSeriesRef.current = priceSeries;
    ema21SeriesRef.current = ema21Series;
    sma50SeriesRef.current = sma50Series;
    sma150SeriesRef.current = sma150Series;
    markersRef.current = markersPlugin;

    return () => {
      chart.remove();
      chartRef.current = null;
    };
  }, []);

  // 2. Bind crosshair hover listener
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;

    const handler = (param: { time?: Time }) => {
      if (!param.time || typeof param.time !== "string") {
        setHover(null);
        return;
      }
      const c = lookups.candleMap.get(param.time);
      if (!c) {
        setHover(null);
        return;
      }
      setHover({
        time: c.time,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
        volume: c.volume,
        volMa65: lookups.volMa65Map.get(c.time),
        ema21: lookups.ema21Map.get(c.time),
        sma50: lookups.sma50Map.get(c.time),
        sma150: lookups.sma150Map.get(c.time),
      });
    };

    chart.subscribeCrosshairMove(handler);
    return () => {
      chart.unsubscribeCrosshairMove(handler);
    };
  }, [lookups]);

  // 3. Load symbol data into series
  useEffect(() => {
    if (!priceSeriesRef.current || !volSeriesRef.current) return;

    priceSeriesRef.current.setData(
      data.candles.map((c) => ({
        time: c.time,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }))
    );

    volSeriesRef.current.setData(
      data.candles.map((c, idx) => {
        const prevClose = idx > 0 ? data.candles[idx - 1].close : c.open;
        const isUp = c.close >= prevClose;
        return {
          time: c.time,
          value: c.volume,
          color: isUp ? UP_COLOR : DOWN_COLOR,
        };
      })
    );

    volMaSeriesRef.current?.setData(data.indicators.vol_ma65);
    ema21SeriesRef.current?.setData(data.indicators.ema21);
    sma50SeriesRef.current?.setData(data.indicators.sma50);
    sma150SeriesRef.current?.setData(data.indicators.sma150);

    setHover(null);
  }, [data]);

  // 4. Apply visibility toggles cleanly without re-creating chart
  useEffect(() => {
    ema21SeriesRef.current?.applyOptions({ visible: toggles.ema21 });
    sma50SeriesRef.current?.applyOptions({ visible: toggles.sma50 });
    sma150SeriesRef.current?.applyOptions({ visible: toggles.sma150 });
    volMaSeriesRef.current?.applyOptions({ visible: toggles.volMa65 });

    if (markersRef.current) {
      if (toggles.priceLabels) {
        const markers: SeriesMarker<Time>[] = data.indicators.swing_labels.map((s) => ({
          time: s.time,
          position: s.kind === "high" ? "aboveBar" : "belowBar",
          color: s.kind === "high" ? "#1e293b" : "#475569",
          shape: s.kind === "high" ? "arrowDown" : "arrowUp",
          text: s.price.toFixed(2),
          size: 0.6,
        }));
        markersRef.current.setMarkers(markers);
      } else {
        markersRef.current.setMarkers([]);
      }
    }
  }, [toggles, data]);

  // 5. Apply visible range (default: last 90 trading days)
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || data.candles.length === 0) return;

    const total = data.candles.length;
    if (range === "ALL") {
      chart.timeScale().fitContent();
      return;
    }

    const barsByRange: Record<Exclude<RangeKey, "ALL">, number> = {
      "90D": 90,
      "6M": 126,
      "1Y": 252,
    };
    const count = barsByRange[range];
    const fromIdx = Math.max(0, total - count);
    chart.timeScale().setVisibleLogicalRange({
      from: fromIdx,
      to: total + 2,
    });
  }, [data, range]);

  const active = hover ?? latestReadout;

  return (
    <div className="chart-shell">
      {/* Top-Left Legend for Volume Pane (Pane 0) */}
      {active && (
        <div className="pane-legend pane-legend-vol">
          <span className="legend-item" style={{ color: UP_COLOR, fontWeight: 700 }}>
            Volume {active.volume.toLocaleString()}
          </span>
          {toggles.volMa65 && active.volMa65 !== undefined && (
            <span className="legend-item" style={{ color: "#1d4ed8", fontWeight: 600 }}>
              MA(65) {Math.round(active.volMa65).toLocaleString()}
            </span>
          )}
        </div>
      )}

      {/* Top-Left Legend for Price Pane (Pane 1) */}
      {active && (
        <div className="pane-legend pane-legend-price">
          <span className="legend-item" style={{ fontWeight: 700, color: "#0f172a" }}>
            {data.summary.symbol} (Daily) {active.close.toFixed(2)}
          </span>
          <span className="legend-item" style={{ color: "#475569" }}>
            O {active.open.toFixed(2)} H {active.high.toFixed(2)} L {active.low.toFixed(2)} C {active.close.toFixed(2)}
          </span>
          {toggles.ema21 && active.ema21 !== undefined && (
            <span className="legend-item" style={{ color: "#111827", fontWeight: 600 }}>
              &bull; EMA(21) {active.ema21.toFixed(2)}
            </span>
          )}
          {toggles.sma50 && active.sma50 !== undefined && (
            <span className="legend-item" style={{ color: "#2563eb", fontWeight: 600 }}>
              &mdash; MA(50) {active.sma50.toFixed(2)}
            </span>
          )}
          {toggles.sma150 && active.sma150 !== undefined && (
            <span className="legend-item" style={{ color: "#ea580c", fontWeight: 600 }}>
              &mdash; MA(150) {active.sma150.toFixed(2)}
            </span>
          )}
        </div>
      )}

      <div ref={containerRef} className="chart-canvas-host" />
    </div>
  );
}
