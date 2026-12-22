#!/bin/bash
# Downloads the CC0 source textures for foliage.py into raw/foliage/ (skips what exists).
cd "$(dirname "$0")/../.." && mkdir -p raw/foliage && cd raw/foliage || exit 1
UA="asset-fetch/1.0"
acg(){ [ -f "$1/$1_2K-PNG_Color.png" ] && return; mkdir -p "$1"; curl -sL -A $UA -o "$1/a.zip" "https://ambientcg.com/get?file=$1_2K-PNG.zip"; unzip -qo "$1/a.zip" -d "$1"; rm -f "$1"/a.zip "$1"/*.{blend,mtlx,tres,usdc} "$1"/*_NormalDX.png "$1"/*_Displacement.png; }
ph(){ mkdir -p "ph_$1"; [ -f "ph_$1/$2" ] || curl -s -A $UA -o "ph_$1/$2" "https://dl.polyhaven.org/file/ph-assets/Models/png/2k/$1/$2"; }
for s in LeafSet029 LeafSet023 LeafSet017 LeafSet014 LeafSet024 LeafSet002 LeafSet026 Foliage001 FlowerSet001 Bark012; do acg $s & done
for p in fern_02 flower_gazania celandine_01; do for m in diff alpha nor_gl; do ph $p ${p}_${m}_2k.png & done; done
ph periwinkle_plant periwinkle_plant_diff_2k.png & ph periwinkle_plant periwinkle_plant_opacity_2k.png &
wait
