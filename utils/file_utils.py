import os
import json
from pathlib import Path


def ensure_dir(path):
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


def read_json(path):
    if Path(path).exists():
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None


def write_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_project_dirs():
    return ["memory", "creative_core", "volumes", "chapters", "outline",
            "characters", "worldbuilding", "notes", "exports", "backups", "versions"]


def list_projects():
    project_dir = Path("projects")
    if not project_dir.exists():
        return []
    projects = []
    for d in project_dir.iterdir():
        if d.is_dir() and (d / "project_manifest.json").exists():
            manifest = read_json(d / "project_manifest.json")
            name = manifest.get("project_name", d.name) if manifest else d.name
            projects.append({"dir": d.name, "name": name})
    return sorted(projects, key=lambda p: p["dir"])


def init_project(project_path):
    p = Path(project_path)
    for d in get_project_dirs():
        (p / d).mkdir(parents=True, exist_ok=True)
