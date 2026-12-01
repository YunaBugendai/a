# ViaBackwards: 1.12.2 negative-Y compatibility patch

This source patch adds a per-connection vertical coordinate remap in ViaBackwards' 1.17 → 1.16.4 translation layer.

- The remap is enabled only for clients whose negotiated protocol is exactly Minecraft 1.12.2 (protocol 340).
- For a dimension with a negative `min_y`, the bottom 256 blocks are exposed to that client as Y=0..255.
- With the normal Overworld `min_y=-64`: server Y=-64 becomes client Y=0; server Y=-1 becomes client Y=63; server Y=0 becomes client Y=64; server Y=191 becomes client Y=255.
- Chunk sections, light masks, heightmaps, block updates, block entities, player movement, entity absolute positions, digging, placement, sign edits, and common block-position effects are translated in both directions.
- Other client versions are not shifted. Dimensions with `min_y=0` are not shifted.

## Fixes included in the current patch

- The Y offset is stored in `ProtocolStorables1_17` per connection, rather than recalculated from dimension metadata after that metadata has been rewritten.
- The offset is captured from the original current-dimension `min_y` on login and refreshed on respawn, before the legacy dimension metadata is normalized.
- Serverbound packet handlers use `ServerboundPackets1_16_2`, the incoming packet enum for this backwards protocol, rather than the 1.17 server-side enum.

## Source target

The patch targets the ViaBackwards source inspected on 2026-12-01 (upstream commit `88ed476d021809a5e54b1d2450cf7727793fbd7b`). It changes only source files in ViaBackwards.

From the ViaBackwards source root, first place these two files beside `gradlew`:

- `negative-y-1122.patch`
- `apply_compat_patch.py`

Then run:

```bash
python3 apply_compat_patch.py --check negative-y-1122.patch
python3 apply_compat_patch.py negative-y-1122.patch
./gradlew build --no-daemon
```

The helper validates every old source context before changing anything. It intentionally avoids relying on zero-context `git apply` hunks, which can place insertions at the wrong end of a file.

Install the resulting ViaBackwards build on a staging Paper server with ViaVersion + ViaBackwards first. Do not replace a live plugin until the tests pass.

## Test cases

1. Join with Minecraft 1.12.2 / Forge `14.23.5.2859`.
2. Check player movement at server Y=-64, -1, 0, and 191.
3. Break and place blocks at those levels; check block entities such as chests and signs.
4. Confirm modern clients still see the unmodified world coordinates.
5. Confirm Nether and End with `min_y=0` remain unshifted.

## Verification status and limitations

The revised patch's unified-diff hunk counts were checked, but it has **not** been applied to a complete ViaBackwards checkout, compiled with Gradle, or tested against a live Paper server. This repository contains source code only, **not a compiled plugin JAR**. Do not install it on a live server yet. Some uncommon position-bearing packets (notably spatial sound and look-target variants) are not included. A 1.12.2 client can represent only 256 vertical blocks, so this mapping deliberately exposes the bottom 256 blocks; higher blocks are outside that client's visible range.
