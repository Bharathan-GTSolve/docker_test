import os
import sys
from pathlib import Path
from decimal import Decimal
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calculator import QApplication, Calculator, calculate

app = QApplication([])
window = Calculator()
window.show()
app.processEvents()
for expression, expected in [('2+3*4','14'), ('0.1+0.2','0.3'), ('100/4','25'), ('25%','0.25'), ('(2+3)*4','20'), ('-5+3','-2')]:
    assert calculate(expression) == Decimal(expected), expression
try:
    calculate('10/0')
except ZeroDivisionError:
    pass
else:
    raise AssertionError('Division by zero should fail')
window.expression = '12*8'
window.equals()
assert window.expression == '96'
assert window.history_list.count() == 1
window.close()
print('PASS: Original PySide6 GUI, arithmetic and history smoke test', flush=True)
