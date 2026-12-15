"""Run the unchanged calculator with a Qt event-loop heartbeat."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calculator import QApplication, Calculator, QFont
from PySide6.QtCore import QTimer

app = QApplication(sys.argv)
app.setStyle('Fusion')
app.setFont(QFont('Segoe UI', 10))
window = Calculator()
window.show()
area = app.primaryScreen().availableGeometry()
window.move(area.center() - window.rect().center())
window.activateWindow()
window.raise_()
heartbeat = Path(os.environ['GUI_HEARTBEAT'])

def pulse():
    tmp = heartbeat.with_suffix('.tmp')
    tmp.write_text(str(time.monotonic()), encoding='ascii')
    tmp.replace(heartbeat)

# A timestamp is produced only when the actual GUI event loop runs.
timer = QTimer(window)
timer.timeout.connect(pulse)
timer.start(2000)
QTimer.singleShot(0, pulse)
print('[GUI] Original calculator shown; entering Qt event loop', flush=True)
sys.exit(app.exec())
