# ViaBackwards: 1.12.2 negative-Y compatibility patch

This source patch adds a per-connection vertical coordinate remap in ViaBackwards' 1.17 → 1.16.4 translation layer.

- The remap is enabled only for clients whose negotiated protocol is exactly Minecraft 1.12.2 (protocol 340).
- For a dimension with a negative `min_y`, the bottom 256 blocks are exposed to that client as Y=0..255.
- With the normal Overworld `min_y=-64`: server Y=-64 becomes client Y=0; server Y=-1 becomes client Y=63; server Y=0 becomes client Y=64; server Y=191 becomes client Y=255.
- Chunk sections, light masks, heightmaps, block updates, block entities, player movement, entity absolute positions, digging, placement, sign edits, and common block-position effects are translated in both directions.
- Other client versions are not shifted. Dimensions with `min_y=0` are not shifted.

## Source target

The patch was authored against the ViaBackwards source inspected on 2026-12-01 (upstream commit `88ed476d021809a5e54b1d2450cf7727793fbd7b`). It changes only source files in ViaBackwards.

From that repository's root:

```bash
git apply --check negative-y-1122.patch
git apply negative-y-1122.patch
./gradlew build
```

Install the resulting ViaBackwards build on a staging Paper server with ViaVersion + ViaBackwards first. Do not replace a live plugin until the tests pass.

## Test cases

1. Join with Minecraft 1.12.2 / Forge `14.23.5.2859`.
2. Check player movement at server Y=-64, -1, 0, and 191.
3. Break and place blocks at those levels; check block entities such as chests and signs.
4. Confirm modern clients still see the unmodified world coordinates.
5. Confirm Nether and End with `min_y=0` remain unshifted.

## Verification status and limitations

The unified diff parses (`git apply --numstat` succeeds). I could not apply it to a complete ViaBackwards checkout, run Gradle compilation, or test it against a live Paper server in this environment. Therefore this ZIP is **source code, not a compiled plugin JAR**, and the patch is not yet runtime-verified. Some uncommon position-bearing packets (notably spatial sound/look-target variants) are not included. The old client can only represent 256 vertical blocks, so this mapping deliberately exposes the bottom 256 blocks; higher blocks are outside that client's visible range.
