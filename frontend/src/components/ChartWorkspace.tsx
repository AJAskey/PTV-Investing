"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import StockChart, { type OverlayToggles, type RangeKey } from "./StockChart";
import type { ChartResponse, SymbolListItem } from "@/types/chart";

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
  });

  const [range, setRange] = useState<RangeKey>("90D");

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

  // Load selected symbol chart data
  useEffect(() => {
    if (!selectedSymbol) return;
    let active = true;
    setLoadingChart(true);
    setError(null);
    fetch(`${API_BASE}/api/chart/${encodeURIComponent(selectedSymbol)}`)
      .then((res) => {
        if (!res.ok) throw new Error(`Could not load ${selectedSymbol} (${res.status})`);
        return res.json() as Promise<ChartResponse>;
      })
      .then((payload) => {
        if (!active) return;
        setChartData(payload);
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
  }, [selectedSymbol]);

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
      if (document.activeElement?.tagName === "INPUT") return;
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
          </div>
        </section>

        {/* CHART BODY */}
        <section className="chart-body">
          {error && <div className="error-banner">{error}</div>}
          {loadingChart && !chartData && <div className="loading-msg">Loading OHLC bars...</div>}
          {chartData && <StockChart data={chartData} toggles={toggles} range={range} />}
        </section>
      </main>
    </div>
  );
}
