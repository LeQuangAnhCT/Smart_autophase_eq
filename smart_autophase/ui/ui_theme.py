"""Original dark analysis-workstation theme for Smart AutoPhase EQ.

The visual language is inspired by professional audio measurement workstations.
No proprietary graphics or brand assets are included.
"""
import pyqtgraph as pg

PALETTE = {
    "canvas": "#121212",
    "grid": "#414141",
    "axis": "#bdbdbd",
    "text": "#e5e5e5",
    "accent": "#66b79c",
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
QWidget { background:#202020; color:#e5e5e5; font-family:'Segoe UI'; font-size:12px; }
QMainWindow { background:#1b1b1b; }
QMenuBar { background:#242424; border-bottom:1px solid #393939; padding:3px; }
QMenuBar::item { background:transparent; padding:6px 12px; }
QMenuBar::item:selected { background:#363636; }
QMenu { background:#262626; border:1px solid #494949; padding:4px; }
QMenu::item { padding:6px 22px; }
QMenu::item:selected { background:#3d3d3d; }
QFrame#panel { background:#222222; border:1px solid #383838; border-radius:3px; }
QFrame#plotPanel { background:#121212; border:1px solid #404040; border-radius:3px; }
QLabel { background:transparent; }
QLabel#plotTitle { background:#202020; color:#eeeeee; font-weight:600; padding:6px 11px; font-size:12px; border-bottom:1px solid #3c3c3c; }
QComboBox#plotSmoothing { background:#292929; border:1px solid #505050; padding:3px 8px; min-height:19px; }
QLabel#heading { background:transparent; color:#d2d2d2; padding:7px 9px; font-size:11px; font-weight:700; }
QLabel#muted { color:#b8b8b8; font-size:11px; }
QLabel#level { color:#7adbc0; font-family:Consolas; font-size:11px; }
QLabel#cursor { background:#181818; border:1px solid #414141; color:#dedede; font-family:'Segoe UI'; font-size:14px; padding:8px 11px; border-radius:3px; }
QPushButton { background:#303030; border:1px solid #494949; border-radius:2px; padding:4px 9px; min-height:22px; color:#eeeeee; }
QPushButton:hover { background:#3c3c3c; border-color:#747474; }
QPushButton:pressed { background:#424242; border-color:#a0a0a0; }
QPushButton:checked { background:#484848; border-color:#888888; color:#ffffff; }
QPushButton:disabled { background:#252525; color:#999999; border-color:#303030; }
QPushButton#accent { background:#dadada; border-color:#dadada; color:#202020; font-weight:600; }
QPushButton#accent:hover { background:#f2f2f2; }
QPushButton#transport { font-weight:600; font-size:12px; min-height:25px; }
QPushButton#noiseToggle:checked { background:#ad3445; border-color:#ef6b7b; color:white; }
QPushButton#modeButton:checked { background:#484848; border-color:#888888; }
QPushButton:focus { border-color:#b6b6b6; }
QPushButton#accent:disabled { background:#292929; color:#999999; border-color:#353535; }
QPushButton#transport:disabled { background:#252525; color:#999999; border-color:#303030; }
QPushButton#toolbarTab { background:transparent; border:1px solid transparent; border-radius:0; padding:5px 12px; }
QPushButton#toolbarTab:hover { background:#303030; }
QPushButton#toolbarTab:checked { background:#303030; border-bottom:2px solid #dddddd; color:#ffffff; }
QPushButton#tinyButton { min-height:12px; padding:1px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QPlainTextEdit {
    background:#191919; border:1px solid #494949; border-radius:3px; padding:5px; selection-background-color:#4d4d4d; color:#eeeeee;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color:#aaaaaa; }
QComboBox::drop-down { border:0px; width:22px; }
QListWidget::item { padding:7px 5px; border-bottom:1px solid #333333; }
QListWidget::item:hover { background:#303030; }
QListWidget::item:selected { background:#484848; color:white; }
QTabWidget::pane { border:1px solid #404040; }
QTabBar::tab { background:#282828; border:1px solid #404040; padding:8px 14px; }
QTabBar::tab:selected { background:#414141; color:#ffffff; border-bottom:2px solid #dddddd; }
QProgressBar { background:#191919; border:1px solid #494949; border-radius:3px; }
QProgressBar::chunk { background:#4bbf9b; border-radius:2px; }
QSplitter::handle { background:#333333; }
QSplitter::handle:hover { background:#666666; }
QToolTip { background:#333333; color:#eeeeee; border:1px solid #666666; padding:5px; }
QFrame#controlStrip { background:#222222; border:1px solid #383838; border-radius:4px; }
QFrame#stripGroup { background:#222222; border:0; border-radius:3px; }
QFrame#stripMeter { background:#191919; border:1px solid #444444; border-radius:3px; }
QFrame#engineCard { background:#292929; border:1px solid #505050; border-radius:4px; }
QLabel#stripTitle { color:#eeeeee; border-bottom:1px solid #414141; padding:7px; font-size:12px; font-weight:bold; }
QLabel#rmsValue { color:#f5f5f5; font-family:Consolas; font-size:28px; font-weight:bold; }
QLabel#miniLevel { font-family:Consolas; font-size:10px; color:#c8c8c8; }
QLabel#engineLed { font-size:18px; color:#888888; }
QFrame#controlStrip QPushButton { padding:4px 6px; min-height:22px; font-size:12px; }
QFrame#controlStrip QPushButton#noiseToggle:checked { background:#bd3344; border-color:#ff6574; color:white; }
QFrame#controlStrip QComboBox, QFrame#controlStrip QSpinBox, QFrame#controlStrip QDoubleSpinBox {
    background:#191919; color:#eeeeee; padding:3px 5px; font-size:11px; border:1px solid #505050;
}
QFrame#controlStrip QComboBox:disabled, QFrame#controlStrip QSpinBox:disabled, QFrame#controlStrip QDoubleSpinBox:disabled {
    background:#242424; color:#999999;
}
QFrame#controlStrip QProgressBar { background:#171717; border:1px solid #414141; }
QFrame#controlStrip QProgressBar::chunk { background:#55cba4; }
QSlider::groove:horizontal { background:#404040; height:5px; border-radius:2px; }
QSlider::sub-page:horizontal { background:#aaaaaa; border-radius:2px; }
QSlider::handle:horizontal { background:#eeeeee; border:1px solid #aaaaaa; width:12px; margin:-5px 0; border-radius:6px; }
QCheckBox::indicator { width:15px; height:15px; border:1px solid #888888; border-radius:2px; background:#191919; }
QCheckBox::indicator:checked { background:#66b79c; border:2px solid #dddddd; }
QCheckBox::indicator:disabled { border-color:#555555; }
QFrame#settingsGroup { background:#242424; border:1px solid #414141; border-radius:3px; }
QAbstractItemView { background:#252525; color:#eeeeee; selection-background-color:#484848; selection-color:#ffffff; outline:0; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { background:#252525; color:#999999; }
QCheckBox:disabled, QLabel:disabled { color:#999999; }
QMenu::item:disabled { color:#999999; }
QLineEdit { placeholder-text-color:#999999; }
QStatusBar { background:#242424; color:#c0c0c0; }
QScrollBar:vertical { background:#222222; width:9px; }
QScrollBar::handle:vertical { background:#525252; min-height:24px; border-radius:3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
"""