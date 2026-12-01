# Stroke samples, schema 1

UTF-8, LF, no CR.

```
schema=1
x,y,pressure,tilt_x_deg,tilt_y_deg,rotation_deg
```

`pressure` is 0 to 1, the same scale as a tablet raw value divided by 1024. The three angle fields may be omitted and then read as 0. Values must be finite. An empty file, a bad schema, or a pressure outside 0..=1 is an error.

Tiles are 256 by 256 RGBA8, the size named in the node 2.1 plan. This crate does not link that crate. The constant is `TILE` in `src/tiles.rs`.
