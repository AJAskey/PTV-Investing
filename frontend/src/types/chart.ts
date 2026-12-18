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

export type RangeKey = "90D" | "6M" | "1Y" | "ALL";

export interface OverlayToggles {
  ema21: boolean;
  sma50: boolean;
  sma150: boolean;
  volMa65: boolean;
  priceLabels: boolean;
  zigzag: boolean;
}

export interface OctaveBoxConfig {
  start_date: string;
  end_date: string;
  low_price: number;
  high_price: number;
  divisions: number;
  duplicate_right: boolean;
  show_diagonals: boolean;
  grid_color: string;
  grid_width: number;
  diagonal_color: string;
  diagonal_width: number;
}

export type WaveLabelCode = "1" | "2" | "3" | "4" | "5" | "A" | "B" | "C";

export interface WaveLabel {
  label: string;
  date: string;
  price: number;
}

export interface SavedChartState {
  version: number;
  symbol: string;
  updated_at?: string | null;
  range: RangeKey;
  toggles: OverlayToggles;
  zigzag_pct?: number;
  octave_box: OctaveBoxConfig | null;
  wave_labels?: WaveLabel[];
  notes?: string;
}

export interface SavedChartStateResponse {
  exists: boolean;
  filename: string;
  path: string;
  state: SavedChartState | null;
}
