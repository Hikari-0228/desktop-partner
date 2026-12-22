"""程式的入口：在終端機執行 `python main.py` 就會啟動桌寵。"""

import sys

from partner.app import main

if __name__ == "__main__":
    sys.exit(main())
