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
import type { Candle, SwingChartData, SwingDirection } from "@/types/chart";
import { findNearestBarIndex } from "./OctaveBoxPrimitive";

interface PositionedSwingLeg {
  direction: SwingDirection;
  startX: number;
  startY: number;
  endX: number;
  endY: number;
  endPrice: number;
  bars: number;
  calendarDays: number;
  isComplete: boolean;
}

const UP_SWING_COLOR = "#2563eb"; // Optuma-style blue for up swings
const DOWN_SWING_COLOR = "#dc2626"; // Optuma-style red for down swings

function fmtPrice(val: number): string {
  return val.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

class GannSwingRenderer implements IPrimitivePaneRenderer {
  private legs: PositionedSwingLeg[];

  constructor(legs: PositionedSwingLeg[]) {
    this.legs = legs;
  }

  draw(target: Parameters<IPrimitivePaneRenderer["draw"]>[0]): void {
    if (this.legs.length === 0) return;

    target.useMediaCoordinateSpace(({ context: ctx }) => {
      ctx.save();

      // 1. Draw stepped Optuma-style Gann swing lines
      ctx.lineWidth = 1.75;
      ctx.lineJoin = "miter";
      ctx.lineCap = "butt";

      for (const leg of this.legs) {
        const color = leg.direction === "up" ? UP_SWING_COLOR : DOWN_SWING_COLOR;
        ctx.strokeStyle = color;
        ctx.setLineDash(leg.isComplete ? [] : [4, 3]);

        ctx.beginPath();
        // Horizontal at startPrice from start bar to end bar, then vertical step to endPrice
        ctx.moveTo(leg.startX, leg.startY);
        ctx.lineTo(leg.endX, leg.startY);
        ctx.lineTo(leg.endX, leg.endY);
        ctx.stroke();

        // Small pivot dot at the swing end
        ctx.setLineDash([]);
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(leg.endX, leg.endY, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }

      // 2. Draw Optuma-style pivot labels (Price + B/C counts)
      ctx.setLineDash([]);
      ctx.textAlign = "center";
      ctx.lineWidth = 3;
      ctx.strokeStyle = "rgba(246, 245, 240, 0.92)";

      for (const leg of this.legs) {
        const isUp = leg.direction === "up";
        const priceText = fmtPrice(leg.endPrice);
        const bcText = `B${leg.bars} C${leg.calendarDays}`;

        // Place high labels above the pivot and low labels below the pivot
        const priceY = isUp ? leg.endY - 19 : leg.endY + 11;
        const bcY = isUp ? leg.endY - 8 : leg.endY + 22;

        ctx.font = "700 10.5px 'Segoe UI', Arial, sans-serif";
        ctx.textBaseline = "middle";
        ctx.strokeText(priceText, leg.endX, priceY);
        ctx.fillStyle = "#0f172a";
        ctx.fillText(priceText, leg.endX, priceY);

        ctx.font = "600 9.5px 'Segoe UI', Arial, sans-serif";
        ctx.strokeText(bcText, leg.endX, bcY);
        ctx.fillStyle = isUp ? UP_SWING_COLOR : DOWN_SWING_COLOR;
        ctx.fillText(bcText, leg.endX, bcY);
      }

      ctx.restore();
    });
  }
}

class GannSwingPaneView implements IPrimitivePaneView {
  private legs: PositionedSwingLeg[] = [];

  setLegs(legs: PositionedSwingLeg[]): void {
    this.legs = legs;
  }

  zOrder(): PrimitivePaneViewZOrder {
    return "top";
  }

  renderer(): IPrimitivePaneRenderer | null {
    return new GannSwingRenderer(this.legs);
  }
}

export class GannSwingPrimitive implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null;
  private series: ISeriesApi<SeriesType, Time> | null = null;
  private requestUpdate: (() => void) | null = null;
  private paneView = new GannSwingPaneView();

  private candles: Candle[] = [];
  private swingChart: SwingChartData | null = null;
  private visible = false;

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

  setData(
    candles: Candle[],
    swingChart: SwingChartData | null,
    visible: boolean
  ): void {
    this.candles = candles;
    this.swingChart = swingChart;
    this.visible = visible;
    this.updateAllViews();
    this.requestUpdate?.();
  }

  updateAllViews(): void {
    if (
      !this.chart ||
      !this.series ||
      !this.visible ||
      this.candles.length === 0 ||
      !this.swingChart ||
      this.swingChart.swings.length === 0
    ) {
      this.paneView.setLegs([]);
      return;
    }

    const timeScale = this.chart.timeScale();
    const positioned: PositionedSwingLeg[] = [];

    for (const s of this.swingChart.swings) {
      const startIdx = findNearestBarIndex(this.candles, s.start_date);
      const endIdx = findNearestBarIndex(this.candles, s.end_date);
      if (startIdx === -1 || endIdx === -1) continue;

      const startX = timeScale.logicalToCoordinate(startIdx as Logical);
      const endX = timeScale.logicalToCoordinate(endIdx as Logical);
      const startY = this.series.priceToCoordinate(s.start_price);
      const endY = this.series.priceToCoordinate(s.end_price);
      if (startX === null || endX === null || startY === null || endY === null) {
        continue;
      }

      positioned.push({
        direction: s.direction,
        startX,
        startY,
        endX,
        endY,
        endPrice: s.end_price,
        bars: s.bars,
        calendarDays: s.calendar_days,
        isComplete: s.is_complete,
      });
    }

    this.paneView.setLegs(positioned);
  }

  paneViews(): readonly IPrimitivePaneView[] {
    return [this.paneView];
  }
}
