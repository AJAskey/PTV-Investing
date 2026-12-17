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
import type { Candle, OctaveBoxConfig } from "@/types/chart";

interface BoxGeometry {
  xLeft: number;
  xRight: number;
  yTop: number;
  yBottom: number;
  label: string;
  opacity: number;
}

interface RenderPayload {
  boxes: BoxGeometry[];
  config: OctaveBoxConfig;
}

/**
 * Finds the logical bar index in `candles` matching `targetDate` (YYYY-MM-DD),
 * or the closest trading day if the date falls on a weekend/holiday.
 */
export function findNearestBarIndex(candles: Candle[], targetDate: string): number {
  if (candles.length === 0) return -1;
  const exact = candles.findIndex((c) => c.time === targetDate);
  if (exact !== -1) return exact;

  const targetMs = Date.parse(`${targetDate}T00:00:00Z`);
  if (Number.isNaN(targetMs)) return -1;

  let bestIdx = 0;
  let bestDiff = Infinity;
  for (let i = 0; i < candles.length; i++) {
    const ms = Date.parse(`${candles[i].time}T00:00:00Z`);
    const diff = Math.abs(ms - targetMs);
    if (diff < bestDiff) {
      bestDiff = diff;
      bestIdx = i;
    }
  }
  return bestIdx;
}

function snapPixel(coord: number, lineWidth: number): number {
  // Align 1px lines to half-pixels for razor-sharp rendering
  return lineWidth <= 1.25 ? Math.round(coord) + 0.5 : coord;
}

class OctaveBoxRenderer implements IPrimitivePaneRenderer {
  private payload: RenderPayload | null;

  constructor(payload: RenderPayload | null) {
    this.payload = payload;
  }

  draw(target: Parameters<IPrimitivePaneRenderer["draw"]>[0]): void {
    const payload = this.payload;
    if (!payload || payload.boxes.length === 0) return;

    const { boxes, config } = payload;
    const divisions = Math.max(2, Math.min(32, Math.round(config.divisions || 8)));
    const gridColor = config.grid_color || "#000000";
    const gridWidth = Math.max(0.5, config.grid_width || 1);
    const diagColor = config.diagonal_color || "#9ca3af";
    const diagWidth = Math.max(0.5, config.diagonal_width || 1);

    target.useMediaCoordinateSpace(({ context: ctx }) => {
      for (const box of boxes) {
        const { xLeft, xRight, yTop, yBottom, label, opacity } = box;
        const width = xRight - xLeft;
        const height = yBottom - yTop;
        if (width <= 1 || height <= 1) continue;

        ctx.save();
        ctx.globalAlpha = opacity;

        const pt = (u: number, v: number): [number, number] => [
          xLeft + u * width,
          yBottom - v * height,
        ];

        // 1. Diagonal lines (up-right and down-right through all 1/N intersections)
        if (config.show_diagonals) {
          ctx.save();
          ctx.beginPath();
          ctx.rect(xLeft, yTop, width, height);
          ctx.clip();

          // Lattice diagonals (light gray)
          ctx.strokeStyle = diagColor;
          ctx.lineWidth = diagWidth;
          ctx.beginPath();

          // Up-right diagonals: v - u = d / N
          for (let d = -(divisions - 1); d <= divisions - 1; d++) {
            if (d === 0) continue; // draw main X separately for subtle clarity
            const u1 = d < 0 ? -d / divisions : 0;
            const v1 = d < 0 ? 0 : d / divisions;
            const u2 = d > 0 ? 1 - d / divisions : 1;
            const v2 = d > 0 ? 1 : 1 + d / divisions;
            const [ax, ay] = pt(u1, v1);
            const [bx, by] = pt(u2, v2);
            ctx.moveTo(ax, ay);
            ctx.lineTo(bx, by);
          }

          // Down-right diagonals: v + u = s / N
          for (let s = 1; s <= 2 * divisions - 1; s++) {
            if (s === divisions) continue; // draw main X separately
            const u1 = s <= divisions ? 0 : (s - divisions) / divisions;
            const v1 = s <= divisions ? s / divisions : 1;
            const u2 = s <= divisions ? s / divisions : 1;
            const v2 = s <= divisions ? 0 : (s - divisions) / divisions;
            const [ax, ay] = pt(u1, v1);
            const [bx, by] = pt(u2, v2);
            ctx.moveTo(ax, ay);
            ctx.lineTo(bx, by);
          }
          ctx.stroke();

          // Main corner-to-corner X diagonals (slightly stronger gray)
          ctx.strokeStyle = diagColor;
          ctx.lineWidth = Math.max(diagWidth, 1.25);
          ctx.beginPath();
          ctx.moveTo(xLeft, yBottom);
          ctx.lineTo(xRight, yTop);
          ctx.moveTo(xLeft, yTop);
          ctx.lineTo(xRight, yBottom);
          ctx.stroke();

          ctx.restore();
        }

        // 2. Interior 1/N vertical & horizontal lines (black, thin)
        ctx.save();
        ctx.strokeStyle = gridColor;
        ctx.lineWidth = gridWidth;
        ctx.beginPath();
        for (let k = 1; k < divisions; k++) {
          const x = snapPixel(xLeft + (width * k) / divisions, gridWidth);
          ctx.moveTo(x, yTop);
          ctx.lineTo(x, yBottom);
        }
        for (let m = 1; m < divisions; m++) {
          const y = snapPixel(yTop + (height * m) / divisions, gridWidth);
          ctx.moveTo(xLeft, y);
          ctx.lineTo(xRight, y);
        }
        ctx.stroke();

        // 3. Outer rectangle border (top, bottom, left, right)
        const borderWidth = gridWidth + 0.5;
        ctx.strokeStyle = gridColor;
        ctx.lineWidth = borderWidth;
        ctx.strokeRect(
          snapPixel(xLeft, borderWidth),
          snapPixel(yTop, borderWidth),
          width,
          height
        );

        // 4. Subtle box label above top-left corner
        if (label && width > 40) {
          ctx.font = "600 10px 'Segoe UI', Arial, sans-serif";
          ctx.fillStyle = "#334155";
          ctx.textBaseline = "bottom";
          ctx.fillText(label, xLeft + 4, yTop - 3);
        }
        ctx.restore();
        ctx.restore();
      }
    });
  }
}

class OctaveBoxPaneView implements IPrimitivePaneView {
  private payload: RenderPayload | null = null;

  setPayload(payload: RenderPayload | null): void {
    this.payload = payload;
  }

  zOrder(): PrimitivePaneViewZOrder {
    return "bottom";
  }

  renderer(): IPrimitivePaneRenderer | null {
    return new OctaveBoxRenderer(this.payload);
  }
}

export class OctaveBoxPrimitive implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null;
  private series: ISeriesApi<SeriesType, Time> | null = null;
  private requestUpdate: (() => void) | null = null;
  private paneView = new OctaveBoxPaneView();

  private candles: Candle[] = [];
  private config: OctaveBoxConfig | null = null;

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

  setData(candles: Candle[], config: OctaveBoxConfig | null): void {
    this.candles = candles;
    this.config = config;
    this.updateAllViews();
    this.requestUpdate?.();
  }

  updateAllViews(): void {
    if (!this.chart || !this.series || !this.config || this.candles.length === 0) {
      this.paneView.setPayload(null);
      return;
    }

    const idxA = findNearestBarIndex(this.candles, this.config.start_date);
    const idxB = findNearestBarIndex(this.candles, this.config.end_date);
    if (idxA === -1 || idxB === -1) {
      this.paneView.setPayload(null);
      return;
    }

    const leftIdx = Math.min(idxA, idxB);
    const rightIdx = Math.max(idxA, idxB);
    const span = rightIdx - leftIdx;
    if (span <= 0) {
      this.paneView.setPayload(null);
      return;
    }

    const highPrice = Math.max(this.config.high_price, this.config.low_price);
    const lowPrice = Math.min(this.config.high_price, this.config.low_price);

    const yTop = this.series.priceToCoordinate(highPrice);
    const yBottom = this.series.priceToCoordinate(lowPrice);
    const timeScale = this.chart.timeScale();
    const xLeft1 = timeScale.logicalToCoordinate(leftIdx as Logical);
    const xRight1 = timeScale.logicalToCoordinate(rightIdx as Logical);

    if (yTop === null || yBottom === null || xLeft1 === null || xRight1 === null) {
      this.paneView.setPayload(null);
      return;
    }

    const boxes: BoxGeometry[] = [];

    // Draw Future Movement first at 50% opacity (-3 dB) so the shared border
    // stays cleanly owned by the full-contrast Current Movement box.
    if (this.config.duplicate_right) {
      const xRight2 = timeScale.logicalToCoordinate((rightIdx + span) as Logical);
      if (xRight2 !== null) {
        boxes.push({
          xLeft: xRight1,
          xRight: xRight2,
          yTop,
          yBottom,
          label: "Future Movement",
          opacity: 0.5,
        });
      }
    }

    boxes.push({
      xLeft: xLeft1,
      xRight: xRight1,
      yTop,
      yBottom,
      label: "Current Movement",
      opacity: 1.0,
    });

    this.paneView.setPayload({ boxes, config: this.config });
  }

  paneViews(): readonly IPrimitivePaneView[] {
    return [this.paneView];
  }
}
