from __future__ import annotations

import json
from pathlib import Path

from app import main
from app.models import (
    HorizontalLine,
    OctaveBoxConfig,
    OverlayTogglesModel,
    SavedChartState,
    WaveLabel,
)


def test_chart_state_roundtrip(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(main, "CHARTS_DIR", tmp_path)

    # Initially missing
    missing = main.get_chart_state("SPY")
    assert missing.exists is False
    assert missing.filename == "spy_chart.json"
    assert missing.state is None

    # Save a full chart state with an octave box
    payload = SavedChartState(
        version=1,
        symbol="SPY",
        range="1Y",
        toggles=OverlayTogglesModel(
            ema21=True,
            sma50=False,
            sma150=False,
            volMa65=True,
            priceLabels=True,
        ),
        octave_box=OctaveBoxConfig(
            start_date="2026-04-02",
            end_date="2026-06-05",
            low_price=44.46,
            high_price=70.26,
            divisions=8,
            duplicate_right=True,
            show_diagonals=True,
            grid_color="#000000",
            grid_width=1.0,
            diagonal_color="#9ca3af",
            diagonal_width=1.0,
        ),
        wave_labels=[
            WaveLabel(label="1", date="2026-04-15", price=63.50),
            WaveLabel(label="A", date="2026-06-12", price=60.10),
        ],
        notes="Price dropped 5/8 in 3/8 time.",
        hlines=[
            HorizontalLine(text="Call Wall", level=7250, color="red", size=3),
            HorizontalLine(text="Put Wall", level=7000, color="green", size="2 px"),
        ],
    )
    saved = main.save_chart_state("SPY", payload)
    assert saved.exists is True
    assert saved.filename == "spy_chart.json"
    assert saved.state is not None
    assert saved.state.octave_box is not None
    assert saved.state.octave_box.low_price == 44.46
    assert saved.state.octave_box.divisions == 8
    assert len(saved.state.wave_labels) == 2
    assert saved.state.wave_labels[0].label == "1"
    assert saved.state.notes == "Price dropped 5/8 in 3/8 time."
    assert len(saved.state.hlines) == 2
    assert saved.state.hlines[0].text == "Call Wall"
    assert saved.state.hlines[0].level == 7250
    assert saved.state.hlines[1].size == 2.0

    # Verify JSON file on disk is readable and editable
    saved_file = tmp_path / "spy_chart.json"
    assert saved_file.exists()
    disk_data = json.loads(saved_file.read_text(encoding="utf-8"))
    assert disk_data["octave_box"]["high_price"] == 70.26

    # Hand-edit JSON on disk and verify GET picks up the edit (case-insensitive symbol)
    disk_data["octave_box"]["low_price"] = 45.00
    disk_data["notes"] = "Updated chart comment."
    saved_file.write_text(json.dumps(disk_data, indent=2), encoding="utf-8")

    reloaded = main.get_chart_state("spy")
    assert reloaded.exists is True
    assert reloaded.state is not None
    assert reloaded.state.octave_box is not None
    assert reloaded.state.octave_box.low_price == 45.00
    assert reloaded.state.notes == "Updated chart comment."

    # Delete removes the file
    deleted = main.delete_chart_state("SPY")
    assert deleted.exists is False
    assert not saved_file.exists()


def test_chart_state_numbered_hlines_and_px_size(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(main, "CHARTS_DIR", tmp_path)
    raw = {
        "version": 1,
        "symbol": "SPY",
        "range": "ALL",
        "notes": "",
        "hline1": {"text": "Call Wall", "level": 7250, "color": "red", "size": "3 px"},
        "hline2": {"text": "Put Wall", "level": 7000, "color": "blue", "size": 2},
    }
    (tmp_path / "spy_chart.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")

    loaded = main.get_chart_state("SPY")
    assert loaded.exists is True
    assert loaded.state is not None
    assert len(loaded.state.hlines) == 2
    assert loaded.state.hlines[0].text == "Call Wall"
    assert loaded.state.hlines[0].level == 7250
    assert loaded.state.hlines[0].color == "red"
    assert loaded.state.hlines[0].size == 3.0
    assert loaded.state.hlines[1].text == "Put Wall"
    assert loaded.state.hlines[1].level == 7000
    assert loaded.state.hlines[1].color == "blue"
    assert loaded.state.hlines[1].size == 2.0
