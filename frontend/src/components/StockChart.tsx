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
import type {
  ChartResponse,
  HorizontalLine,
  OctaveBoxConfig,
  OverlayToggles,
  RangeKey,
  SwingChartData,
  WaveLabel,
  WaveLabelCode,
} from "@/types/chart";
import { OctaveBoxPrimitive, findNearestBarIndex } from "./OctaveBoxPrimitive";
import { WaveLabelsPrimitive } from "./WaveLabelsPrimitive";
import { GannSwingPrimitive } from "./GannSwingPrimitive";
import { HorizontalLinesPrimitive } from "./HorizontalLinesPrimitive";
import { computeZigZag } from "@/lib/zigzag";

export type { OverlayToggles, RangeKey };

interface StockChartProps {
  data: ChartResponse;
  swingChart: SwingChartData | null;
  toggles: OverlayToggles;
  zigzagPct: number;
  range: RangeKey;
  octaveBox: OctaveBoxConfig | null;
  drawMode: boolean;
  onBoxCreated: (box: OctaveBoxConfig) => void;
  onCancelDraw: () => void;
  waveLabels: WaveLabel[];
  placingWaveLabel: WaveLabelCode | null;
  onWaveLabelPlaced: (label: WaveLabel) => void;
  onCancelWaveLabel: () => void;
  notes: string;
  onNotesChange: (value: string) => void;
  hlines: HorizontalLine[];
}

interface DragRect {
  startX: number;
  startY: number;
  currentX: number;
  currentY: number;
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

export default function StockChart({
  data,
  swingChart,
  toggles,
  zigzagPct,
  range,
  octaveBox,
  drawMode,
  onBoxCreated,
  onCancelDraw,
  waveLabels,
  placingWaveLabel,
  onWaveLabelPlaced,
  onCancelWaveLabel,
  notes,
  onNotesChange,
  hlines,
}: StockChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);

  const volSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const volMaSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const priceSeriesRef = useRef<ISeriesApi<"Bar"> | null>(null);
  const ema21SeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const sma50SeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const sma150SeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const zigzagSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const octavePrimitiveRef = useRef<OctaveBoxPrimitive | null>(null);
  const waveLabelsPrimitiveRef = useRef<WaveLabelsPrimitive | null>(null);
  const gannSwingPrimitiveRef = useRef<GannSwingPrimitive | null>(null);
  const hlinesPrimitiveRef = useRef<HorizontalLinesPrimitive | null>(null);

  const [hover, setHover] = useState<HoverReadout | null>(null);
  const [dragRect, setDragRect] = useState<DragRect | null>(null);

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

    const zigzagSeries = chart.addSeries(
      LineSeries,
      {
        color: "#16a34a",
        lineWidth: 3,
        lineStyle: LineStyle.Solid,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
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
    const octavePrimitive = new OctaveBoxPrimitive();
    const waveLabelsPrimitive = new WaveLabelsPrimitive();
    const gannSwingPrimitive = new GannSwingPrimitive();
    const hlinesPrimitive = new HorizontalLinesPrimitive();
    priceSeries.attachPrimitive(octavePrimitive);
    priceSeries.attachPrimitive(waveLabelsPrimitive);
    priceSeries.attachPrimitive(gannSwingPrimitive);
    priceSeries.attachPrimitive(hlinesPrimitive);

    chartRef.current = chart;
    volSeriesRef.current = volSeries;
    volMaSeriesRef.current = volMaSeries;
    priceSeriesRef.current = priceSeries;
    ema21SeriesRef.current = ema21Series;
    sma50SeriesRef.current = sma50Series;
    sma150SeriesRef.current = sma150Series;
    zigzagSeriesRef.current = zigzagSeries;
    markersRef.current = markersPlugin;
    octavePrimitiveRef.current = octavePrimitive;
    waveLabelsPrimitiveRef.current = waveLabelsPrimitive;
    gannSwingPrimitiveRef.current = gannSwingPrimitive;
    hlinesPrimitiveRef.current = hlinesPrimitive;

    return () => {
      priceSeries.detachPrimitive(octavePrimitive);
      priceSeries.detachPrimitive(waveLabelsPrimitive);
      priceSeries.detachPrimitive(gannSwingPrimitive);
      priceSeries.detachPrimitive(hlinesPrimitive);
      chart.remove();
      chartRef.current = null;
      octavePrimitiveRef.current = null;
      waveLabelsPrimitiveRef.current = null;
      gannSwingPrimitiveRef.current = null;
      hlinesPrimitiveRef.current = null;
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
    zigzagSeriesRef.current?.applyOptions({ visible: toggles.zigzag });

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

  // 4b. Compute & update ZigZag overlay whenever candles or threshold % change
  useEffect(() => {
    if (!zigzagSeriesRef.current) return;
    const pts = computeZigZag(data.candles, zigzagPct);
    zigzagSeriesRef.current.setData(pts.map((p) => ({ time: p.time, value: p.value })));
  }, [data.candles, zigzagPct]);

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
      to: total + 4,
    });
  }, [data, range]);

  // 6. Sync Octave Box primitive & ensure right-side future space is reachable
  useEffect(() => {
    const chart = chartRef.current;
    octavePrimitiveRef.current?.setData(data.candles, octaveBox);
    if (!chart || data.candles.length === 0) return;

    if (!octaveBox) {
      chart.timeScale().applyOptions({ rightOffset: 4 });
      return;
    }

    const idxA = findNearestBarIndex(data.candles, octaveBox.start_date);
    const idxB = findNearestBarIndex(data.candles, octaveBox.end_date);
    if (idxA === -1 || idxB === -1) return;

    const leftIdx = Math.min(idxA, idxB);
    const rightIdx = Math.max(idxA, idxB);
    const span = rightIdx - leftIdx;
    const futureEndIdx = octaveBox.duplicate_right ? rightIdx + span : rightIdx;
    const extraPastLast = Math.max(4, futureEndIdx - (data.candles.length - 1) + 8);

    chart.timeScale().applyOptions({ rightOffset: extraPastLast });

    const vis = chart.timeScale().getVisibleLogicalRange();
    if (vis && (futureEndIdx + 4 > vis.to || leftIdx - 3 < vis.from)) {
      chart.timeScale().setVisibleLogicalRange({
        from: Math.min(vis.from, Math.max(0, leftIdx - 4)),
        to: Math.max(vis.to, futureEndIdx + 6),
      });
    }
  }, [data, octaveBox]);

  // 6b. Sync Elliott Wave labels primitive
  useEffect(() => {
    waveLabelsPrimitiveRef.current?.setData(data.candles, waveLabels);
  }, [data.candles, waveLabels]);

  // 6b2. Sync Gann 3-Bar Swing primitive
  useEffect(() => {
    gannSwingPrimitiveRef.current?.setData(
      data.candles,
      swingChart,
      toggles.gannSwing
    );
  }, [data.candles, swingChart, toggles.gannSwing]);

  // 6b3. Sync manual JSON Horizontal Lines primitive
  useEffect(() => {
    hlinesPrimitiveRef.current?.setData(hlines);
  }, [data.candles, hlines]);

  // 6c. Click-to-place Elliott Wave label on Pane 1 (Price Pane)
  useEffect(() => {
    const chart = chartRef.current;
    const priceSeries = priceSeriesRef.current;
    if (!chart || !priceSeries || !placingWaveLabel) return;

    const onClick = (param: {
      point?: { x: number; y: number };
      paneIndex?: number;
      logical?: number;
      time?: Time;
    }) => {
      if (!param.point || data.candles.length === 0) return;
      // Only place on the Price pane (Pane 1)
      if (param.paneIndex !== undefined && param.paneIndex !== 1) return;

      const price = priceSeries.coordinateToPrice(param.point.y);
      if (price === null || !Number.isFinite(price)) return;

      let dateStr: string | null = null;
      if (typeof param.time === "string") {
        dateStr = param.time;
      } else if (typeof param.logical === "number") {
        const idx = Math.max(
          0,
          Math.min(data.candles.length - 1, Math.round(param.logical))
        );
        dateStr = data.candles[idx]?.time ?? null;
      }
      if (!dateStr) return;

      onWaveLabelPlaced({
        label: placingWaveLabel,
        date: dateStr,
        price: Number(price.toFixed(2)),
      });
    };

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onCancelWaveLabel();
      }
    };

    chart.subscribeClick(onClick);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      chart.unsubscribeClick(onClick);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [data.candles, placingWaveLabel, onWaveLabelPlaced, onCancelWaveLabel]);

  // 7. Escape cancels Draw Box mode
  useEffect(() => {
    if (!drawMode) {
      setDragRect(null);
      return;
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setDragRect(null);
        onCancelDraw();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawMode, onCancelDraw]);

  const handleDrawMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!drawMode || e.button !== 0) return;
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) return;
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    setDragRect({ startX: x, startY: y, currentX: x, currentY: y });
  };

  const handleDrawMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!drawMode || !dragRect) return;
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) return;
    setDragRect((prev) =>
      prev
        ? { ...prev, currentX: e.clientX - rect.left, currentY: e.clientY - rect.top }
        : null
    );
  };

  const handleDrawMouseUp = () => {
    if (!drawMode || !dragRect) return;
    const chart = chartRef.current;
    const finished = dragRect;
    setDragRect(null);

    if (!chart || data.candles.length < 2) {
      onCancelDraw();
      return;
    }

    const dragWidth = Math.abs(finished.currentX - finished.startX);
    if (dragWidth < 8) {
      return;
    }

    const timeScale = chart.timeScale();
    const xMin = Math.min(finished.startX, finished.currentX);
    const xMax = Math.max(finished.startX, finished.currentX);

    const rawA = timeScale.coordinateToLogical(xMin);
    const rawB = timeScale.coordinateToLogical(xMax);
    if (rawA === null || rawB === null) {
      onCancelDraw();
      return;
    }

    const lastIdx = data.candles.length - 1;
    const minIdx = Math.max(0, Math.min(lastIdx, Math.round(Math.min(rawA, rawB))));
    const maxIdx = Math.max(0, Math.min(lastIdx, Math.round(Math.max(rawA, rawB))));
    if (maxIdx <= minIdx) {
      onCancelDraw();
      return;
    }

    // Snap to the true lowest low and highest high inside the drawn rectangle
    let lowIdx = minIdx;
    let highIdx = minIdx;
    let lowPrice = data.candles[minIdx].low;
    let highPrice = data.candles[minIdx].high;

    for (let i = minIdx; i <= maxIdx; i++) {
      const c = data.candles[i];
      if (c.low < lowPrice) {
        lowPrice = c.low;
        lowIdx = i;
      }
      if (c.high > highPrice) {
        highPrice = c.high;
        highIdx = i;
      }
    }

    const startIdx = lowIdx === highIdx ? minIdx : Math.min(lowIdx, highIdx);
    const endIdx = lowIdx === highIdx ? maxIdx : Math.max(lowIdx, highIdx);

    onBoxCreated({
      start_date: data.candles[startIdx].time,
      end_date: data.candles[endIdx].time,
      low_price: Number(lowPrice.toFixed(2)),
      high_price: Number(highPrice.toFixed(2)),
      divisions: octaveBox?.divisions ?? 8,
      duplicate_right: octaveBox?.duplicate_right ?? true,
      show_diagonals: octaveBox?.show_diagonals ?? true,
      grid_color: octaveBox?.grid_color ?? "#000000",
      grid_width: octaveBox?.grid_width ?? 1,
      diagonal_color: octaveBox?.diagonal_color ?? "#9ca3af",
      diagonal_width: octaveBox?.diagonal_width ?? 1,
    });
  };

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
          {toggles.zigzag && (
            <span className="legend-item" style={{ color: "#16a34a", fontWeight: 700 }}>
              &mdash; ZigZag({zigzagPct}%)
            </span>
          )}
        </div>
      )}

      {/* Chart Notes Box in upper-right of Volume Pane (above Future Movement) */}
      <div
        className={`chart-notes-box ${notes.trim() ? "has-notes" : ""}`}
        onMouseDown={(e) => e.stopPropagation()}
        onWheel={(e) => e.stopPropagation()}
      >
        <textarea
          className="chart-notes-textarea"
          value={notes}
          onChange={(e) => onNotesChange(e.target.value)}
          placeholder="Add chart notes..."
          aria-label="Chart notes"
          spellCheck={true}
        />
        {notes.length > 0 && (
          <button
            type="button"
            className="chart-notes-clear"
            onClick={() => onNotesChange("")}
            title="Clear chart notes"
            aria-label="Clear chart notes"
          >
            &times;
          </button>
        )}
      </div>

      <div
        ref={containerRef}
        className={`chart-canvas-host ${placingWaveLabel ? "placing-wave" : ""}`}
      />

      {placingWaveLabel && !drawMode && (
        <div className="draw-banner">
          Click on the price chart to place &ldquo;{placingWaveLabel}&rdquo; &bull; Esc to cancel
        </div>
      )}

      {/* Interactive Draw-Box Overlay */}
      {drawMode && (
        <div
          className="draw-overlay"
          onMouseDown={handleDrawMouseDown}
          onMouseMove={handleDrawMouseMove}
          onMouseUp={handleDrawMouseUp}
        >
          <div className="draw-banner">
            Click and drag a rectangle around a swing range (snaps to lowest low &amp; highest high) &bull; Esc to cancel
          </div>
          {dragRect && (
            <div
              className="draw-preview-rect"
              style={{
                left: Math.min(dragRect.startX, dragRect.currentX),
                top: Math.min(dragRect.startY, dragRect.currentY),
                width: Math.abs(dragRect.currentX - dragRect.startX),
                height: Math.abs(dragRect.currentY - dragRect.startY),
              }}
            />
          )}
        </div>
      )}
    </div>
  );
}
