"""在背景執行緒做耗時的工作。

視窗程式只有一個主執行緒負責畫面，如果在裡面等網路或轉檔，整個視窗會卡住。
所以把工作丟到 QThread，完成後用 Signal（訊號）通知主執行緒更新畫面。
"""

from PySide6.QtCore import QThread, Signal

_running = set()  # 保留參照，避免執行到一半被 Python 回收


class Worker(QThread):
    progress = Signal(object)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, job):
        """job 是一個函式，會收到這個 Worker，可以用它回報進度或檢查是否被取消。"""
        super().__init__()
        self.job = job
        _running.add(self)
        self.finished.connect(lambda: _running.discard(self))

    def run(self):
        try:
            result = self.job(self)
        except Exception as error:
            self.failed.emit(str(error) or type(error).__name__)
        else:
            self.succeeded.emit(result)


def wait_all():
    """程式結束前，等背景工作收尾。"""
    for worker in list(_running):
        worker.requestInterruption()
        worker.wait(3000)
