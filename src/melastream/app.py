import signal
import sys

from PySide6.QtWidgets import QApplication

from melastream.config import load_config
from melastream.main_window import MainWindow


def run(argv: list[str]) -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QApplication(argv)
    app.setApplicationName("MelaStream")

    config = load_config()
    window = MainWindow(config)
    window.show()

    sys.exit(app.exec())
