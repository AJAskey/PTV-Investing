import type {
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesApi,
  ISeriesPrimitive,
  ISeriesPrimitiveAxisView,
  PrimitivePaneViewZOrder,
  SeriesAttachedParameter,
  SeriesType,
  Time,
} from "lightweight-charts";
import type { HorizontalLine } from "@/types/chart";

interface PositionedHorizontalLine {
  y: number;
  level: number;
  text: string;
  color: string;
  size: number;
}

class HorizontalLinesRenderer implements IPrimitivePaneRenderer {
  private items: PositionedHorizontalLine[];

  constructor(items: PositionedHorizontalLine[]) {
    this.items = items;
  }

  draw(target: Parameters<IPrimitivePaneRenderer["draw"]>[0]): void {
    if (this.items.length === 0) return;

    target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
      ctx.save();
      ctx.font = "600 12px 'Segoe UI', Arial, sans-serif";

      for (const item of this.items) {
        if (item.y < -20 || item.y > mediaSize.height + 20) continue;

        const color = item.color?.trim() || "red";
        const lineWidth = Math.max(0.5, Number(item.size) || 2);
        const lineY = lineWidth <= 1.25 ? Math.round(item.y) + 0.5 : item.y;

        ctx.beginPath();
        ctx.strokeStyle = color;
        ctx.lineWidth = lineWidth;
        ctx.moveTo(0, lineY);
        ctx.lineTo(mediaSize.width, lineY);
        ctx.stroke();

        const label = item.text?.trim();
        if (label) {
          const padX = 6;
          const textMetrics = ctx.measureText(label);
          const boxW = textMetrics.width + padX * 2;
          const boxH = 18;
          const boxX = Math.max(8, mediaSize.width - boxW - 10);
          const halfStroke = lineWidth / 2;
          const drawBelow = lineY - halfStroke - boxH - 3 < 4;
          const boxY = drawBelow
            ? lineY + halfStroke + 3
            : lineY - halfStroke - boxH - 3;

          ctx.fillStyle = "rgba(246, 245, 240, 0.9)";
          ctx.fillRect(boxX, boxY, boxW, boxH);

          ctx.fillStyle = color;
          ctx.textAlign = "left";
          ctx.textBaseline = "middle";
          ctx.fillText(label, boxX + padX, boxY + boxH / 2 + 0.5);
        }
      }

      ctx.restore();
    });
  }
}

class HorizontalLinesPaneView implements IPrimitivePaneView {
  private items: PositionedHorizontalLine[] = [];

  setItems(items: PositionedHorizontalLine[]): void {
    this.items = items;
  }

  zOrder(): PrimitivePaneViewZOrder {
    return "top";
  }

  renderer(): IPrimitivePaneRenderer | null {
    return new HorizontalLinesRenderer(this.items);
  }
}

class HorizontalLineAxisView implements ISeriesPrimitiveAxisView {
  private item: PositionedHorizontalLine;

  constructor(item: PositionedHorizontalLine) {
    this.item = item;
  }

  coordinate(): number {
    return this.item.y;
  }

  text(): string {
    return this.item.level.toFixed(2);
  }

  textColor(): string {
    return "#ffffff";
  }

  backColor(): string {
    return this.item.color?.trim() || "red";
  }

  visible(): boolean {
    return true;
  }

  tickVisible(): boolean {
    return true;
  }
}

export class HorizontalLinesPrimitive implements ISeriesPrimitive<Time> {
  private series: ISeriesApi<SeriesType, Time> | null = null;
  private requestUpdate: (() => void) | null = null;
  private paneView = new HorizontalLinesPaneView();
  private axisViews: HorizontalLineAxisView[] = [];
  private lines: HorizontalLine[] = [];

  attached(param: SeriesAttachedParameter<Time, SeriesType>): void {
    this.series = param.series;
    this.requestUpdate = param.requestUpdate;
    this.updateAllViews();
  }

  detached(): void {
    this.series = null;
    this.requestUpdate = null;
  }

  setData(lines: HorizontalLine[]): void {
    this.lines = lines;
    this.updateAllViews();
    this.requestUpdate?.();
  }

  updateAllViews(): void {
    if (!this.series || this.lines.length === 0) {
      this.paneView.setItems([]);
      this.axisViews = [];
      return;
    }

    const positioned: PositionedHorizontalLine[] = [];
    for (const line of this.lines) {
      if (!Number.isFinite(line.level)) continue;
      const y = this.series.priceToCoordinate(line.level);
      if (y === null) continue;
      positioned.push({
        y,
        level: line.level,
        text: line.text ?? "",
        color: line.color || "red",
        size: line.size || 2,
      });
    }

    this.paneView.setItems(positioned);
    this.axisViews = positioned.map((item) => new HorizontalLineAxisView(item));
  }

  paneViews(): readonly IPrimitivePaneView[] {
    return [this.paneView];
  }

  priceAxisViews(): readonly ISeriesPrimitiveAxisView[] {
    return this.axisViews;
  }
}
