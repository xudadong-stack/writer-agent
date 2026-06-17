import sys
import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def check_dependencies(requirements_path="requirements.txt"):
    """检查 requirements.txt 中的所有依赖是否已安装且版本正确。

    Returns:
        True if all dependencies are satisfied, False otherwise.
    """
    req_file = Path(requirements_path)
    if not req_file.exists():
        logger.error("依赖文件 %s 不存在", requirements_path)
        print(f"错误: 依赖文件 {requirements_path} 不存在")
        return False

    try:
        from packaging.requirements import Requirement, InvalidRequirement
        from packaging.version import Version
    except ImportError:
        logger.error("packaging 库不可用，无法检查依赖版本")
        print("错误: packaging 库不可用，无法检查依赖版本")
        return False

    from importlib.metadata import distribution, PackageNotFoundError

    all_ok = True
    missing = []
    version_mismatch = []

    with open(req_file, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue

            try:
                req = Requirement(line)
            except InvalidRequirement:
                logger.warning("无法解析依赖行: %s", line)
                continue

            pkg_name = req.name

            try:
                dist = distribution(pkg_name)
                installed_ver = dist.version
            except PackageNotFoundError:
                logger.error("依赖缺失: %s (需要 %s)", pkg_name, req.specifier)
                missing.append((pkg_name, str(req.specifier), line))
                all_ok = False
                continue

            if req.specifier:
                try:
                    v = Version(installed_ver)
                    if v not in req.specifier:
                        logger.error(
                            "依赖版本不匹配: %s (已安装 %s, 需要 %s)",
                            pkg_name, installed_ver, req.specifier
                        )
                        version_mismatch.append((pkg_name, installed_ver, str(req.specifier), line))
                        all_ok = False
                    else:
                        logger.debug("依赖检查通过: %s %s", pkg_name, installed_ver)
                except Exception as e:
                    logger.warning("检查 %s 版本时出错: %s", pkg_name, e)

    if missing:
        print("\n错误: 以下依赖缺失:")
        for name, spec, line in missing:
            print(f"  - {name} (需要 {spec})")
            print(f"    请运行: pip install '{line}'")

    if version_mismatch:
        print("\n错误: 以下依赖版本不匹配:")
        for name, installed, spec, line in version_mismatch:
            print(f"  - {name} (已安装 {installed}, 需要 {spec})")
            print(f"    请运行: pip install '{line}'")

    if not all_ok:
        print("\n请安装/更新所有依赖后重新运行")

    return all_ok
