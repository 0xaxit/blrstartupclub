# Bench after-worker 2026-12-20T20:56:13.482Z

Chromium 161.0.8219.4, viewport 1366x768 at DPR 1, 20 s per view. GPU: ANGLE (Apple, ANGLE Metal Renderer: Apple M3 Pro, Unspecified Version)

## Load

First interactive frame: first frame after the district layer is in. Bytes are over the wire, up to layers-ready.

| preset | CPU | first interactive frame ms | all layers ms | long tasks | MB total | JS MB | GLB MB | images MB | audio files |
| --- | --- | --: | --: | --: | --: | --: | --: | --: | --: |
| low | 1x | 5599.9 | 12943.8 | 5 (max 220 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| medium | 1x | 5320.0 | 9417.3 | 4 (max 255 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| high | 1x | 4946.1 | 8881.2 | 6 (max 243 ms) | 17.9 | 0.8 | 15.3 | 1.6 | 0 |
| ultra | 1x | 4913.0 | 8822.4 | 7 (max 259 ms) | 17.9 | 0.8 | 15.3 | 1.6 | 0 |
| low | 4x | 5504.3 | 10269.8 | 12 (max 320 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| medium | 4x | 5933.4 | 11138.9 | 14 (max 407 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |
| high | 4x | 5520.2 | 10735.5 | 14 (max 354 ms) | 17.9 | 0.8 | 15.3 | 1.6 | 0 |
| ultra | 4x | 5527.9 | 10757.6 | 15 (max 310 ms) | 16.5 | 0.8 | 13.9 | 1.6 | 0 |

## Map overview (slow orbit)

| preset | CPU | p50 ms | p95 ms | p99 ms | >50 ms frames | long tasks | main ms/frame | render CPU ms | draw calls | triangles | textures MB | heap MB |
| --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| low | 1x | 16.7 | 16.8 | 33.4 | 7 | 8 (566 ms) | 8.4 | 7.5 | 1,528 | 4,345,173 | 719.3 | 77.4 |
| medium | 1x | 16.7 | 16.8 | 33.4 | 3 | 5 (348 ms) | 8.1 | 7.3 | 1,912 | 5,490,897 | 719.4 | 90.5 |
| high | 1x | 33.3 | 50.0 | 50.1 | 10 | 0 (0 ms) | 9.3 | 8.3 | 2,153 | 6,059,907 | 719.4 | 70.3 |
| ultra | 1x | 33.3 | 50.0 | 50.1 | 10 | 0 (0 ms) | 9.0 | 8.1 | 2,148 | 6,095,103 | 719.4 | 65.9 |
| low | 4x | 33.3 | 33.4 | 66.6 | 10 | 9 (827 ms) | 28.6 | 25.3 | 1,554 | 4,380,753 | 719.3 | 63.2 |
| medium | 4x | 33.4 | 50.1 | 100.1 | 44 | 21 (1,587 ms) | 37.8 | 33.5 | 2,096 | 6,129,162 | 719.4 | 78.9 |
| high | 4x | 33.5 | 66.6 | 166.6 | 61 | 22 (1,704 ms) | 40.8 | 36.0 | 2,161 | 6,345,124 | 719.4 | 86.0 |
| ultra | 4x | 33.4 | 50.1 | 150.0 | 52 | 15 (1,339 ms) | 41.4 | 36.7 | 2,122 | 6,257,834 | 719.4 | 77.5 |

## Explore (scripted walk on 100 Feet Road)

| preset | CPU | p50 ms | p95 ms | p99 ms | >50 ms frames | long tasks | main ms/frame | render CPU ms | draw calls | triangles | textures MB | heap MB |
| --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| low | 1x | 16.7 | 16.7 | 16.8 | 0 | 0 (0 ms) | 6.4 | 5.5 | 1,408 | 2,026,241 | 593.8 | 103.9 |
| medium | 1x | 16.7 | 16.7 | 16.8 | 0 | 0 (0 ms) | 8.6 | 7.5 | 2,113 | 3,318,407 | 593.9 | 108.2 |
| high | 1x | 16.7 | 33.4 | 50.0 | 4 | 2 (113 ms) | 10.2 | 9.1 | 2,607 | 4,521,112 | 593.9 | 116.0 |
| ultra | 1x | 33.3 | 50.0 | 50.1 | 7 | 1 (84 ms) | 11.4 | 10.1 | 2,949 | 5,849,194 | 593.9 | 99.4 |
| low | 4x | 33.3 | 33.4 | 33.5 | 1 | 2 (105 ms) | 26.4 | 22.4 | 1,408 | 2,021,358 | 593.8 | 83.3 |
| medium | 4x | 33.4 | 50.1 | 66.8 | 46 | 33 (2,015 ms) | 41.5 | 35.7 | 2,306 | 3,632,196 | 593.9 | 110.3 |
| high | 4x | 50.0 | 66.7 | 83.4 | 102 | 165 (8,884 ms) | 50.4 | 43.7 | 2,944 | 5,310,718 | 593.9 | 100.8 |
| ultra | 4x | 66.6 | 83.3 | 100.0 | 228 | 308 (17,846 ms) | 60.3 | 51.5 | 3,348 | 6,849,602 | 593.9 | 108.2 |

## Traffic worker in Explore (end of walk)

| preset | CPU | vehicle target | vehicles | pedestrians | worker ms/step |
| ------ | --- | -------------: | -------: | ----------: | -------------: |
| low    | 1x  |             39 |       28 |          14 |            0.2 |
| medium | 1x  |             91 |       47 |          32 |            0.2 |
| high   | 1x  |            130 |       74 |          46 |            0.4 |
| ultra  | 1x  |            156 |      119 |          55 |            0.4 |
| low    | 4x  |             39 |       27 |          14 |            0.3 |
| medium | 4x  |             91 |       33 |          32 |            0.3 |
| high   | 4x  |            130 |       79 |          46 |            0.7 |
| ultra  | 4x  |            156 |      103 |          55 |            0.8 |
