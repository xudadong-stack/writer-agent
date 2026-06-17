import json
import logging
from pathlib import Path

from tools.name_generator import NameGenerator
from tools.description_generator import DescriptionGenerator
from tools.common_descriptions import CommonDescriptions
from tools.plot_tropes import PlotTropes
from tools.character_archetypes import CharacterArchetypes
from tools.historical_figures import HistoricalFigures
from tools.dynasty_features import DynastyFeatures
from tools.cultivation_artifacts import CultivationArtifacts
from tools.martial_arts_manuals import MartialArtsManuals
from tools.miraculous_pills import MiraculousPills
from tools.sect_names import SectNames
from tools.eastern_weapons import EasternWeapons
from tools.western_weapons import WesternWeapons
from tools.fantasy_magic import FantasyMagic
from tools.mythical_beasts import MythicalBeasts
from tools.natural_treasures import NaturalTreasures
from tools.ancient_costumes import AncientCostumes
from tools.dharma_names import DharmaNames
from tools.country_names import CountryNames
from tools.eastern_place_names import EasternPlaceNames
from tools.western_place_names import WesternPlaceNames
from tools.eastern_person_names import EasternPersonNames
from tools.western_person_names import WesternPersonNames
from tools.acrostic_poem import AcrosticPoem

logger = logging.getLogger(__name__)

_CLASS_MAP = {
    "NameGenerator": NameGenerator,
    "DescriptionGenerator": DescriptionGenerator,
    "CommonDescriptions": CommonDescriptions,
    "PlotTropes": PlotTropes,
    "CharacterArchetypes": CharacterArchetypes,
    "HistoricalFigures": HistoricalFigures,
    "DynastyFeatures": DynastyFeatures,
    "CultivationArtifacts": CultivationArtifacts,
    "MartialArtsManuals": MartialArtsManuals,
    "MiraculousPills": MiraculousPills,
    "SectNames": SectNames,
    "EasternWeapons": EasternWeapons,
    "WesternWeapons": WesternWeapons,
    "FantasyMagic": FantasyMagic,
    "MythicalBeasts": MythicalBeasts,
    "NaturalTreasures": NaturalTreasures,
    "AncientCostumes": AncientCostumes,
    "DharmaNames": DharmaNames,
    "CountryNames": CountryNames,
    "EasternPlaceNames": EasternPlaceNames,
    "WesternPlaceNames": WesternPlaceNames,
    "EasternPersonNames": EasternPersonNames,
    "WesternPersonNames": WesternPersonNames,
    "AcrosticPoem": AcrosticPoem,
}


def load_tool_categories():
    """从 tool_presets.json 加载工具定义，
    并将 class 名字符串替换为对应的 Python 类。"""
    path = Path(__file__).parent / "tool_presets.json"
    if not path.exists():
        logger.warning("tool_presets.json 不存在，使用空配置")
        return {}

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    categories = data.get("categories", {})
    result = {}
    for cat_name, tools in categories.items():
        resolved = []
        for tool in tools:
            class_name = tool.get("class", "")
            cls = _CLASS_MAP.get(class_name)
            if cls is None:
                logger.warning(f"未知工具类: {class_name}，跳过")
                continue
            resolved.append({
                "label": tool["label"],
                "class": cls,
                "params": tool.get("params", []),
            })
        result[cat_name] = resolved
    return result
