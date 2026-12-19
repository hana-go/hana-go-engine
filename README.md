# hana-go-engine

Hana server 的 Android/arm64 引擎构建：把 ubuntu-base、Node 与 Hana server 组装成 `rootfs.payload`（gzip tar，顶层 `ubuntu/`），交给 `hana-go-app`（打进 APK 或走 release asset）。

状态（2026-12-19）：手工流程已在 arm64 真机验证（记录见 `hana-go-core` 的 `docs/milestones/M1-shell.md`）；本仓脚本是这套流程的提取与去本机化。**CI 已配且首跑绿**：`.github/workflows/build-rootfs.yml`（手动触发 `workflow_dispatch`，`ubuntu-24.04-arm`）从 `liliMozi/openhanako` 源码（`main` 快照 `9a6cabf`）构建 Hana server，再打成 `rootfs-arm64.payload` 传 artifact（run `50504404506`，约 2 分 15 秒，artifact 219.0 MB；服务端自报 version `0.450.0`）。**CI 产物尚未在真机/VM 回归，未替换 `hana-go-app` release 上的 1.5.118-beta payload**；每日定时未启。

## 目录

- `scripts/build_rootfs.py` — 组装 `rootfs.payload`：流式 tar 拷贝（保留权限/属主），ubuntu-base 的硬链接实体化成普通文件（Android 的 toybox tar 建不了硬链接），跳过 `hana-server.exe`，`.verified` 重写为 `/opt/hana-server` + 目标架构，追加 `resolv.conf`；默认把 `licenses/HanaAgent-LICENSE.txt` 写进 `/opt/hana-server/LICENSE-HanaAgent`（`--no-hana-license` 可关）。
- `scripts/sanitize_payload.py` — 对已有 payload 做隐私清理：按路径/前缀删掉不该带进去的目录（`~/.hanako`、日志、临时文件），改写 `.verified` 的 `versionDir` / `platformArch`。
- `licenses/HanaAgent-LICENSE.txt` — HanaAgent 的 Apache-2.0 许可全文（取自上游），随产物分发用。
- `docs/pipeline.md` — 输入清单、构建步骤（含从 openhanako 源码构建的 CI 流程）、已知结论与坑。

## 用法

输入（不入库，自行准备，见 `docs/pipeline.md`）：

- `ubuntu-base-24.04.3-base-arm64.tar.gz`
- `node-v24.23.0-linux-arm64.tar.xz`
- `hana-server/`：Hana server 1.5.118-beta 树，`node_modules` 已换成 linux-arm64

```sh
python3 scripts/build_rootfs.py \
  --base raw/ubuntu-base-24.04.3-base-arm64.tar.gz \
  --node raw/node-v24.23.0-linux-arm64.tar.xz \
  --server hana-server \
  --out rootfs-arm64.payload \
  --version 1.5.118-beta \
  --sha256 4348a3a88efb93130b7de0c2375777288796faad189959c605b56aca6ea8b358 \
  --platform-arch linux-arm64
```

产出挂到 `hana-go-app` 的 release：目前 CI 从 release `v0.1.0-m1` 的 asset `rootfs-arm64.payload` 取（见 `hana-go-app/.github/workflows/build-apk.yml`）。

对已产出的 payload 做清理：

```sh
python3 scripts/sanitize_payload.py in.payload out.payload --platform-arch linux-arm64
```

## 版本约定

配套的 Hana 内核版本写在 App 版本串末尾（`hana-go-core` ADR-0014，如 `0.2.0-alpha-1.5.118-beta`）。手工路径的目标：Hana server **1.5.118-beta**、Node **24.23.0**、ubuntu-base **24.04.3**；CI 跟上游 `main` 快照（当前 `0.450.0`）。

## 许可

本仓按 AGPL-3.0 发布（同 hana-go，见 `LICENSE`）。随包分发或打包的上游组件（HanaAgent Apache-2.0、Ubuntu base、Node.js、npm 依赖、Termux proot 等）的来源与义务见 `NOTICE.md`。
