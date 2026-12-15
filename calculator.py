"""Modern desktop calculator. Requires Python 3.10+ and PySide6."""
import re
from decimal import Decimal, DecimalException, localcontext

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

# A small arithmetic parser: no eval(), no arbitrary Python execution.
TOKEN = re.compile(r'(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|[+\-*/%()]')


def calculate(expression: str) -> Decimal:
    expression = expression.replace('×', '*').replace('÷', '/').replace('−', '-').replace(' ', '')
    if not expression or len(expression) > 120:
        raise ValueError('Invalid expression')
    tokens = TOKEN.findall(expression)
    if ''.join(tokens) != expression:
        raise ValueError('Invalid expression')
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def pop():
        nonlocal pos
        token = peek()
        if token is None:
            raise ValueError('Incomplete expression')
        pos += 1
        return token

    def atom():
        token = pop()
        if token == '(':
            value = addition()
            if pop() != ')':
                raise ValueError('Missing closing parenthesis')
        else:
            if not re.fullmatch(r'(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', token):
                raise ValueError('Expected a number')
            value = Decimal(token)
        while peek() == '%':
            pop()
            value /= 100
        return value

    def unary():
        if peek() in ('+', '-'):
            sign = pop()
            value = unary()
            return -value if sign == '-' else value
        return atom()

    def multiplication():
        value = unary()
        while peek() in ('*', '/'):
            op = pop()
            rhs = unary()
            if op == '/' and rhs == 0:
                raise ZeroDivisionError('Cannot divide by zero')
            value = value * rhs if op == '*' else value / rhs
        return value

    def addition():
        value = multiplication()
        while peek() in ('+', '-'):
            op = pop()
            rhs = multiplication()
            value = value + rhs if op == '+' else value - rhs
        return value

    with localcontext() as ctx:
        ctx.prec = 28
        ctx.Emax = 999
        ctx.Emin = -999
        result = addition()
        if pos != len(tokens) or not result.is_finite():
            raise ValueError('Invalid expression')
        return +result


def format_number(value: Decimal) -> str:
    if not value:
        return '0'
    # Keep all available digits internally; shorten extreme magnitudes only visually.
    value = value.normalize()
    if value.adjusted() > 15 or value.adjusted() < -8:
        return str(value).replace('E', 'e') if 'E' in str(value) else format(value, 'e')
    return format(value, 'f')


STYLE = '''
QWidget#root { background: #11151f; color: #edf2fa; }
QLabel { color: #edf2fa; background: transparent; }
QLabel#brand { font-size: 23px; font-weight: 700; }
QLabel#subtitle, QLabel#hint { color: #8592aa; font-size: 11px; }
QLabel#eyebrow { color: #a6a5ff; font-size: 10px; font-weight: 700; }
QFrame#display { background: #191f2c; border: 1px solid #30394a; border-radius: 20px; }
QLabel#expression { color: #a3afc5; font-size: 15px; }
QLabel#result { color: #f5f7ff; font-weight: 600; }
QLabel#preview { color: #a6a5ff; font-size: 13px; }
QPushButton { border: 1px solid #30394a; border-radius: 15px; color: #edf2fa; background: #202735; font-size: 22px; font-weight: 500; }
QPushButton:hover { background: #303b50; border-color: #586581; }
QPushButton:pressed { background: #39445b; }
QPushButton:focus { border: 1px solid #9e9bff; }
QPushButton[role="utility"] { background: #2b3547; color: #c5d3ee; font-size: 18px; }
QPushButton[role="utility"]:hover { background: #39465c; }
QPushButton[role="operator"] { background: #302d50; border-color: #48446f; color: #d3ceff; font-size: 25px; }
QPushButton[role="operator"]:hover { background: #433e70; }
QPushButton[role="equals"] { background: #a6a1ff; border: 1px solid #b5b1ff; color: #17182b; font-size: 26px; font-weight: 700; }
QPushButton[role="equals"]:hover { background: #c0bcff; }
QPushButton[role="equals"]:pressed { background: #8b85e8; }
QPushButton[role="small"] { background: #202735; color: #bdc9e0; font-size: 12px; border-radius: 10px; padding: 7px 12px; }
QPushButton[role="small"]:hover { background: #303b50; }
QFrame#history { background: #191f2c; border: 1px solid #30394a; border-radius: 18px; }
QListWidget { background: transparent; border: 0; outline: 0; color: #dce4f7; font-size: 13px; }
QListWidget::item { padding: 12px 7px; border-bottom: 1px solid #30394a; }
QListWidget::item:selected { background: #302d50; border-radius: 8px; }
QScrollBar:vertical { background: #191f2c; width: 7px; }
QScrollBar::handle:vertical { background: #47536a; border-radius: 3px; min-height: 20px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
'''


class Calculator(QMainWindow):
    def __init__(self):
        super().__init__()
        self.expression = '0'
        self.previous = ''
        self.finished = False
        self.error = False
        self.setWindowTitle('Nova | Calculator')
        self.setMinimumSize(365, 565)
        self.resize(430, 650)
        self.build_ui()
        self.refresh()
        self.install_shortcuts()

    def make_button(self, label, action, role='number'):
        button = QPushButton(label)
        button.setProperty('role', role)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        button.clicked.connect(lambda checked=False: action())
        return button

    def build_ui(self):
        root = QWidget(objectName='root')
        self.setCentralWidget(root)
        root.setStyleSheet(STYLE)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.setSpacing(16)
        main = QWidget()
        layout = QVBoxLayout(main)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        outer.addWidget(main, 1)

        header = QHBoxLayout()
        brand = QVBoxLayout()
        brand.setSpacing(2)
        brand.addWidget(QLabel('NOVA  /  CALC', objectName='brand'))
        brand.addWidget(QLabel('STANDARD CALCULATOR', objectName='subtitle'))
        header.addLayout(brand, 1)
        history_btn = self.make_button('History', self.toggle_history, 'small')
        history_btn.setFixedHeight(34)
        header.addWidget(history_btn)
        layout.addLayout(header)

        display = QFrame(objectName='display')
        display.setMinimumHeight(150)
        display_layout = QVBoxLayout(display)
        display_layout.setContentsMargins(18, 14, 18, 14)
        display_layout.setSpacing(4)
        top = QHBoxLayout()
        top.addWidget(QLabel('●  CALCULATION', objectName='eyebrow'), 1)
        back = self.make_button('⌫', self.backspace, 'small')
        back.setToolTip('Backspace')
        back.setAccessibleName('Backspace')
        back.setFixedSize(44, 30)
        top.addWidget(back)
        display_layout.addLayout(top)
        self.expression_label = QLabel('', objectName='expression')
        self.expression_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.expression_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        display_layout.addWidget(self.expression_label)
        self.result_label = QLabel('0', objectName='result')
        self.result_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.result_label.setMinimumHeight(58)
        self.result_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.result_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        display_layout.addWidget(self.result_label, 1)
        self.preview_label = QLabel('READY', objectName='preview')
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.preview_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        display_layout.addWidget(self.preview_label)
        layout.addWidget(display)

        grid = QGridLayout()
        grid.setSpacing(9)
        for index in range(4):
            grid.setColumnStretch(index, 1)
        for index in range(5):
            grid.setRowStretch(index, 1)
        keys = [
            [('AC', self.clear, 'utility'), ('±', self.toggle_sign, 'utility'), ('%', lambda: self.enter('%'), 'utility'), ('÷', lambda: self.enter('/'), 'operator')],
            [('7', '7', 'number'), ('8', '8', 'number'), ('9', '9', 'number'), ('×', '*', 'operator')],
            [('4', '4', 'number'), ('5', '5', 'number'), ('6', '6', 'number'), ('−', '-', 'operator')],
            [('1', '1', 'number'), ('2', '2', 'number'), ('3', '3', 'number'), ('+', '+', 'operator')],
            [('0', '0', 'number'), ('00', '00', 'number'), ('.', '.', 'number'), ('=', self.equals, 'equals')],
        ]
        for r, row in enumerate(keys):
            for c, (label, action, role) in enumerate(row):
                callback = action if callable(action) else lambda val=action: self.enter(val)
                button = self.make_button(label, callback, role)
                button.setMinimumHeight(48)
                grid.addWidget(button, r, c)
        layout.addLayout(grid, 1)
        hint = QLabel('KEYBOARD ENABLED  •  ENTER =  •  ESC = AC', objectName='hint')
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)

        self.history_panel = QFrame(objectName='history')
        self.history_panel.setFixedWidth(235)
        history_layout = QVBoxLayout(self.history_panel)
        history_layout.setContentsMargins(14, 14, 14, 14)
        history_title = QLabel('History')
        history_title.setStyleSheet('font-size: 19px; font-weight: 700;')
        history_layout.addWidget(history_title)
        history_layout.addWidget(QLabel('Double-click to reuse a result', objectName='subtitle'))
        self.history_list = QListWidget()
        self.history_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.history_list.itemDoubleClicked.connect(self.restore_result)
        history_layout.addWidget(self.history_list, 1)
        self.clear_history_btn = self.make_button('Clear history', self.history_list.clear, 'small')
        self.clear_history_btn.setFixedHeight(36)
        history_layout.addWidget(self.clear_history_btn)
        outer.addWidget(self.history_panel)
        self.history_panel.hide()

    @staticmethod
    def pretty(text):
        return text.replace('*', '×').replace('/', '÷').replace('-', '−')

    def refresh(self):
        text = 'Error' if self.error else self.pretty(self.expression)
        self.result_label.setText(text)
        self.result_label.setToolTip(text)
        self.expression_label.setText(self.previous)
        self.expression_label.setToolTip(self.previous)
        if not self.error:
            preview = 'RESULT' if self.finished else 'READY'
            if not self.finished:
                try:
                    computed = format_number(calculate(self.expression))
                    if computed != self.expression:
                        preview = '= ' + self.pretty(computed)
                except (ValueError, DecimalException, ZeroDivisionError):
                    pass
            self.preview_label.setText(preview)
        self.fit_display()

    def fit_display(self):
        if not hasattr(self, 'result_label'):
            return
        label = self.result_label
        font = QFont(label.font())
        available = max(100, label.width() - 6)
        from PySide6.QtGui import QFontMetrics
        for size in range(40, 13, -1):
            font.setPointSize(size)
            if QFontMetrics(font).horizontalAdvance(label.text()) <= available:
                break
        label.setFont(font)
        # For unusually long expressions show the end; full text remains selectable via copy shortcut.
        full = 'Error' if self.error else self.pretty(self.expression)
        label.setText(QFontMetrics(font).elidedText(full, Qt.TextElideMode.ElideLeft, available))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'result_label'):
            self.refresh()

    def clear(self):
        self.expression, self.previous = '0', ''
        self.finished = self.error = False
        self.refresh()

    def enter(self, value):
        if self.error:
            self.clear()
        is_digit = value.isdigit()
        if self.finished:
            self.previous = ''
            if is_digit or value in ('.', '('):
                self.expression = '0'
            self.finished = False
        e = self.expression
        if len(e) + len(value) > 120:
            return
        if is_digit:
            if e.endswith((')', '%')):
                return
            # Remove a redundant leading zero in the current operand.
            match = re.search(r'(?<![\d.])0$', e)
            if match and (match.start() == 0 or e[match.start()-1] in '+-*/('):
                e = e[:-1]
                value = value.lstrip('0') or '0'
            e += value
        elif value == '.':
            if e.endswith((')', '%')):
                return
            current = re.search(r'(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$', e)
            if current and ('.' in current.group() or 'e' in current.group().lower()):
                return
            e += '.' if e[-1:].isdigit() else '0.'
        elif value in '+-*/':
            if e.endswith(('(',)):
                if value not in '+-':
                    return
            elif e[-1:] in '+-*/':
                if value == '-' and e[-1:] in '*/':
                    e += value
                    self.expression = e
                    self.refresh()
                    return
                e = re.sub(r'[+\-*/]+$', '', e)
                if not e:
                    e = '0'
            e += value
        elif value == '%':
            if not (e[-1:].isdigit() or e.endswith((')', '.'))):
                return
            e += '%'
        elif value == '(':
            if e == '0':
                e = ''
            elif e[-1:] not in '+-*/(':
                e += '*'
            e += '('
        elif value == ')':
            if e.count('(') <= e.count(')') or e[-1:] in '+-*/(':
                return
            e += ')'
        self.expression = e
        self.refresh()

    def backspace(self):
        if self.error:
            self.clear()
            return
        self.finished = False
        self.previous = ''
        self.expression = self.expression[:-1] or '0'
        self.refresh()

    def toggle_sign(self):
        if self.error:
            self.clear()
            return
        self.finished = False
        self.previous = ''
        e = self.expression
        match = re.search(r'(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?%?$', e)
        if match:
            start = match.start()
            if start > 0 and e[start-1] == '-' and (start == 1 or e[start-2] in '+-*/('):
                e = e[:start-1] + e[start:]
            else:
                e = e[:start] + '-' + e[start:]
            self.expression = e
        elif e[-1:] in '+-*/(':
            self.expression += '-'
        self.refresh()

    def equals(self):
        if self.error or self.finished:
            return
        original = self.expression
        try:
            result = format_number(calculate(original))
        except ZeroDivisionError:
            self.previous = self.pretty(original)
            self.error = True
            self.preview_label.setText('Cannot divide by zero')
            self.refresh()
            return
        except (ValueError, DecimalException):
            self.previous = self.pretty(original)
            self.error = True
            self.preview_label.setText('Invalid expression or number out of range')
            self.refresh()
            return
        self.previous = self.pretty(original) + ' ='
        self.expression = result
        self.finished = True
        item = QListWidgetItem(self.pretty(original) + ' =\n' + self.pretty(result))
        item.setData(Qt.ItemDataRole.UserRole, result)
        item.setSizeHint(QSize(0, 65))
        self.history_list.insertItem(0, item)
        if self.history_list.count() > 100:
            self.history_list.takeItem(100)
        self.refresh()

    def restore_result(self, item):
        self.expression = item.data(Qt.ItemDataRole.UserRole)
        self.previous = 'FROM HISTORY'
        self.error = False
        self.finished = True
        self.refresh()

    def toggle_history(self):
        visible = self.history_panel.isVisible()
        self.history_panel.setVisible(not visible)
        self.setMinimumWidth(365 if visible else 616)
        self.resize(max(365, self.width() + (-251 if visible else 251)), self.height())

    def install_shortcuts(self):
        self.shortcuts = []
        bindings = {'Return': self.equals, 'Enter': self.equals, 'Escape': self.clear,
                    'Backspace': self.backspace, 'Delete': self.clear,
                    'Ctrl+C': lambda: QApplication.clipboard().setText(self.expression if not self.error else ''),
                    'Ctrl+H': self.toggle_history}
        for value in '0123456789.+-*/%()':
            bindings[value] = lambda v=value: self.enter(v)
        bindings['='] = self.equals
        for key, callback in bindings.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)


if __name__ == '__main__':
    import sys
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setFont(QFont('Segoe UI', 10))
    window = Calculator()
    window.show()
    sys.exit(app.exec())
