"""
TripoSR Food 3D & 360° Rotation Generator
Uses https://github.com/VAST-AI-Research/TripoSR with --bake-texture
so every dish gets sharp 2D-photo UV textures (instead of dim vertex colors)
and exports self-contained .glb files for FoodModelViewer3D.tsx.

Recommended environment: Google Colab (T4 / L4 / A100 GPU).
Usage in Colab:
  1. !git clone https://github.com/VAST-AI-Research/TripoSR.git
  2. !pip install -r TripoSR/requirements.txt trimesh pillow requests
  3. !python triposr_colab_360.py --initial-data initialData.ts --out-dir ./output_glb --limit 5
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

import requests


def extract_menu_items(initial_data_path: Path) -> List[Tuple[str, str, str]]:
    """Extract (id, name, image_url) tuples from frontend/src/data/initialData.ts."""
    text = initial_data_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"id:\s*'(item-\d+)'.*?name:\s*'([^']+)'.*?image:\s*'([^']+)'",
        re.DOTALL,
    )
    return pattern.findall(text)


def download_image(url: str, dest: Path) -> bool:
    try:
        resp = requests.get(url, timeout=20)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        return True
    except Exception as exc:
        print(f"[WARN] Failed to download {url}: {exc}")
        return False


def convert_obj_to_glb(obj_path: Path, glb_path: Path) -> bool:
    """Convert TripoSR baked mesh.obj (+ texture.png) into a single textured .glb."""
    try:
        import trimesh

        scene_or_mesh = trimesh.load(str(obj_path), process=False)
        glb_bytes = scene_or_mesh.export(file_type="glb")
        glb_path.write_bytes(glb_bytes)
        return True
    except Exception as exc:
        print(f"[ERROR] GLB export failed for {obj_path}: {exc}")
        return False


def run_triposr(
    triposr_dir: Path,
    image_path: Path,
    work_dir: Path,
    bake_texture: bool = True,
    texture_resolution: int = 1024,
    render_360: bool = False,
) -> Path | None:
    cmd = [
        sys.executable,
        str(triposr_dir / "run.py"),
        str(image_path),
        "--output-dir",
        str(work_dir),
    ]
    if bake_texture:
        cmd.extend(["--bake-texture", "--texture-resolution", str(texture_resolution)])
    if render_360:
        cmd.append("--render")

    print(f"[INFO] Running: {' '.join(cmd)}")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        print(f"[ERROR] TripoSR exited with code {res.returncode} for {image_path.name}")
        return None

    # TripoSR writes to <work_dir>/0/mesh.obj
    obj_file = work_dir / "0" / "mesh.obj"
    return obj_file if obj_file.exists() else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate textured 3D GLBs with TripoSR")
    parser.add_argument("--triposr-dir", type=Path, default=Path("TripoSR"))
    parser.add_argument("--initial-data", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("output_glb"))
    parser.add_argument("--limit", type=int, default=0, help="0 = process all items")
    parser.add_argument("--texture-resolution", type=int, default=1024)
    parser.add_argument("--render-360", action="store_true", help="Also render 360° turntable frames")
    args = parser.parse_args()

    if not args.triposr_dir.exists():
        raise FileNotFoundError(
            f"TripoSR repo not found at {args.triposr_dir}. "
            "Clone it first: git clone https://github.com/VAST-AI-Research/TripoSR.git"
        )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = args.out_dir / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    items = extract_menu_items(args.initial_data)
    if args.limit > 0:
        items = items[: args.limit]

    print(f"[INFO] Found {len(items)} menu items to convert with TripoSR.")

    for item_id, name, image_url in items:
        print(f"\n=== Processing {item_id}: {name} ===")
        img_path = tmp_dir / f"{item_id}.jpg"
        if not download_image(image_url, img_path):
            continue

        item_work_dir = tmp_dir / item_id
        item_work_dir.mkdir(parents=True, exist_ok=True)

        obj_path = run_triposr(
            triposr_dir=args.triposr_dir,
            image_path=img_path,
            work_dir=item_work_dir,
            bake_texture=True,
            texture_resolution=args.texture_resolution,
            render_360=args.render_360,
        )
        if not obj_path:
            continue

        glb_out = args.out_dir / f"{item_id}.glb"
        if convert_obj_to_glb(obj_path, glb_out):
            print(f"[OK] Saved textured GLB -> {glb_out}")


if __name__ == "__main__":
    main()

