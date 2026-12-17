import type {
  IChartApi,
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesApi,
  ISeriesPrimitive,
  Logical,
  PrimitivePaneViewZOrder,
  SeriesAttachedParameter,
  SeriesType,
  Time,
} from "lightweight-charts";
import type { Candle, WaveLabel } from "@/types/chart";
import { findNearestBarIndex } from "./OctaveBoxPrimitive";

interface PositionedWaveLabel {
  x: number;
  y: number;
  label: string;
  isCorrective: boolean;
}

class WaveLabelsRenderer implements IPrimitivePaneRenderer {
  private items: PositionedWaveLabel[];

  constructor(items: PositionedWaveLabel[]) {
    this.items = items;
  }

  draw(target: Parameters<IPrimitivePaneRenderer["draw"]>[0]): void {
    if (this.items.length === 0) return;

    target.useMediaCoordinateSpace(({ context: ctx }) => {
      ctx.save();
      ctx.font = "700 12px 'Segoe UI', Arial, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";

      const radius = 10;

      for (const item of this.items) {
        const accent = item.isCorrective ? "#b91c1c" : "#1d4ed8";

        ctx.beginPath();
        ctx.arc(item.x, item.y, radius, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(255, 255, 255, 0.94)";
        ctx.fill();
        ctx.lineWidth = 1.75;
        ctx.strokeStyle = accent;
        ctx.stroke();

        ctx.fillStyle = accent;
        ctx.fillText(item.label, item.x, item.y + 0.5);
      }

      ctx.restore();
    });
  }
}

class WaveLabelsPaneView implements IPrimitivePaneView {
  private items: PositionedWaveLabel[] = [];

  setItems(items: PositionedWaveLabel[]): void {
    this.items = items;
  }

  zOrder(): PrimitivePaneViewZOrder {
    return "top";
  }

  renderer(): IPrimitivePaneRenderer | null {
    return new WaveLabelsRenderer(this.items);
  }
}

export class WaveLabelsPrimitive implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null;
  private series: ISeriesApi<SeriesType, Time> | null = null;
  private requestUpdate: (() => void) | null = null;
  private paneView = new WaveLabelsPaneView();

  private candles: Candle[] = [];
  private labels: WaveLabel[] = [];

  attached(param: SeriesAttachedParameter<Time, SeriesType>): void {
    this.chart = param.chart;
    this.series = param.series;
    this.requestUpdate = param.requestUpdate;
    this.updateAllViews();
  }

  detached(): void {
    this.chart = null;
    this.series = null;
    this.requestUpdate = null;
  }

  setData(candles: Candle[], labels: WaveLabel[]): void {
    this.candles = candles;
    this.labels = labels;
    this.updateAllViews();
    this.requestUpdate?.();
  }

  updateAllViews(): void {
    if (!this.chart || !this.series || this.candles.length === 0 || this.labels.length === 0) {
      this.paneView.setItems([]);
      return;
    }

    const timeScale = this.chart.timeScale();
    const positioned: PositionedWaveLabel[] = [];

    for (const item of this.labels) {
      const idx = findNearestBarIndex(this.candles, item.date);
      if (idx === -1) continue;
      const x = timeScale.logicalToCoordinate(idx as Logical);
      const y = this.series.priceToCoordinate(item.price);
      if (x === null || y === null) continue;

      const upper = item.label.trim().toUpperCase();
      positioned.push({
        x,
        y,
        label: item.label,
        isCorrective: upper === "A" || upper === "B" || upper === "C",
      });
    }

    this.paneView.setItems(positioned);
  }

  paneViews(): readonly IPrimitivePaneView[] {
    return [this.paneView];
  }
}
