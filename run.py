import os
import sys

local_libs = os.path.join(os.path.dirname(__file__), "libs")
if os.path.isdir(local_libs):
    sys.path.insert(0, local_libs)

from dotenv import load_dotenv
from utils.logger import setup_logging


def main():
    from utils.dependency_checker import check_dependencies
    if not check_dependencies():
        sys.exit(1)

    load_dotenv()
    setup_logging()

    if not os.getenv("OPENAI_API_KEY"):
        print("错误: 请在 .env 文件中设置 OPENAI_API_KEY")
        print("参考 .env.example 文件")
        sys.exit(1)

    try:
        from app.novelist_app import NovelistApp
    except ImportError as e:
        print(f"导入GUI模块失败: {e}")
        print("请确保已安装依赖: pip install customtkinter pillow")
        sys.exit(1)

    app = NovelistApp()
    app.mainloop()


if __name__ == "__main__":
    main()
