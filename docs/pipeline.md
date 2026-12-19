# 引擎构建流水线（rootfs.payload）

2026-12-19。手工流程在 arm64 真机上验证过（记录：`hana-go-core/docs/milestones/M1-shell.md` 12-19 节）；本仓脚本是这套流程的提取与去本机化。CI 已配（`workflow_dispatch`，首跑绿，见下「从 openhanako 源码构建」；每日定时未启）。

## 产出

- `rootfs-arm64.payload`：gzip tar，顶层 `ubuntu/`。App 首次启动解压到 `files/runtime`，经 PRoot 以 `-0` 当根文件系统。手工 1.5.118-beta 产物实测约 355.96 MB（每次构建的 mtime 不同，字节数会有几 KB 浮动；早先手工产物 355,964,878 B）；CI 的 0.450.0 快照产物 219.9 MB（见下首跑记录）。
- 放置：
  1. `hana-go-app` 的 release asset（当前 `v0.1.0-m1` 的 `rootfs-arm64.payload`，CI 的 `build-apk.yml` 会取它）
  2. 或本地放进 `hana-go-app/app/src/main/assets/runtime/rootfs.payload`（gitignore，不入库；改完先 `gradlew clean` 再打包，否则旧 payload 字节留在 zip 里会让 APK 涨到 801 MB）

## 输入

| 组件 | 版本 | 来源 / 处理 | 落点 |
|---|---|---|---|
| Ubuntu base | 24.04.3 base arm64 | `ubuntu-base-24.04.3-base-arm64.tar.gz`（清华镜像） | `/` |
| Node.js | 24.23.0 linux-arm64 | 官方 tarball（校验 `SHASUMS256.txt`） | `/opt/node` |
| Hana server | 1.5.118-beta | HanaAgent win32-x64 产物里的服务端树（`bundle/`、`lib/`、`apps/`、`desktop/`、`skills2set/`、`bootstrap.js` 等，去掉 `hana-server.exe`），`node_modules` 换 linux-arm64 | `/opt/hana-server` |
| `.verified` | — | 重写 `versionDir=/opt/hana-server`、`platformArch=linux-arm64`、`sha256`（1.5.118-beta 为 `4348a3a88efb93130b7de0c2375777288796faad189959c605b56aca6ea8b358`）；`activatedAt` 默认构建时刻（`--activated-at` 可指定），`channel=stable`、`train=0` | `/opt/hana-server/.verified` |
| LICENSE-HanaAgent | — | `licenses/HanaAgent-LICENSE.txt`（Apache-2.0 全文），脚本默认打包，`--no-hana-license` 可关 | `/opt/hana-server/LICENSE-HanaAgent` |
| resolv.conf | — | `nameserver 223.5.5.5` / `119.29.29.29`，脚本追加 | `/etc/resolv.conf` |

## 步骤

### 1. 准备 hana-server 树（linux-arm64 的 node_modules）

在服务端树目录里（Linux，或任意带 npm 的环境）：

```sh
npm ci --omit=dev --ignore-scripts --os=linux --cpu=arm64 --libc=glibc
```

- `@node-rs/jieba` 2.0.1、`sharp` 0.35.4、`@firecrawl/anydoc` 0.1.2：npm 直接装 `linux-arm64-gnu` 平台包。
- `better-sqlite3` 12.11.1：`--ignore-scripts` 下不编译，去 GitHub release 取 `better-sqlite3-v12.11.1-node-v137-linux-arm64.tar.gz`，把 `build/Release/better_sqlite3.node` 放到 `node_modules/better-sqlite3/build/Release/`（ABI 137 对应 Node 24）。
- `node-pty` 1.1.0：没有 linux 预编译，未编（server 启动不依赖它；终端类工具会受影响）。
- `@earendil-works/pi-coding-agent` 0.84.4：包内 clipboard 有 linux-arm64 件；`pi-tui` 无 linux 原生件，设计内降级。
- 注意：这棵树的 `.verified` 可能还带着原始 win-x64 值（含本机路径）；`build_rootfs.py` 会跳过它并重写，不要直接打包。

### 2. 组装 payload

```sh
python3 scripts/build_rootfs.py \
  --base raw/ubuntu-base-24.04.3-base-arm64.tar.gz \
  --node raw/node-v24.23.0-linux-arm64.tar.xz \
  --server hana-server \
  --out out/rootfs-arm64.payload \
  --version 1.5.118-beta \
  --sha256 4348a3a88efb93130b7de0c2375777288796faad189959c605b56aca6ea8b358 \
  --platform-arch linux-arm64
```

脚本做的事：

- ubuntu-base 与 Node tarball 流式拷贝：权限位、uid/gid、符号链接原样保留（在 Windows 上解包重打会把 mode 抹平、丢掉 `+x`）。
- ubuntu-base 里的硬链接（`perl5.38.2 → perl`、`uncompress → gunzip`）实体化成普通文件：Android App 进程的 toybox tar 建不了硬链接（`can't link ... Permission denied`）；硬链接目标缺失时脚本以非零退出、删掉半成品。
- Node tarball 去掉顶层目录（`node-v24.23.0-linux-arm64/`）放到 `ubuntu/opt/node`。
- `hana-server` 整棵树（所有权重写 root:root）放到 `ubuntu/opt/hana-server`：Windows 上跑时文件/目录统一 0644/0755，Linux 上跑时保留 mode 与符号链接；`hana-server.exe` 跳过；缺 `bootstrap.js` / `node_modules` 时直接报错。
- 重写 `.verified`，追加 `resolv.conf`，默认打包 `LICENSE-HanaAgent`（输入校验通过后才创建输出文件）。

### 3. 校验与隐私清理

- 关键路径应在：`ubuntu/opt/node/bin/node`、`ubuntu/opt/hana-server/bootstrap.js`、`ubuntu/opt/hana-server/node_modules/better-sqlite3/build/Release/better_sqlite3.node`。
- 隐私检查（必做，同 `hana-go-core` 的 `05-rules.md`）：payload 里不得有 `ubuntu/root/.hanako`、`ubuntu/root/OH-WorkSpace`、`ubuntu/tmp/cli-chat*`、`ubuntu/tmp/hana.log`、`ubuntu/tmp/node-compile-cache`、`ubuntu/root/probe*`、`ubuntu/root/start-hana.sh` 或任何本机路径 / 凭据。

```sh
tar -tzf out/rootfs-arm64.payload | grep -E '^ubuntu/(root/\.hanako|root/OH-WorkSpace|root/probe|root/start-hana\.sh|tmp/cli-chat|tmp/hana\.log|tmp/node-compile-cache)' # 应无输出
```

对已有 payload 做清理（不改其它 tar 头）：

```sh
python3 scripts/sanitize_payload.py in.payload out.payload --platform-arch linux-arm64
```

### 4. 发布

上传为 `hana-go-app` 的 release asset（`rootfs-arm64.payload`），再由 app CI 取用，或本地放进 assets 后 `assembleDebug`。

## 从 openhanako 源码构建（CI）

`.github/workflows/build-rootfs.yml`（`workflow_dispatch`，`runs-on: ubuntu-24.04-arm`）不依赖本机已装的 Hana，直接从 `liliMozi/openhanako` 拉源码构建服务端树：

1. checkout `liliMozi/openhanako`（`hana_ref` 输入，默认 `main`）到 `vendor/openhanako`。
2. `npm ci`（`ELECTRON_SKIP_BINARY_DOWNLOAD=1`）、`npm run build:renderer` + `npm run build:theme`（产出 `desktop/dist-renderer`，full build 会把它作为 `/mobile/` 静态树复制进服务端）。
3. `node scripts/build-server.mjs linux arm64`（full composition，含 `/api/cards` 等路由）。它最后的 seed 签名需要密钥：CI 现场用 `scripts/artifact-keygen.mjs` 生成一次性 keypair，配 `HANA_SIGN_KEY` / `HANA_SIGN_KEYSET`；seed 归档不随产物发布，只用其中的 `seed-train-linux-arm64.json` 取 server sha256。
4. 下载两个输入（版本与 sha256 在 workflow 里钉死）：`ubuntu-base-24.04.3-base-arm64.tar.gz`（cdimage.ubuntu.com，sha256 `7b2dced6…b048`）、`node-v24.23.0-linux-arm64.tar.xz`（nodejs.org，sha256 `2887a787…7d7b`）。
5. `python3 scripts/build_rootfs.py --server vendor/openhanako/dist-server/linux-arm64 ...`：默认 `--skip-top node,hana-server.exe,hana-server,hana` 跳过服务端树自带的 Node 运行时（约 120 MB，与 `/opt/node` 重复）与 shell 包装脚本；workflow 从 `dist-server/linux-arm64/package.json` 取 `--version`（除非手动传 `hana_version`），从 seed manifest 取 server sha256 作 `--sha256`（取不到就失败，不静默留空）。
6. 上传 artifact `rootfs-arm64-payload`（含 `.sha256`）。

首跑（2026-12-19，run `50504404506`，提交 `307dec3`）：全绿，约 2 分 15 秒。版本 `0.450.0`、server sha256 `2e588b96…4109`（seed manifest）、payload 219,877,321 B（artifact 219,011,039 B）；服务端条目 13148 个（比手工 win 树 36528 少，因为 `build-server.mjs` 做了 nft 裁剪 + 平台清理）；日志确认 `desktop/dist-renderer/`、`plugins/`、`skills2set/` 都拷进了服务端，`node`/`hana`/`hana-server` 被 `--skip-top` 跳过，better-sqlite3 / jieba / anydoc 的 arm64 运行时冒烟通过。

注意：

- 不要用 `npm run build:server:open`：open composition 不挂 `/api/cards`、`/api/avatar`、`/api/character-cards`、`/api/desk`、`/api/diary` 与内置媒体适配器，也不带 `/mobile/` 静态树；hana-go 的 show_card 表面与 M1 回退靠 full composition。
- 公开仓库的 `main` 是快照（当前仍为 `9a6cabf`，`package.json` 的 version 是 `0.450.0`；不止一个 release tag 指向同一提交）；Hana 的 release 说明也写明 GitHub 自动生成的源码归档是历史公开仓库快照，未必与该次安装包逐字对应。因此 CI 产物与官方 1.5.118-beta 的 win32-x64 产物**不保证字节一致或行为完全一致**（例如依赖版本更旧：better-sqlite3 12.6.2、pi-* 0.80.3；上游 build-server 自带的 Node runtime 24.15.0，不进我们的 payload，`/opt/node` 仍用 24.23.0），换 release asset 前先在真机/VM 回归。

## 已知实测（2026-12-19，真机 BRE-AL80 / Android 12 / arm64-v8a）

- rootfs.payload 356.0 MB；带它的 debug APK 448.3 MB。
- fresh install：37 s 到 `server-info.json`（含解压、PRoot、server 冷启）；已安装二次启动 ≈17 s。
- 内存：node 进程 RSS ≈170 MB；app PSS 125 MB（含 GeckoView）。
- arm64 下 jieba / sharp / anydoc / better-sqlite3 均加载成功，对话往返成功。
- 内核没开 user namespaces（`unshare(CLONE_NEWUSER)` = EINVAL）→ bubblewrap 不可用，`exec_command` 类工具失败，其余工具正常。
- 换 payload 后 APK 涨到 801 MB 的坑：旧 payload 字节留在 zip 里，先 `gradlew clean`。

## 待做

- **CI 产物回归**：首次产物（version 0.450.0，219.9 MB）未在 VM/真机验证；通过后才能替换 `hana-go-app` release 上的 rootfs-arm64.payload。
- **定时（每日）CI**：workflow 先只开 `workflow_dispatch`；回归通过后再加 `schedule` 与 release 上传。
- x86_64 的脚本化：M0 在雷电上手工做过一遍（同一套三步，对 `--os=linux --cpu=x64`），脚本没保存；x86_64 只用于 VM 测试台。
- `node-pty` arm64 编译。
