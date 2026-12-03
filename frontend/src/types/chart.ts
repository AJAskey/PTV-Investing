export interface Candle {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface SeriesPoint {
  time: string;
  value: number;
}

export interface SwingLabel {
  time: string;
  price: number;
  kind: "high" | "low";
}

export interface SymbolSummary {
  symbol: string;
  name: string;
  exchange: string;
  last_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  prev_close: number;
  change: number;
  change_pct: number;
  volume: number;
  bar_count: number;
  bid?: number | null;
  ask?: number | null;
  market_cap?: number | null;
  pe_ratio?: number | null;
  eps?: number | null;
  div_amount?: number | null;
  div_yield?: number | null;
  week52_high?: number | null;
  week52_low?: number | null;
}

export interface SymbolListItem {
  symbol: string;
  name: string;
  close: number;
  change_pct: number;
  last_date: string;
  bar_count: number;
}

export interface ChartIndicators {
  ema21: SeriesPoint[];
  sma50: SeriesPoint[];
  sma150: SeriesPoint[];
  vol_ma65: SeriesPoint[];
  swing_labels: SwingLabel[];
}

export interface ChartResponse {
  summary: SymbolSummary;
  candles: Candle[];
  indicators: ChartIndicators;
}
