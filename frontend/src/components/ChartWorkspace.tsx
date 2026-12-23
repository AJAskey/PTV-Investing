"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import StockChart from "./StockChart";
import type {
  ChartResponse,
  HorizontalLine,
  OctaveBoxConfig,
  OverlayToggles,
  RangeKey,
  SavedChartState,
  SavedChartStateResponse,
  SwingChartData,
  SymbolListItem,
  WaveLabel,
  WaveLabelCode,
} from "@/types/chart";

const WAVE_CODES: WaveLabelCode[] = ["1", "2", "3", "4", "5", "A", "B", "C"];

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";

function fmtMarketCap(val?: number | null): string {
  if (!val || val <= 0) return "—";
  if (val >= 1e12) return `${(val / 1e12).toFixed(2)}T`;
  if (val >= 1e9) return `${(val / 1e9).toFixed(2)}B`;
  if (val >= 1e6) return `${(val / 1e6).toFixed(1)}M`;
  return val.toLocaleString();
}

function fmtOpt(val?: number | null, decimals = 2): string {
  if (val === null || val === undefined) return "—";
  return val.toFixed(decimals);
}

export default function ChartWorkspace() {
  const [symbols, setSymbols] = useState<SymbolListItem[]>([]);
  const [filter, setFilter] = useState("");
  const [selectedSymbol, setSelectedSymbol] = useState<string>("AIQ");
  const [chartData, setChartData] = useState<ChartResponse | null>(null);
  const [swingChart, setSwingChart] = useState<SwingChartData | null>(null);
  const [loadingSymbols, setLoadingSymbols] = useState(true);
  const [loadingChart, setLoadingChart] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Hardcoded MA & overlay toggles — click to turn on/off
  const [toggles, setToggles] = useState<OverlayToggles>({
    ema21: false,
    sma50: false,
    sma150: false,
    volMa65: true,
    priceLabels: false,
    zigzag: false,
    gannSwing: false,
  });

  const [zigzagPctInput, setZigzagPctInput] = useState<string>("5");
  const zigzagPct = useMemo(() => {
    const parsed = parseFloat(zigzagPctInput);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : 5;
  }, [zigzagPctInput]);

  const [range, setRange] = useState<RangeKey>("90D");
  const [octaveBox, setOctaveBox] = useState<OctaveBoxConfig | null>(null);
  const [drawMode, setDrawMode] = useState(false);
  const [waveLabels, setWaveLabels] = useState<WaveLabel[]>([]);
  const [placingWaveLabel, setPlacingWaveLabel] = useState<WaveLabelCode | null>(null);
  const [notes, setNotes] = useState<string>("");
  const [hlines, setHlines] = useState<HorizontalLine[]>([]);
  const [saveStatus, setSaveStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [hasSavedFile, setHasSavedFile] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [showFsHint, setShowFsHint] = useState(false);
  const chartBodyRef = useRef<HTMLElement | null>(null);
  const fsHintTimerRef = useRef<number | null>(null);

  // Load symbol list from local Schwab stockdata directory
  useEffect(() => {
    let active = true;
    setLoadingSymbols(true);
    fetch(`${API_BASE}/api/symbols`)
      .then((res) => {
        if (!res.ok) throw new Error(`Backend error (${res.status})`);
        return res.json() as Promise<SymbolListItem[]>;
      })
      .then((list) => {
        if (!active) return;
        setSymbols(list);
        setLoadingSymbols(false);
        if (list.length > 0) {
          const hasAiq = list.some((s) => s.symbol === "AIQ");
          setSelectedSymbol(hasAiq ? "AIQ" : list[0].symbol);
        }
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to connect to backend API.");
        setLoadingSymbols(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const applySavedState = useCallback((res: SavedChartStateResponse) => {
    setHasSavedFile(res.exists);
    if (res.exists && res.state) {
      setToggles({
        ema21: Boolean(res.state.toggles.ema21),
        sma50: Boolean(res.state.toggles.sma50),
        sma150: Boolean(res.state.toggles.sma150),
        volMa65: Boolean(res.state.toggles.volMa65),
        priceLabels: Boolean(res.state.toggles.priceLabels),
        zigzag: Boolean(res.state.toggles.zigzag),
        gannSwing: Boolean(res.state.toggles.gannSwing),
      });
      if (typeof res.state.zigzag_pct === "number" && res.state.zigzag_pct > 0) {
        setZigzagPctInput(String(res.state.zigzag_pct));
      }
      const r = res.state.range;
      if (r === "90D" || r === "6M" || r === "1Y" || r === "ALL") {
        setRange(r);
      }
      setOctaveBox(res.state.octave_box ?? null);
      setWaveLabels(res.state.wave_labels ?? []);
      setNotes(res.state.notes ?? "");
      setHlines(res.state.hlines ?? []);
      setSaveStatus(`Loaded ${res.filename}`);
    } else {
      setOctaveBox(null);
      setWaveLabels([]);
      setNotes("");
      setHlines([]);
      setSaveStatus(null);
    }
  }, []);

  // Load selected symbol chart data + saved chart JSON (if any)
  useEffect(() => {
    if (!selectedSymbol) return;
    let active = true;
    setLoadingChart(true);
    setError(null);
    setDrawMode(false);
    setPlacingWaveLabel(null);

    Promise.all([
      fetch(`${API_BASE}/api/chart/${encodeURIComponent(selectedSymbol)}`).then((res) => {
        if (!res.ok) throw new Error(`Could not load ${selectedSymbol} (${res.status})`);
        return res.json() as Promise<ChartResponse>;
      }),
      fetch(`${API_BASE}/api/charts/${encodeURIComponent(selectedSymbol)}/state`)
        .then((res) => (res.ok ? (res.json() as Promise<SavedChartStateResponse>) : null))
        .catch(() => null),
      fetch(`${API_BASE}/api/swings/${encodeURIComponent(selectedSymbol)}`)
        .then((res) => (res.ok ? (res.json() as Promise<SwingChartData>) : null))
        .catch(() => null),
    ])
      .then(([payload, saved, swingsPayload]) => {
        if (!active) return;
        setChartData(payload);
        setSwingChart(swingsPayload);
        if (saved) {
          applySavedState(saved);
        } else {
          setHasSavedFile(false);
          setOctaveBox(null);
          setWaveLabels([]);
          setNotes("");
          setHlines([]);
          setSaveStatus(null);
        }
        setLoadingChart(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load chart data.");
        setLoadingChart(false);
      });
    return () => {
      active = false;
    };
  }, [selectedSymbol, applySavedState]);

  const handleSaveState = async () => {
    if (!selectedSymbol) return;
    setSaving(true);
    setSaveStatus(null);
    try {
      const payload: SavedChartState = {
        version: 1,
        symbol: selectedSymbol.toUpperCase(),
        range,
        toggles,
        zigzag_pct: zigzagPct,
        octave_box: octaveBox,
        wave_labels: waveLabels,
        notes,
        hlines,
      };
      const res = await fetch(
        `${API_BASE}/api/charts/${encodeURIComponent(selectedSymbol)}/state`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );
      if (!res.ok) {
        const msg = await res.text();
        throw new Error(`Save failed (${res.status}): ${msg}`);
      }
      const saved = (await res.json()) as SavedChartStateResponse;
      setHasSavedFile(saved.exists);
      setSaveStatus(`Saved ${saved.filename}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save chart JSON.");
    } finally {
      setSaving(false);
    }
  };

  const handleReloadState = async () => {
    if (!selectedSymbol) return;
    setError(null);
    try {
      const res = await fetch(
        `${API_BASE}/api/charts/${encodeURIComponent(selectedSymbol)}/state`
      );
      if (!res.ok) {
        const msg = await res.text();
        throw new Error(`Reload failed (${res.status}): ${msg}`);
      }
      const saved = (await res.json()) as SavedChartStateResponse;
      applySavedState(saved);
      if (!saved.exists) {
        setSaveStatus(`No ${saved.filename} found`);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to reload chart JSON.");
    }
  };

  const handleBoxCreated = useCallback((box: OctaveBoxConfig) => {
    setOctaveBox(box);
    setDrawMode(false);
    setSaveStatus("Unsaved changes");
  }, []);

  const handleCancelDraw = useCallback(() => {
    setDrawMode(false);
  }, []);

  const handleWaveLabelPlaced = useCallback((item: WaveLabel) => {
    setWaveLabels((prev) => [...prev, item]);
    setPlacingWaveLabel(null);
    setSaveStatus("Unsaved changes");
  }, []);

  const handleCancelWaveLabel = useCallback(() => {
    setPlacingWaveLabel(null);
  }, []);

  const handleNotesChange = useCallback((value: string) => {
    setNotes(value);
    setSaveStatus("Unsaved changes");
  }, []);

  const updateBox = (patch: Partial<OctaveBoxConfig>) => {
    setOctaveBox((prev) => (prev ? { ...prev, ...patch } : prev));
    setSaveStatus("Unsaved changes");
  };

  const filteredSymbols = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return symbols;
    return symbols.filter(
      (s) => s.symbol.toLowerCase().includes(q) || s.name.toLowerCase().includes(q)
    );
  }, [symbols, filter]);

  // Up / Down arrow keys to flip quickly through watchlist
  const handleKeyNav = useCallback(
    (e: KeyboardEvent) => {
      if (
        document.activeElement?.tagName === "INPUT" ||
        document.activeElement?.tagName === "TEXTAREA"
      ) {
        return;
      }
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      if (filteredSymbols.length === 0) return;
      e.preventDefault();
      const idx = filteredSymbols.findIndex((s) => s.symbol === selectedSymbol);
      const nextIdx =
        e.key === "ArrowDown"
          ? Math.min(filteredSymbols.length - 1, idx + 1)
          : Math.max(0, idx - 1);
      if (filteredSymbols[nextIdx]) {
        setSelectedSymbol(filteredSymbols[nextIdx].symbol);
      }
    },
    [filteredSymbols, selectedSymbol]
  );

  useEffect(() => {
    window.addEventListener("keydown", handleKeyNav);
    return () => window.removeEventListener("keydown", handleKeyNav);
  }, [handleKeyNav]);

  // Sync native browser fullscreen state and support Esc exit in CSS fallback mode
  useEffect(() => {
    const onFsChange = () => {
      const active = document.fullscreenElement === chartBodyRef.current;
      setIsFullscreen(active);
      if (!active) {
        setShowFsHint(false);
      }
      window.dispatchEvent(new Event("resize"));
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isFullscreen && !document.fullscreenElement) {
        setIsFullscreen(false);
        setShowFsHint(false);
      }
    };
    document.addEventListener("fullscreenchange", onFsChange);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("fullscreenchange", onFsChange);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isFullscreen]);

  useEffect(() => {
    return () => {
      if (fsHintTimerRef.current !== null) {
        window.clearTimeout(fsHintTimerRef.current);
      }
    };
  }, []);

  const enterFullscreen = useCallback(async () => {
    const el = chartBodyRef.current;
    if (!el) return;
    setDrawMode(false);
    setPlacingWaveLabel(null);
    setShowFsHint(true);
    if (fsHintTimerRef.current !== null) {
      window.clearTimeout(fsHintTimerRef.current);
    }
    fsHintTimerRef.current = window.setTimeout(() => {
      setShowFsHint(false);
    }, 2500);

    try {
      if (el.requestFullscreen) {
        await el.requestFullscreen();
        setIsFullscreen(true);
      } else {
        setIsFullscreen(true);
      }
    } catch {
      // Fallback to full-viewport CSS expansion if browser blocks native fullscreen
      setIsFullscreen(true);
    }
  }, []);

  const exitFullscreen = useCallback(async () => {
    setShowFsHint(false);
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      }
    } catch {
      // Ignore exit errors and still restore layout
    }
    setIsFullscreen(false);
  }, []);

  const toggle = (key: keyof OverlayToggles) => {
    setToggles((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const sum = chartData?.summary;
  const isUp = (sum?.change ?? 0) >= 0;

  return (
    <div className="app-layout">
      {/* LEFT SIDEBAR: Schwab Daily Data File Menu */}
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-title">PTV Investing</div>
          <div className="brand-sub">Schwab Daily Files ({symbols.length})</div>
        </div>

        <div className="sidebar-search">
          <input
            type="text"
            placeholder="Filter ticker or name..."
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </div>

        <div className="symbol-list">
          {loadingSymbols && <div className="sidebar-msg">Loading stockdata...</div>}
          {!loadingSymbols && filteredSymbols.length === 0 && (
            <div className="sidebar-msg">No matching files</div>
          )}
          {filteredSymbols.map((item) => {
            const active = item.symbol === selectedSymbol;
            const up = item.change_pct >= 0;
            return (
              <button
                key={item.symbol}
                type="button"
                className={`symbol-row ${active ? "active" : ""}`}
                onClick={() => setSelectedSymbol(item.symbol)}
              >
                <div className="sym-left">
                  <span className="sym-ticker">{item.symbol}</span>
                  <span className="sym-name">{item.name}</span>
                </div>
                <div className="sym-right">
                  <span className="sym-price">{item.close.toFixed(2)}</span>
                  <span className={`sym-chg ${up ? "up" : "down"}`}>
                    {up ? "+" : ""}
                    {item.change_pct.toFixed(2)}%
                  </span>
                </div>
              </button>
            );
          })}
        </div>
        <div className="sidebar-hint">Tip: Use &uarr; / &darr; keys to flip charts</div>
      </aside>

      {/* MAIN CHART AREA */}
      <main className="main-stage">
        {/* TOP STOCKCHARTS-STYLE SUMMARY HEADER */}
        <header className="stock-header">
          {sum ? (
            <>
              <div className="header-top-line">
                <div className="header-identity">
                  <span className="hdr-symbol">{sum.symbol}</span>
                  <span className="hdr-name">{sum.name}</span>
                  {sum.exchange && <span className="hdr-exch">{sum.exchange}</span>}
                </div>
                <div className="hdr-date">
                  As of {sum.last_date} &bull; {sum.bar_count} daily bars
                </div>
              </div>

              <div className="header-stats-grid">
                <div className="stat-col">
                  <div><span>Open:</span> <strong>{sum.open.toFixed(2)}</strong></div>
                  <div><span>High:</span> <strong>{sum.high.toFixed(2)}</strong></div>
                  <div><span>Low:</span> <strong>{sum.low.toFixed(2)}</strong></div>
                  <div><span>Prev Close:</span> <strong>{sum.prev_close.toFixed(2)}</strong></div>
                </div>
                <div className="stat-col">
                  <div><span>Bid:</span> <strong>{fmtOpt(sum.bid)}</strong></div>
                  <div><span>Ask:</span> <strong>{fmtOpt(sum.ask)}</strong></div>
                  <div><span>52W High:</span> <strong>{fmtOpt(sum.week52_high)}</strong></div>
                  <div><span>52W Low:</span> <strong>{fmtOpt(sum.week52_low)}</strong></div>
                </div>
                <div className="stat-col">
                  <div><span>Mkt Cap:</span> <strong>{fmtMarketCap(sum.market_cap)}</strong></div>
                  <div><span>P/E:</span> <strong>{fmtOpt(sum.pe_ratio)}</strong></div>
                  <div><span>EPS:</span> <strong>{fmtOpt(sum.eps)}</strong></div>
                  <div><span>Div Yield:</span> <strong>{sum.div_yield ? `${sum.div_yield.toFixed(2)}%` : "—"}</strong></div>
                </div>
                <div className="stat-col stat-col-right">
                  <div className={`hdr-pct ${isUp ? "up" : "down"}`}>
                    {isUp ? "▲" : "▼"} {isUp ? "+" : ""}
                    {sum.change_pct.toFixed(2)}%
                  </div>
                  <div>
                    <span>Chg:</span>{" "}
                    <strong className={isUp ? "up" : "down"}>
                      {isUp ? "+" : ""}
                      {sum.change.toFixed(2)}
                    </strong>
                  </div>
                  <div><span>Last:</span> <strong>{sum.close.toFixed(2)}</strong></div>
                  <div><span>Volume:</span> <strong>{sum.volume.toLocaleString()}</strong></div>
                </div>
              </div>
            </>
          ) : (
            <div className="header-loading">Select a Schwab daily data file on the left</div>
          )}
        </header>

        {/* ONE-CLICK HARDCODED MOVING AVERAGE & RANGE TOOLBAR */}
        <section className="toolbar">
          <div className="toolbar-group">
            <span className="tb-label">Moving Averages:</span>
            <button
              type="button"
              className={`tb-btn ${toggles.ema21 ? "on-ema21" : ""}`}
              onClick={() => toggle("ema21")}
            >
              21 EMA
            </button>
            <button
              type="button"
              className={`tb-btn ${toggles.sma50 ? "on-sma50" : ""}`}
              onClick={() => toggle("sma50")}
            >
              50 SMA
            </button>
            <button
              type="button"
              className={`tb-btn ${toggles.sma150 ? "on-sma150" : ""}`}
              onClick={() => toggle("sma150")}
            >
              150 SMA
            </button>
          </div>

          <div className="toolbar-group">
            <span className="tb-label">Overlays:</span>
            <button
              type="button"
              className={`tb-btn ${toggles.volMa65 ? "on-volma" : ""}`}
              onClick={() => toggle("volMa65")}
            >
              Vol MA(65)
            </button>
            <button
              type="button"
              className={`tb-btn ${toggles.priceLabels ? "on-neutral" : ""}`}
              onClick={() => toggle("priceLabels")}
            >
              Price Labels
            </button>
            <div className="zigzag-control">
              <button
                type="button"
                className={`tb-btn ${toggles.zigzag ? "on-zigzag" : ""}`}
                onClick={() => toggle("zigzag")}
              >
                ZigZag
              </button>
              <input
                type="number"
                className="zigzag-pct-input"
                min="0.1"
                max="99"
                step="0.5"
                value={zigzagPctInput}
                onChange={(e) => setZigzagPctInput(e.target.value)}
                aria-label="ZigZag percentage"
                title="ZigZag reversal percentage (e.g. 5, 10, 30)"
              />
              <span className="zigzag-pct-unit">%</span>
            </div>
            <button
              type="button"
              className={`tb-btn ${toggles.gannSwing ? "on-gann-swing" : ""}`}
              onClick={() => toggle("gannSwing")}
              title="Toggle Gann 3-Bar Swing overlay from swings/<symbol>_swings.json"
            >
              3-Bar Swing
            </button>
          </div>

          <div className="toolbar-group">
            <span className="tb-label">Octave Grid:</span>
            <button
              type="button"
              className={`tb-btn ${drawMode ? "on-draw" : ""}`}
              onClick={() => {
                setPlacingWaveLabel(null);
                setDrawMode((prev) => !prev);
              }}
            >
              {drawMode ? "Cancel Draw" : "Draw Box"}
            </button>
            {octaveBox && (
              <>
                <button
                  type="button"
                  className={`tb-btn ${octaveBox.show_diagonals ? "on-neutral" : ""}`}
                  onClick={() => updateBox({ show_diagonals: !octaveBox.show_diagonals })}
                >
                  Diagonals
                </button>
                <button
                  type="button"
                  className={`tb-btn ${octaveBox.duplicate_right ? "on-neutral" : ""}`}
                  onClick={() => updateBox({ duplicate_right: !octaveBox.duplicate_right })}
                >
                  Future Box
                </button>
                <button
                  type="button"
                  className="tb-btn"
                  onClick={() => {
                    setOctaveBox(null);
                    setSaveStatus("Box cleared (unsaved)");
                  }}
                >
                  Clear
                </button>
              </>
            )}
          </div>

          <div className="toolbar-group">
            <span className="tb-label">Waves:</span>
            <div className="wave-btn-strip">
              {WAVE_CODES.map((code) => {
                const isCorr = code === "A" || code === "B" || code === "C";
                const isActive = placingWaveLabel === code;
                return (
                  <button
                    key={code}
                    type="button"
                    className={`tb-btn wave-btn ${isCorr ? "wave-corr" : "wave-imp"} ${
                      isActive ? "on-wave" : ""
                    }`}
                    onClick={() => {
                      setDrawMode(false);
                      setPlacingWaveLabel((prev) => (prev === code ? null : code));
                    }}
                    title={`Click then click on chart to place "${code}"`}
                  >
                    {code}
                  </button>
                );
              })}
            </div>
            {waveLabels.length > 0 && (
              <>
                <button
                  type="button"
                  className="tb-btn"
                  onClick={() => {
                    setWaveLabels((prev) => prev.slice(0, -1));
                    setSaveStatus("Unsaved changes");
                  }}
                  title="Remove last placed wave label"
                >
                  Undo
                </button>
                <button
                  type="button"
                  className="tb-btn"
                  onClick={() => {
                    setWaveLabels([]);
                    setSaveStatus("Waves cleared (unsaved)");
                  }}
                  title="Remove all wave labels"
                >
                  Clear Waves
                </button>
              </>
            )}
          </div>

          <div className="toolbar-group">
            <span className="tb-label">Chart File:</span>
            <button
              type="button"
              className="tb-btn tb-btn-save"
              disabled={saving || !selectedSymbol}
              onClick={handleSaveState}
            >
              {saving ? "Saving..." : "Save JSON"}
            </button>
            <button
              type="button"
              className="tb-btn"
              disabled={!selectedSymbol}
              onClick={handleReloadState}
              title={`Reload ${selectedSymbol.toLowerCase()}_chart.json from charts/`}
            >
              Reload JSON
            </button>
            {saveStatus && (
              <span className={`save-status ${hasSavedFile ? "saved" : ""}`}>
                {saveStatus}
              </span>
            )}
          </div>

          <div className="toolbar-group toolbar-right">
            <span className="tb-label">Range:</span>
            {(["90D", "6M", "1Y", "ALL"] as RangeKey[]).map((r) => (
              <button
                key={r}
                type="button"
                className={`tb-btn ${range === r ? "on-range" : ""}`}
                onClick={() => setRange(r)}
              >
                {r}
              </button>
            ))}
            <button
              type="button"
              className="tb-btn tb-btn-fullscreen"
              disabled={!chartData}
              onClick={enterFullscreen}
              title="Expand chart to full screen for image grabbing (Esc to exit)"
            >
              &#x26F6; Full Screen
            </button>
          </div>
        </section>

        {/* COMPACT OCTAVE BOX ANCHOR INSPECTOR (editable live or via JSON) */}
        {octaveBox && (
          <section className="box-inspector">
            <span className="tb-label">Box Anchors:</span>
            <label className="box-field">
              <span>Start</span>
              <input
                type="text"
                value={octaveBox.start_date}
                onChange={(e) => updateBox({ start_date: e.target.value })}
                placeholder="YYYY-MM-DD"
              />
            </label>
            <label className="box-field">
              <span>End</span>
              <input
                type="text"
                value={octaveBox.end_date}
                onChange={(e) => updateBox({ end_date: e.target.value })}
                placeholder="YYYY-MM-DD"
              />
            </label>
            <label className="box-field box-field-num">
              <span>Low</span>
              <input
                type="number"
                step="0.01"
                value={octaveBox.low_price}
                onChange={(e) => {
                  const v = parseFloat(e.target.value);
                  if (!Number.isNaN(v)) updateBox({ low_price: v });
                }}
              />
            </label>
            <label className="box-field box-field-num">
              <span>High</span>
              <input
                type="number"
                step="0.01"
                value={octaveBox.high_price}
                onChange={(e) => {
                  const v = parseFloat(e.target.value);
                  if (!Number.isNaN(v)) updateBox({ high_price: v });
                }}
              />
            </label>
            <label className="box-field box-field-sm">
              <span>Line px</span>
              <input
                type="number"
                min="0.5"
                max="4"
                step="0.25"
                value={octaveBox.grid_width}
                onChange={(e) => {
                  const v = parseFloat(e.target.value);
                  if (!Number.isNaN(v) && v >= 0.5 && v <= 4) updateBox({ grid_width: v });
                }}
              />
            </label>
            <span className="box-hint">
              1/8 octave grid &bull; Saved to <code>charts/{selectedSymbol.toLowerCase()}_chart.json</code>
            </span>
          </section>
        )}

        {/* CHART BODY */}
        <section
          ref={chartBodyRef}
          className={`chart-body ${isFullscreen ? "is-fullscreen" : ""}`}
        >
          {isFullscreen && (
            <div className={`fs-exit-zone ${showFsHint ? "show-hint" : ""}`}>
              <button
                type="button"
                className="fs-exit-btn"
                onClick={exitFullscreen}
                title="Exit full screen (Esc)"
              >
                &times; Exit Full Screen (Esc)
              </button>
            </div>
          )}
          {error && <div className="error-banner">{error}</div>}
          {loadingChart && !chartData && <div className="loading-msg">Loading OHLC bars...</div>}
          {chartData && (
            <StockChart
              data={chartData}
              swingChart={swingChart}
              toggles={toggles}
              zigzagPct={zigzagPct}
              range={range}
              octaveBox={octaveBox}
              drawMode={drawMode}
              onBoxCreated={handleBoxCreated}
              onCancelDraw={handleCancelDraw}
              waveLabels={waveLabels}
              placingWaveLabel={placingWaveLabel}
              onWaveLabelPlaced={handleWaveLabelPlaced}
              onCancelWaveLabel={handleCancelWaveLabel}
              notes={notes}
              onNotesChange={handleNotesChange}
              hlines={hlines}
            />
          )}
        </section>
      </main>
    </div>
  );
}
