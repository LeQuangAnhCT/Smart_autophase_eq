"""Original dark analysis-workstation theme for Smart AutoPhase EQ.

The visual language is inspired by professional audio measurement workstations.
No proprietary graphics or brand assets are included.
"""
import pyqtgraph as pg

PALETTE = {
    "canvas": "#080e14",
    "grid": "#34414b",
    "axis": "#aabdc9",
    "text": "#d6e2ec",
    "accent": "#43bfaa",
}

def style_plot(widget, kind=""):
    """Configure fast, readable logarithmic analyzer panels (display only)."""
    widget.setBackground(PALETTE["canvas"])
    item = widget.getPlotItem()
    item.showGrid(x=True, y=True, alpha=0.23)
    item.hideButtons()
    item.getViewBox().setDefaultPadding(0)
    item.getViewBox().disableAutoRange()
    for side in ("left", "bottom", "right"):
        axis = item.getAxis(side)
        axis.setPen(pg.mkPen(PALETTE["grid"], width=1))
        axis.setTextPen(pg.mkPen(PALETTE["axis"]))
        axis.setStyle(tickLength=-5, tickTextOffset=7)
    item.getAxis("left").setWidth(57)
    if kind != "impulse":
        # PlotDataItem owns viewport clipping; this keeps updates efficient
        # without reducing the precision of stored measurements.
        item.setClipToView(True)
        item.setDownsampling(auto=True, mode="peak")
    widget.setMouseEnabled(x=True, y=kind not in ("phase", "coh"))
    return widget

STYLE = """
QWidget { background:#111a23; color:#d6e2ec; font-family:'Segoe UI'; font-size:12px; }
QMainWindow { background:#0d141b; }
QMenuBar { background:#151f29; border-bottom:1px solid #293845; padding:3px; }
QMenuBar::item { background:transparent; padding:6px 12px; }
QMenuBar::item:selected { background:#263b4a; }
QMenu { background:#17232e; border:1px solid #40505c; padding:4px; }
QMenu::item { padding:6px 22px; }
QMenu::item:selected { background:#26515b; }
QFrame#panel { background:#131f29; border:1px solid #31414d; border-radius:4px; }
QFrame#plotPanel { background:#080e14; border:1px solid #354652; border-radius:3px; }
QLabel { background:transparent; }
QLabel#plotTitle { background:#16232e; color:#e5eff6; font-weight:600; padding:6px 11px; font-size:12px; border-bottom:1px solid #344551; }
QComboBox#plotSmoothing { background:#192936; border:1px solid #47606e; padding:3px 8px; min-height:19px; }
QLabel#heading { background:#1c2b37; color:#aec4d2; padding:7px 9px; font-size:11px; font-weight:700; }
QLabel#muted { color:#a9bac5; font-size:11px; }
QLabel#level { color:#7adbc0; font-family:Consolas; font-size:11px; }
QLabel#cursor { background:#0b151e; border:1px solid #354b57; color:#9de6cb; font-family:'Segoe UI'; font-size:14px; padding:8px 11px; border-radius:3px; }
QPushButton { background:#253644; border:1px solid #425765; border-radius:4px; padding:5px 9px; min-height:20px; color:#dce7ef; }
QPushButton:hover { background:#304858; border-color:#62a0a7; }
QPushButton:pressed { background:#1e535a; border-color:#61c5b4; }
QPushButton:checked { background:#1d5356; border-color:#45bba6; color:#d9fff1; }
QPushButton:disabled { background:#19252d; color:#91a3ae; border-color:#293842; }
QPushButton#accent { background:#17685d; border-color:#48bfa4; color:#f0fff9; font-weight:bold; }
QPushButton#accent:hover { background:#208272; }
QPushButton#transport { font-weight:700; font-size:14px; }
QPushButton#noiseToggle:checked { background:#ad3445; border-color:#ef6b7b; color:white; }
QPushButton#modeButton:checked { background:#175b59; border-color:#51c4aa; }
QPushButton#tinyButton { min-height:12px; padding:1px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QPlainTextEdit {
    background:#0d1821; border:1px solid #405362; border-radius:3px; padding:5px; selection-background-color:#286a72; color:#dce8ee;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color:#52bfae; }
QComboBox::drop-down { border:0px; width:22px; }
QListWidget::item { padding:7px 5px; border-bottom:1px solid #233440; }
QListWidget::item:hover { background:#203441; }
QListWidget::item:selected { background:#24525b; color:white; }
QTabWidget::pane { border:1px solid #344753; }
QTabBar::tab { background:#1e303d; border:1px solid #344753; padding:8px 14px; }
QTabBar::tab:selected { background:#123e44; color:#ccffee; border-bottom:2px solid #49c4ac; }
QProgressBar { background:#080f15; border:1px solid #405262; border-radius:3px; }
QProgressBar::chunk { background:#4bbf9b; border-radius:2px; }
QSplitter::handle { background:#283a46; }
QSplitter::handle:hover { background:#528d96; }
QToolTip { background:#20313d; color:#ebf7fb; border:1px solid #5b7482; padding:5px; }
QFrame#controlStrip { background:#15232e; border:1px solid #3d5362; border-radius:4px; }
QFrame#stripGroup { background:#192936; border:1px solid #3d5260; border-radius:5px; }
QFrame#stripMeter { background:#0a151d; border:1px solid #436273; border-radius:5px; }
QFrame#engineCard { background:#1c3540; border:1px solid #4caf9b; border-radius:4px; }
QLabel#stripTitle { color:#ebf4f7; border-bottom:1px solid #3d5361; padding:7px; font-size:12px; font-weight:bold; }
QLabel#rmsValue { color:#f0f8fc; font-family:Consolas; font-size:28px; font-weight:bold; }
QLabel#miniLevel { font-family:Consolas; font-size:10px; color:#b8d4dc; }
QLabel#engineLed { font-size:18px; color:#60717b; }
QFrame#controlStrip QPushButton { background:#294150; border:1px solid #466272; padding:4px 6px; min-height:21px; font-size:11px; }
QFrame#controlStrip QPushButton:hover { background:#376071; }
QFrame#controlStrip QPushButton:checked { background:#226365; color:#f2fffa; border-color:#5fd1b5; }
QFrame#controlStrip QPushButton:disabled { background:#1b2c36; color:#95a8b4; }
QFrame#controlStrip QPushButton#noiseToggle:checked { background:#bd3344; border-color:#ff6574; color:white; }
QFrame#controlStrip QComboBox, QFrame#controlStrip QSpinBox, QFrame#controlStrip QDoubleSpinBox {
    background:#0d1d29; color:#e0edf4; padding:3px 5px; font-size:11px; border:1px solid #547080;
}
QFrame#controlStrip QComboBox:disabled, QFrame#controlStrip QSpinBox:disabled, QFrame#controlStrip QDoubleSpinBox:disabled {
    background:#1a2c36; color:#879ca8;
}
QFrame#controlStrip QProgressBar { background:#08151c; border:1px solid #385363; }
QFrame#controlStrip QProgressBar::chunk { background:#55cba4; }
QSlider::groove:horizontal { background:#273b47; height:5px; border-radius:2px; }
QSlider::sub-page:horizontal { background:#46a99c; border-radius:2px; }
QSlider::handle:horizontal { background:#d5f0ea; border:1px solid #5cc5b7; width:12px; margin:-5px 0; border-radius:6px; }
QCheckBox::indicator { width:14px; height:14px; }
QFrame#settingsGroup { background:#17242e; border:1px solid #3b505e; border-radius:5px; }
QAbstractItemView { background:#14232e; color:#e0eaf0; selection-background-color:#28545b; selection-color:#ffffff; outline:0; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { background:#1a2933; color:#9aabb6; }
QCheckBox:disabled, QLabel:disabled { color:#94a7b2; }
QMenu::item:disabled { color:#94a7b2; }
QLineEdit { placeholder-text-color:#9aabb6; }
QStatusBar { background:#172630; color:#8ab7bc; }
QScrollBar:vertical { background:#14232d; width:9px; }
QScrollBar::handle:vertical { background:#385461; min-height:24px; border-radius:3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
"""