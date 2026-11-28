from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout,
    QStackedWidget, QMainWindow
)
import faulthandler
import signal
import sys

# Diagnóstico: si la app se congela, "kill -USR1 <pid>" escribe en el registro
# en qué línea está cada hilo.
faulthandler.enable()
if hasattr(signal, "SIGUSR1"):
    faulthandler.register(signal.SIGUSR1, all_threads=True)
from controllers.main_controller import MainController
from screens import routes
from screens.menu_screen import MenuScreen
from screens.settings_screen import SettingScreen
from screens.capture_screen import CaptureScreen
from screens.feeling_screen import FeelingScreen
from screens.result_screen import ResultScreen
from screens.loading_screen import LoadingScreen
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.controller = MainController()
        self.setWindowTitle("RobotUPS")
        self.setMinimumSize(800, 300)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout()
        central_widget.setLayout(main_layout)

        #contenedor de vistas
        self.stack = QStackedWidget()
        self.settings_view = SettingScreen(stacked_widget=self.stack,controller=self.controller)
        self.menu_view = MenuScreen(stacked_widget=self.stack,controller=self.controller)
        self.feeling_view = FeelingScreen(stacked_widget=self.stack,controller=self.controller)
        self.capture_view = CaptureScreen(stacked_widget=self.stack,controller=self.controller)
        self.loading_view = LoadingScreen(stacked_widget=self.stack,controller=self.controller)
        self.result_view = ResultScreen(stacked_widget=self.stack,controller=self.controller)


        # El orden debe coincidir con screens/routes.py
        self.stack.addWidget(self.settings_view)  # routes.SETTINGS
        self.stack.addWidget(self.menu_view)      # routes.MENU
        self.stack.addWidget(self.feeling_view)   # routes.FEELING
        self.stack.addWidget(self.capture_view)   # routes.CAPTURE
        self.stack.addWidget(self.loading_view)   # routes.LOADING
        self.stack.addWidget(self.result_view)    # routes.RESULT
        self.stack.currentChanged.connect(self.on_view_changed)
        self.stack.setCurrentIndex(routes.MENU)
        
        main_layout.addWidget(self.stack)

        self.setStyleSheet(self.get_stylesheet())
    
    def get_stylesheet(self):
         return """
        QWidget {
            background-color: #FFF6EC;
            font-family: "Nunito", "Segoe UI", "Noto Sans", sans-serif;
            font-size: 14px;
        }

        #titleLabel {
            font-size: 24px;
            color: #212121;
        }
        """
    def on_view_changed(self, index):
        if index == routes.LOADING:
            self.loading_view.process_data()

        
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.showFullScreen()
    sys.exit(app.exec())