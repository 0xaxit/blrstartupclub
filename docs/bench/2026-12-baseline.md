# Bench baseline-worker 2026-12-20T20:47:02.962Z

Chromium 161.0.8219.4, viewport 1366x768 at DPR 1, 20 s per view. GPU: ANGLE (Apple, ANGLE Metal Renderer: Apple M3 Pro, Unspecified Version)

## Load

First interactive frame: first frame after the district layer is in. Bytes are over the wire, up to layers-ready.

| preset | CPU | first interactive frame ms | all layers ms | long tasks | MB total | JS MB | GLB MB | images MB | audio files |
| --- | --- | --: | --: | --: | --: | --: | --: | --: | --: |
| low | 1x | 4194.8 | 7852.3 | 7 (max 232 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| medium | 1x | 4054.2 | 9018.4 | 4 (max 242 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| high | 1x | 7930.1 | 12417.7 | 4 (max 426 ms) | 15.3 | 0.8 | 12.7 | 1.6 | 0 |
| ultra | 1x | 4181.5 | 7542.4 | 7 (max 224 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| low | 4x | 4723.6 | 10245.5 | 16 (max 310 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| medium | 4x | 4648.3 | 12084.8 | 15 (max 321 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| high | 4x | 4684.0 | 11198.3 | 14 (max 426 ms) | 17.9 | 0.8 | 15.3 | 1.6 | 0 |
| ultra | 4x | 4843.3 | 11090.2 | 21 (max 367 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |

## Map overview (slow orbit)

| preset | CPU | p50 ms | p95 ms | p99 ms | >50 ms frames | long tasks | main ms/frame | render CPU ms | draw calls | triangles | textures MB | heap MB |
| --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| low | 1x | 16.7 | 16.7 | 16.8 | 0 | 0 (0 ms) | 8.1 | 7.3 | 1,830 | 4,961,736 | 719.4 | 94.9 |
| medium | 1x | 16.7 | 33.3 | 49.9 | 7 | 7 (557 ms) | 9.0 | 8.2 | 1,961 | 5,564,316 | 719.4 | 63.7 |
| high | 1x | 33.3 | 33.4 | 50.1 | 8 | 0 (0 ms) | 9.9 | 8.8 | 2,143 | 6,018,922 | 719.4 | 94.4 |
| ultra | 1x | 33.3 | 50.1 | 66.7 | 41 | 1 (77 ms) | 10.5 | 9.2 | 2,212 | 6,301,543 | 719.4 | 66.2 |
| low | 4x | 33.4 | 50.1 | 83.3 | 49 | 13 (993 ms) | 34.2 | 30.2 | 1,827 | 4,962,064 | 719.4 | 80.6 |
| medium | 4x | 33.4 | 50.1 | 116.7 | 38 | 24 (1,695 ms) | 39.7 | 35.3 | 2,126 | 6,170,422 | 719.4 | 64.7 |
| high | 4x | 50.0 | 83.3 | 133.4 | 163 | 136 (8,846 ms) | 52.1 | 45.5 | 2,402 | 6,892,147 | 719.4 | 84.5 |
| ultra | 4x | 50.1 | 66.8 | 83.4 | 184 | 48 (2,812 ms) | 44.8 | 39.5 | 2,443 | 7,053,587 | 719.4 | 95.6 |

## Explore (scripted walk on 100 Feet Road)

| preset | CPU | p50 ms | p95 ms | p99 ms | >50 ms frames | long tasks | main ms/frame | render CPU ms | draw calls | triangles | textures MB | heap MB |
| --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| low | 1x | 16.7 | 16.7 | 16.8 | 0 | 0 (0 ms) | 6.8 | 5.7 | 1,423 | 2,065,805 | 593.9 | 107.4 |
| medium | 1x | 16.7 | 33.3 | 33.4 | 1 | 1 (50 ms) | 9.6 | 8.4 | 2,121 | 3,309,110 | 593.9 | 106.7 |
| high | 1x | 33.3 | 50.1 | 66.7 | 36 | 2 (188 ms) | 12.0 | 10.5 | 2,677 | 4,712,374 | 593.9 | 116.4 |
| ultra | 1x | 33.4 | 66.6 | 66.8 | 50 | 0 (0 ms) | 12.8 | 11.1 | 2,984 | 5,888,492 | 593.9 | 93.7 |
| low | 4x | 33.3 | 33.4 | 50.0 | 4 | 3 (184 ms) | 28.2 | 23.5 | 1,415 | 2,042,709 | 593.9 | 82.3 |
| medium | 4x | 50.0 | 83.3 | 133.4 | 126 | 168 (10,572 ms) | 54.7 | 45.2 | 2,467 | 3,997,334 | 593.9 | 90.8 |
| high | 4x | 66.7 | 116.6 | 166.6 | 230 | 289 (19,073 ms) | 70.1 | 57.5 | 3,138 | 5,738,339 | 593.9 | 103.8 |
| ultra | 4x | 66.7 | 83.4 | 116.6 | 246 | 301 (18,625 ms) | 65.2 | 55.3 | 3,353 | 6,890,443 | 593.9 | 86.2 |

## Traffic worker in Explore (end of walk)

| preset | CPU | vehicle target | vehicles | pedestrians | worker ms/step |
| ------ | --- | -------------: | -------: | ----------: | -------------: |
| low    | 1x  |             59 |       37 |          21 |            0.3 |
| medium | 1x  |             91 |       39 |          32 |            0.3 |
| high   | 1x  |            130 |       85 |          46 |            0.3 |
| ultra  | 1x  |            156 |      101 |          55 |            1.1 |
| low    | 4x  |             59 |       27 |          21 |            0.2 |
| medium | 4x  |             91 |       47 |          32 |            0.9 |
| high   | 4x  |            130 |       90 |          46 |            0.8 |
| ultra  | 4x  |            156 |      112 |          55 |            0.7 |
